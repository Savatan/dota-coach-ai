"""Only data available strictly before a cut belongs in a feature vector."""
from .models import USES
from .decisions import decision_features
from .conditions import control_at, control_window, check_slot


def delta(frames, field):
    if len(frames) < 2:
        return None
    a, b = [(f["hero"] or {}).get(field) for f in (frames[0], frames[-1])]
    return None if a is None or b is None else round(b - a, 3)


def damage(events, pid, side):
    values = [e.get("damage_amount") for e in events if e["kind"] == "damage"
              and (e.get(side) or {}).get("player_id") == pid]
    return sum(values) if values and None not in values else None


def summary(frames, events, pid):
    return dict(samples=len(frames), health_delta=delta(frames, "health"),
                mana_delta=delta(frames, "mana"), received=damage(events, pid, "target"),
                dealt=damage(events, pid, "source"))


def self_event(event, pid):
    # No hidden identity, position, opponent health or opponent cast history.
    source = (event.get("source") or {}).get("player_id") == pid
    target = (event.get("target") or {}).get("player_id") == pid
    if event["kind"] == "damage" and target:
        return dict(tick=event["tick"], kind="damage", amount=event.get("damage_amount"),
                    incoming=target, outgoing=source)
    if source and event["kind"] in (*USES, "item_purchase", "buyback"):
        return {key: event.get(key) for key in ("tick", "kind", "name")}
    return None


def features(timeline, tick):
    """No episode ID, death, sampling reason, or post-decision data as inputs."""
    frames, events = timeline.range(tick - timeline.ticks(30), tick, regular=True)
    pid = timeline.pid
    # Keep only verified self events. An actor from a clone or an unknown
    # observer must not make it into the player's features.
    def verified(e):
        actor = e.get("target" if e["kind"] == "damage" else "source") or {}
        return (actor.get("player_id") == pid and actor.get("is_illusion") is False
                and actor.get("unit") == timeline.player["hero"])

    events = [e for e in events if verified(e)]
    windows = {}
    for seconds in (30, 15, 5):
        start = tick - timeline.ticks(seconds)
        selected = [f for f in frames if f["tick"] >= start]
        windows[str(seconds)] = summary(selected, [e for e in events if e["tick"] >= start], pid)
        # A hit in fog can be recorded even if the player could not see its effect.
        windows[str(seconds)]["dealt"] = None
    slots = timeline.slots(tick - 1)
    control = control_at(timeline, tick - 1)
    hero = (frames[-1]["hero"] or {}) if frames and tick - frames[-1]["tick"] <= timeline.ticks(2) else {}
    return dict(hero_id=timeline.player.get("hero_id"), role=timeline.role,
                patch_version=timeline.replay.info.get("patch_version"),
                tick_interval_seconds=timeline.dt,
                states=[{"tick": f["tick"], "hero": f["hero"]} for f in frames],
                events=[item for e in events if (item := self_event(e, pid)) is not None],
                control=control, control_history=control_window(timeline, max(0, tick-timeline.ticks(30)), tick),
                action_constraints=[check_slot(slot, hero, control) for slot in slots],
                slots=slots, windows=windows, **decision_features(timeline, tick))
