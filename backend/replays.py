from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from math import floor, hypot
from pathlib import Path
from threading import RLock

import ijson
from ijson.common import ObjectBuilder


HEADER_FIELDS = {"match_id", "schema_version", "context_version", "game_build", "last_tick"}
DETAIL_FIELDS = HEADER_FIELDS | {"patch_version", "tick_interval_seconds", "game_mode", "end_time_unix"}


@dataclass(frozen=True)
class Export:
    path: Path
    size: int
    updated: int


def records(path: Path, keys: set[str], stop_at: str | None = None) -> Iterator[tuple[str, object]]:
    """Materialize one requested JSON record at a time, skipping large unrelated arrays."""
    with path.open("rb") as file:
        parser = ijson.parse(file, use_float=True)
        for prefix, event, value in parser:
            if prefix == "" and event == "map_key" and value == stop_at:
                break
            if prefix not in keys:
                continue
            if event in {"string", "number", "null", "boolean"}:
                yield prefix, value
            elif event == "start_map":
                builder = ObjectBuilder()
                builder.event(event, value)
                for nested_prefix, nested_event, nested_value in parser:
                    builder.event(nested_event, nested_value)
                    if nested_prefix == prefix and nested_event == "end_map":
                        break
                yield prefix, builder.value


def public_player(player: dict) -> dict:
    fields = ("player_id", "hero_id", "name", "hero", "team")
    return {key: player.get(key) for key in fields}


@lru_cache(maxsize=64)
def export_header(source: Export) -> dict:
    header = dict(records(source.path, HEADER_FIELDS, stop_at="players"))
    if "match_id" not in header:
        header = dict(records(source.path, HEADER_FIELDS))
    match_id = str(header.get("match_id", ""))
    if not match_id.isascii() or not match_id.isdecimal():
        raise ValueError("Missing match ID")
    return {**header, "match_id": match_id}


class ReplayStore:
    def __init__(self, storage: Path):
        self.storage = storage
        self._lock = RLock()

    def catalog(self) -> dict[str, tuple[dict, Export]]:
        exports = {}
        for path in self.storage.glob("*.json"):
            try:
                stat = path.stat()
                source = Export(path, stat.st_size, stat.st_mtime_ns)
                header = export_header(source)
            except (OSError, ValueError, ijson.JSONError):
                continue
            match_id = header["match_id"]
            previous = exports.get(match_id)
            rank = (header.get("schema_version") or 1, header.get("context_version") or 0,
                    source.size, source.updated, source.path.name)
            if previous:
                old_header, old = previous
                if rank <= (old_header.get("schema_version") or 1, old_header.get("context_version") or 0,
                            old.size, old.updated, old.path.name):
                    continue
            exports[match_id] = (header, source)
        return exports

    def matches(self) -> list[dict]:
        return [header for header, _ in sorted(self.catalog().values(), key=lambda entry: int(entry[0]["match_id"]), reverse=True)]

    def replay(self, match_id: str) -> "Replay":
        try:
            header, source = self.catalog()[match_id]
        except KeyError:
            raise LookupError("Матч не найден.") from None
        with self._lock:
            return load_replay(source, header["match_id"])


def event_projection(event: dict) -> dict:
    result = {key: event.get(key) for key in ("tick", "time_seconds", "kind", "name", "damage_amount", "damage_source", "target_health")}
    for key in ("visible_radiant", "visible_dire"):
        result[key] = event.get(key)
    for key in ("source", "target"):
        actor = event.get(key)
        result[key] = None if actor is None else {field: actor.get(field) for field in ("player_id", "unit", "team", "is_illusion")}
    return result


def actors(event: dict) -> tuple[int | None, int | None]:
    return tuple((event.get(key) or {}).get("player_id") for key in ("source", "target"))


