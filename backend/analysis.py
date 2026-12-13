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
