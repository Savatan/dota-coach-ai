"""Sampled opportunities. No interpolation, counterfactual outcome or intent labels."""
from bisect import bisect_left, bisect_right
from dataclasses import replace
from operator import itemgetter

from .actions import Target, evaluate
from .conditions import control_at
from .knowledge import lookup, patch_for
from .models import USES

SPECIAL = {"modifier_axe_berserkers_call", "modifier_legion_commander_duel",
           "modifier_nevermore_requiem_fear", "modifier_eul_cyclone", "modifier_invoker_tornado",
           "modifier_item_ultimate_scepter", "modifier_item_ultimate_scepter_consumed",
           "modifier_skeleton_king_reincarnation_scepter_active", "modifier_storm_spirit_ball_lightning"}


def orders(timeline, start, stop):
    rows = timeline.replay.orders.get(timeline.pid, [])
    index = itemgetter("tick")
    return rows[bisect_left(rows, start, key=index):bisect_left(rows, stop, key=index)]


def recent_hit(tl, tick, seconds):
    # A hit inside a short replay interval is supporting evidence, not a game timer.
    # Require the item's own cooldown too. Never extrapolate readiness from elapsed time.
    left = bisect_right(tl.index, tick - tl.ticks(seconds))
    right = bisect_right(tl.index, tick)
    for e in reversed(tl.events[left:right]):
        src, dst = e.get("source") or {}, e.get("target") or {}
        if (e["kind"] != "damage" or (e.get("damage_amount") or 0) <= 0
                or dst.get("player_id") != tl.pid or dst.get("unit") != tl.player["hero"]
                or dst.get("is_illusion") is not False):
            continue
        actor = tl.replay.players.get(src.get("player_id"))
        if src.get("unit") == "npc_dota_roshan" or (
                actor and actor["hero"] == src.get("unit") and src.get("is_illusion") is False
                and {actor["team"], tl.player["team"]} == {2, 3}):
            return e["tick"]
    return None


def unit_target(tl, tick, target_pid):
    """Observer context only. A map position does not establish hero vision."""
    if target_pid == tl.pid:
        return Target("self", source="hero_states")
    if tick in tl.replay.regular_frames:
        for other in tl.frame(tick, regular=True)["others"]:
            if other["player_id"] == target_pid and other["relation"]:
                return Target(other["relation"], distance=other["distance"], source="hero_states")
    return None


def at_tick(tl, tick, target_pid=None):
    patch = patch_for(tl.replay.info)
    control = control_at(tl, tick)
    fresh = tick in tl.replay.regular_frames
    hero = (tl.frame(tick, regular=True)["hero"] or {}) if fresh else {}
    # Unpaired observations can only downgrade confidence, never prove a block.
    unresolved = {m["name"] for m in tl.replay.modifiers.get(tl.pid, [])
              if m.get("name") in SPECIAL and m["start_tick"] <= tick
              and (m.get("end_tick") is None or m["end_tick"] > tick)}
    results = []
    target = unit_target(tl, tick, target_pid) if target_pid is not None else None
    slots = tl.slots(tick)
    for slot in slots:
        rule = lookup(slot, patch)
        if not rule:
            continue
        if rule.kind == "ability" and not rule.key.startswith((tl.player.get("hero") or "").removeprefix("npc_dota_hero_") + "_"):
            # A copied ability may have different cast rules and upgrades.
            continue
        hit = recent_hit(tl, tick, rule.damage_lock) if rule.damage_lock else None
        aim = None
        if rule.key == "storm_spirit_electric_vortex" and any(
                s.get("entity_class") == "CDOTA_Item_UltimateScepter" and s["slot"] in range(6)
                for s in slots):
            rule = replace(rule, targets=("none",), cast_range=None)
        if target_pid is not None and ("enemy" in rule.targets or "ally" in rule.targets):
            aim = target or Target("enemy" if "enemy" in rule.targets else "ally")
        row = evaluate(rule, tick=tick, patch=patch, slot=slot, hero=hero, fresh=fresh,
                       control=control, damage_tick=hit, modifiers=unresolved, target=aim)
        results.append(row)
    return results


def interrupted(tl, group, tick):
    """Do not bridge known control changes between ready snapshots."""
    entries = tl.replay.controls.get(tl.pid, [])
    idx = bisect_right(entries, group["last_tick"], key=itemgetter(0))
    return idx < len(entries) and entries[idx][0] <= tick


def opportunities(tl, start, stop, *, compact=False):
    """The stop tick is exclusive, including for orders and modifier evidence."""
    index = tl.replay.frame_ticks
    ticks = index[bisect_left(index, start):bisect_left(index, stop)]
    windows = []
    previous = {}
    for tick in ticks:
        if tick not in tl.replay.regular_frames:
            continue
        current = {}
        for result in at_tick(tl, tick):
            slot = result["evidence"]["action_state_changes"]
            identity = (result["key"], slot["slot"], slot.get("entity_index"), slot.get("entity_serial"))
            group = previous.get(identity)
            if (not group or group["status"] != result["status"]
                    or group["status"] == "available" and interrupted(tl, group, tick)
                    or tick - group["last_tick"] > tl.ticks(1.1)):
                group = dict(key=result["key"], slot=slot["slot"], status=result["status"],
                             first_tick=tick, samples=[])
                if not compact:
                    group["name"] = result["name"]
                    group["confidence"] = result["confidence"]
                    if result["status"] == "available":
                        group["hypothesis"] = lookup(slot, patch_for(tl.replay.info)).hypothesis
                windows.append(group)
            group["last_tick"] = tick
            sample = {k: result[k] for k in ("tick", "blocked", "missing")}
            if not compact:
                sample["evidence"] = result["evidence"]
            group["samples"].append(sample)
            current[identity] = group
        previous = current
    return windows


def decision_features(tl, tick):
    start = max(0, tick - tl.ticks(15))
    # Never include target identities, coordinates, observer outcomes or hypotheses.
    commands = [{k: row[k] for k in ("tick", "order", "entity_class", "queued") if k in row}
                for row in orders(tl, start, tick)]
    return dict(gameplay_patch=patch_for(tl.replay.info),
                orders=commands if tl.replay.info.get("context_version") == 3 else None,
                action_windows=opportunities(tl, start, tick, compact=True))


def alternatives(tl, review):
    end = review.event["tick"]
    start = max(0, end - tl.ticks(15))
    stop = review.decision.tick if review.decision else end
    windows = opportunities(tl, start, stop) if review.event["kind"] == "death" else []
    # Observed uses are a separate retrospective channel, never model features.
    used = [dict(tick=e["tick"], name=e.get("name")) for e in review.events
            if e["kind"] in USES and review.own(e, "source")]
    for window in windows:
        if window["status"] == "available":
            window["lead_ticks"] = stop - window["last_tick"]
            window["used_ticks"] = [use["tick"] for use in used
                                    if use["name"] == window["key"] and use["tick"] >= window["first_tick"]]
            if window["used_ticks"]:
                window.pop("hypothesis")
            window["assessment"] = "observed_use" if window["used_ticks"] else "expert_hypothesis"
    commands = [row for row in orders(tl, start, end)
                if row["order"].startswith("CAST_") or row["order"] in {"STOP", "HOLD_POSITION"}]
    return dict(patch=patch_for(tl.replay.info), start_tick=start, stop_exclusive=stop,
                windows=windows, observed_uses=used, orders=commands,
                excluded=review.event["kind"] != "death")