@lru_cache(maxsize=1)
def load_replay(source: Export, match_id: str) -> "Replay":
    replay = Replay(match_id)
    keys = DETAIL_FIELDS | {"target_player", "players.item", "hero_deaths.item", "hero_states.item", "combat_events.item", "action_state_changes.item", "situations.item"}
    keys.update(("control_changes.item", "modifier_intervals.item", "player_orders.item"))
    for key, value in records(source.path, keys):
        if key == "players.item":
            player = public_player(value)
            replay.roster.append(player)
            if isinstance(player["player_id"], int):
                replay.players[player["player_id"]] = player
        elif key == "hero_deaths.item":
            replay.deaths.append(value)
        elif key == "hero_states.item":
            if isinstance(value.get("tick"), int):
                replay.frames[value["tick"]] = value
                replay.regular_frames[value["tick"]] = value
        elif key == "combat_events.item":
            if isinstance(value.get("tick"), int):
                event = event_projection(value)
                for player_id in set(actors(event)) - {None}:
                    replay.events.setdefault(player_id, []).append(event)
        elif key == "player_orders.item" and isinstance(value, dict):
            pid, tick = value.get("player_id"), value.get("tick")
            if type(pid) is int and type(tick) is int and isinstance(value.get("order"), str):
                replay.orders.setdefault(pid, []).append(value)
        elif key == "control_changes.item" and isinstance(value, dict):
            pid, tick, mask = value.get("player_id"), value.get("tick"), value.get("mask")
            if type(pid) is int and type(tick) is int:
                replay.controls.setdefault(pid, []).append((tick, mask if type(mask) is int and 0 <= mask < 128 else None))
        elif key == "modifier_intervals.item" and isinstance(value, dict):
            pid, start, end = value.get("player_id"), value.get("start_tick"), value.get("end_tick")
            if type(pid) is int and type(start) is int and (end is None or type(end) is int and end >= start):
                replay.modifiers.setdefault(pid, []).append(value)
        elif key == "action_state_changes.item":
            if not isinstance(value, dict):
                continue
            player_id, tick, kind, slot = (value.get(field) for field in ("player_id", "tick", "kind", "slot"))
            state = value.get("state")
            if all(isinstance(index, int) for index in (player_id, tick, slot)) and kind in ("ability", "item") and (state is None or isinstance(state, dict)):
                replay.action_changes.setdefault(player_id, {}).setdefault((kind, slot), []).append((tick, state))
        elif key == "situations.item":
            for frame in (value.get("at") or {}).get("frames", []):
                if isinstance(frame.get("tick"), int):
                    heroes = ([frame["target"]] if frame.get("target") else []) + [entry["state"] for entry in frame.get("others", []) if entry.get("state")]
                    replay.frames[frame["tick"]] = {"tick": frame["tick"], "replay_time_seconds": frame.get("replay_time_seconds"), "heroes": heroes}
        elif key == "target_player":
            replay.preferred_player = (value or {}).get("player_id")
            role = (value or {}).get("role")
            if type(role) is int and 1 <= role <= 5:
                replay.preferred_role = role
        elif key != "match_id":
            replay.info[key] = value
    replay.frame_ticks = sorted(replay.frames)
    for orders in replay.orders.values():
        orders.sort(key=lambda x: x["tick"])
    for entries in replay.controls.values():
        entries.sort(key=lambda x: x[0])
    for modifiers in replay.modifiers.values():
        modifiers.sort(key=lambda x: x["start_tick"])
    for player_id, events in replay.events.items():
        events.sort(key=lambda event: event["tick"])
        replay.event_ticks[player_id] = [event["tick"] for event in events]
    for slots in replay.action_changes.values():
        for changes in slots.values():
            changes.sort(key=lambda change: change[0])
    return replay


