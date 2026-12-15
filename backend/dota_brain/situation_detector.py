"""Identify measurable moments, not intent."""
from .models import Decision, USES


def decision_point(review):
    if not review.interval:
        return None
    if review.event["kind"] == "action":
        return Decision(review.event["tick"], "action", review.event.get("game_time_seconds"),
                        review.event.get("name"))
    # Prefer a recorded use in the final five seconds. Otherwise the onset
    # of the recent incoming damage is a review marker, never a player order.
    start = review.event["tick"] - review.ticks(5)
    actions = [e for e in review.events if e["kind"] in USES and review.own(e, "source")]
    hits = [e for e in review.events if e["kind"] == "damage" and review.own(e, "target")
            and (e.get("damage_amount") or 0) > 0]
    recent = [e for e in hits if e["tick"] >= start]
    if actions and (actions[-1]["tick"] >= start or not recent):
        e = actions[-1]
        return Decision(e["tick"], "action", e.get("time_seconds"), e.get("name"))
    if hits:
        e = recent[0] if recent else hits[-1]
        return Decision(e["tick"], "incoming_damage", e.get("time_seconds"))
    return None


def actions(timeline):
    """Independent sampling stream, including plays without a subsequent death."""
    last = None
    for e in timeline.events:
        actor = e.get("source") or {}
        if (e["kind"] in USES and actor.get("player_id") == timeline.pid
                and actor.get("unit") == timeline.player["hero"] and actor.get("is_illusion") is False
                and e["tick"] != last):
            last = e["tick"]
            yield dict(id=f"action-{last}", kind="action", tick=last,
                       game_time_seconds=e.get("time_seconds"), name=e.get("name"))
