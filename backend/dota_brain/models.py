from dataclasses import dataclass

VERSION = "dota-brain/1.1"
USES = ("ability_cast", "item_use")


@dataclass(frozen=True)
class Decision:
    tick: int
    basis: str
    time_seconds: float | None
    name: str | None = None


@dataclass(frozen=True)
class Opportunity:
    """Optional independent verification. Never infer these fields from a cooldown."""
    tick: int
    source: str
    kind: str
    name: str
    slot: int | None = None
    entity_class: str | None = None
    # True only after validating patch, costs, charges, targets, slot, range,
    # silence, stun, mute, cast phase, reaction window and other restrictions.
    usable: bool | None = None
    unused: bool | None = None
    route_safe: bool | None = None
    effect_wasted: bool | None = None
    alternative: str | None = None


@dataclass
class Review:
    event: dict
    decision: Decision | None
    frames: list[dict]
    events: list[dict]
    slots: list[dict]
    player: dict
    teams: dict
    interval: float | None
    opportunities: tuple[Opportunity, ...] = ()
    previous: tuple[dict, ...] = ()
    before_action: dict | None = None
    controls: tuple[dict, ...] = ()

    def ticks(self, seconds):
        return round(seconds / self.interval)

    def own(self, event, side):
        actor = event.get(side) or {}
        return (actor.get("player_id") == self.player["player_id"] and
                actor.get("unit") == self.player["hero"] and actor.get("is_illusion") is False)