class Replay:
    def __init__(self, match_id: str):
        self.info = {"match_id": match_id, "schema_version": 1}
        self.preferred_player = None
        self.preferred_role = None
        self.regular_frames: dict[int, dict] = {}
        self.roster: list[dict] = []
        self.players: dict[int, dict] = {}
        self.deaths: list[dict] = []
        self.frames: dict[int, dict] = {}
        self.frame_ticks: list[int] = []
        self.events: dict[int, list[dict]] = {}
        self.event_ticks: dict[int, list[int]] = {}
        self.controls: dict[int, list[tuple[int, int | None]]] = {}
        self.orders: dict[int, list[dict]] = {}
        self.modifiers: dict[int, list[dict]] = {}
        self.action_changes: dict[int, dict[tuple[str, int], list[tuple[int, dict | None]]]] = {}

    def player(self, player_id: int) -> dict:
        if player_id not in self.players:
            raise LookupError("Игрок не найден в этом матче.")
        return self.players[player_id]

    def episodes(self, player_id: int) -> list[dict]:
        self.player(player_id)
        episodes = []
        for index, death in enumerate(self.deaths):
            matches = [candidate["player_id"] for candidate in self.roster if candidate["hero"] == death.get("victim_hero") and (not death.get("victim_team") or death["victim_team"] == candidate["team"])]
            tick = death.get("tick")
            if matches != [player_id] or not isinstance(tick, int):
                continue
            reincarnating = death.get("reincarnating")
            episodes.append({
                "id": f"{tick}-{index}", "tick": tick, "game_time_seconds": death.get("time_seconds"),
                "kind": "reincarnation" if reincarnating is True else "death" if reincarnating is False else "death_reincarnation_unknown",
                "attacker_unit": death.get("attacker_unit"),
            })
        return sorted(episodes, key=lambda episode: episode["tick"])

    def episode(self, player_id: int, episode_id: str) -> dict:
        item = next((entry for entry in self.episodes(player_id) if entry["id"] == episode_id), None)
        if item is None:
            raise LookupError("Эпизод не найден.")
        tick = item["tick"]
        interval = self.info.get("tick_interval_seconds")
        has_clock = isinstance(interval, (int, float)) and interval > 0
        start = max(0, tick - floor(15 / interval + 0.5)) if has_clock else tick
        end = tick + floor(5 / interval + 0.5) if has_clock else tick
        if isinstance(self.info.get("last_tick"), int):
            end = min(end, max(tick, self.info["last_tick"]))
        indices = self.event_ticks.get(player_id, [])
        events = self.events.get(player_id, [])[bisect_left(indices, start):bisect_right(indices, end)]
        frames = [self.project_frame(self.frames[key], player_id) for key in self.frame_ticks[bisect_left(self.frame_ticks, start):bisect_right(self.frame_ticks, end)]]
        return {
            **item, "player_id": player_id, "start_tick": start if has_clock else None, "end_tick": end if has_clock else None,
            "replay_time_seconds": round(tick * interval, 3) if has_clock else self.frames.get(tick, {}).get("replay_time_seconds"),
            "initial_frame": self.state(player_id, start)["frame"] if start not in self.frames else None,
            "frames": frames, "events": events, "has_event_telemetry": player_id in self.events,
        }

    def state(self, player_id: int, tick: int) -> dict:
        self.player(player_id)
        index = bisect_right(self.frame_ticks, tick) - 1
        sample = self.frame_ticks[index] if index >= 0 else None
        interval = self.info.get("tick_interval_seconds")
        close = sample is not None and (sample == tick or isinstance(interval, (int, float)) and interval > 0 and (tick - sample) * interval <= 2)
        return {"requested_tick": tick, "frame": self.project_frame(self.frames[sample], player_id) if close else None}

    def actions(self, player_id: int, tick: int) -> dict:
        self.player(player_id)
        states = []
        for (kind, slot), changes in sorted(self.action_changes.get(player_id, {}).items()):
            index = bisect_right(changes, tick, key=lambda change: change[0]) - 1
            if index < 0:
                continue
            observed_tick, state = changes[index]
            if state is not None:
                fields = ("entity_class", "cooldown_seconds", "charges", "frozen_cooldown", "indefinite_cooldown", "mana_cost", "hidden")
                states.append({"kind": kind, "slot": slot, "observed_tick": observed_tick, **{key: state.get(key) for key in fields}})
        return {"requested_tick": tick, "actions": states}

    def project_frame(self, frame: dict, player_id: int) -> dict:
        heroes = frame.get("heroes", [])
        target = next((hero for hero in heroes if hero.get("player_id") == player_id), None)
        target_state = None
        if target and target.get("entity_index") is not None:
            target_state = {key: target.get(key) for key in ("entity_index", "position", "health", "max_health", "mana", "max_mana", "level", "life_state", "reincarnating")}
        team = self.players[player_id]["team"]
        others = []
        for hero in heroes:
            pid = hero.get("player_id")
            if pid == player_id or pid not in self.players:
                continue
            other = self.players[pid]
            a, b = (target or {}).get("position") or {}, hero.get("position") or {}
            xy = [a.get("x"), a.get("y"), b.get("x"), b.get("y")]
            distance = hypot(xy[0] - xy[2], xy[1] - xy[3]) if all(isinstance(coord, (int, float)) for coord in xy) else None
            relation = ("ally" if team == other["team"] else "enemy") if team in (2, 3) and other["team"] in (2, 3) else None
            others.append({"player_id": pid, "hero": other["hero"], "relation": relation, "distance": distance})
        return {"tick": frame["tick"], "replay_time_seconds": frame.get("replay_time_seconds"), "hero": target_state, "others": others}
