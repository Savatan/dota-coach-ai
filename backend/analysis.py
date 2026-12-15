from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VideoFrame:
    image: bytes
    media_type: str
    video_seconds: float
    replay_tick: int | None


@dataclass(frozen=True)
class AnalysisInput:
    match_id: str
    player_id: int
    role: int | None
    episode: Mapping[str, object]
    hero_states: Sequence[Mapping[str, object]]
    combat_events: Sequence[Mapping[str, object]]
    video_frames: Sequence[VideoFrame]


@dataclass(frozen=True)
class Observation:
    text: str
    evidence_ticks: tuple[int, ...]


class EpisodeAnalyzer(Protocol):
    async def analyze(self, data: AnalysisInput) -> Sequence[Observation]:
        """Return observations grounded in the supplied telemetry or video."""


def checkpoint_observations(episode: dict) -> list[Observation]:
    """Describe only measurements inside the episode, through the checkpoint inclusive."""
    tick, player = episode["tick"], episode["player_id"]
    frames = [f for f in episode["frames"] if f["tick"] <= tick and f["hero"]]
    events = [e for e in episode["events"] if e["tick"] <= tick]
    result = []
    if len(frames) >= 2:
        first, last = frames[-2:]
        changes = []
        for field, label in (("health", "здоровье"), ("mana", "мана")):
            a, b = first["hero"].get(field), last["hero"].get(field)
            if a is not None and b is not None:
                changes.append(f"{label} {a:.0f} → {b:.0f}")
        if changes:
            result.append(Observation("На двух последних снимках " + ", ".join(changes) + ".",
                                      (first["tick"], last["tick"])))

    for actor, label in (("target", "Получено"), ("source", "Нанесено")):
        damage = [e for e in events if e["kind"] == "damage" and (e.get(actor) or {}).get("player_id") == player]
        known = [e for e in damage if e.get("damage_amount") is not None]
        if known:
            amount = sum(e["damage_amount"] for e in known)
            qualifier = " Часть значений отсутствует." if len(known) < len(damage) else ""
            scope = " по всем целям" if actor == "source" else ""
            result.append(Observation(f"{label} {amount} ед. урона{scope}.{qualifier}",
                                      tuple(dict.fromkeys(e["tick"] for e in known))))

    for kind, label in (("ability_cast", "Применений способностей"), ("item_use", "Использований предметов")):
        uses = [e for e in events if e["kind"] == kind and (e.get("source") or {}).get("player_id") == player]
        if uses:
            result.append(Observation(f"{label} — {len(uses)}.",
                                      tuple(dict.fromkeys(e["tick"] for e in uses))))
    return result
