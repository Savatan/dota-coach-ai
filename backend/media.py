import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, ValidationError, model_validator


VIDEO_TYPES = {".mp4": "video/mp4", ".webm": "video/webm"}
Tick = Annotated[int, Field(ge=0, strict=True)]
VideoSeconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class SyncPoint(BaseModel):
    tick: Tick
    video_seconds: VideoSeconds


class VideoMetadata(BaseModel):
    match_id: str = Field(pattern=r"^[0-9]+$")
    player_id: Tick
    file: str
    start_tick: Tick
    end_tick: Tick
    start_game_time_seconds: Annotated[float, Field(allow_inf_nan=False)] | None
    duration_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    sync_points: list[SyncPoint] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_anchors(self) -> "VideoMetadata":
        points = self.sync_points
        if points[0].tick != self.start_tick or points[-1].tick != self.end_tick:
            raise ValueError("The first and last sync points must match start_tick and end_tick")
        if points[-1].video_seconds > self.duration_seconds:
            raise ValueError("Sync points must fall within the clip duration")
        if any(a.tick >= b.tick or a.video_seconds >= b.video_seconds for a, b in zip(points, points[1:])):
            raise ValueError("Sync points must be strictly increasing on both timelines")
        return self


@dataclass(frozen=True)
class Clip:
    id: str
    metadata: VideoMetadata
    file: Path

    def public(self) -> dict:
        return {**self.metadata.model_dump(exclude={"file"}), "id": self.id, "url": f"/api/videos/{self.id}"}


class ClipStore:
    def __init__(self, path: Path):
        self.root = path.resolve()

    def clips(self) -> list[Clip]:
        clips = []
        for manifest in sorted(self.root.glob("*.json")):
            if not manifest.stem.isascii() or not all(c.isalnum() or c in "-_" for c in manifest.stem):
                continue
            try:
                data = VideoMetadata.model_validate(json.loads(manifest.read_text(encoding="utf-8-sig")))
                name = Path(data.file)
                if name.is_absolute() or name.drive or len(name.parts) != 1:
                    continue
                file = (self.root / name).resolve()
                if file.is_relative_to(self.root) and file.suffix.lower() in VIDEO_TYPES and file.is_file():
                    clips.append(Clip(manifest.stem, data, file))
            except (OSError, ValueError, ValidationError, RuntimeError):
                continue
        return clips

    def for_tick(self, match_id: str, player_id: int, tick: int,
                 start: int | None = None, end: int | None = None) -> Clip | None:
        suitable = [clip for clip in self.clips() if clip.metadata.match_id == match_id and clip.metadata.player_id == player_id and clip.metadata.start_tick <= tick <= clip.metadata.end_tick]

        def rank(clip: Clip):
            meta = clip.metadata
            overlap = 0 if start is None or end is None else min(end, meta.end_tick) - max(start, meta.start_tick)
            return -overlap, meta.end_tick - meta.start_tick, clip.id

        return min(suitable, key=rank, default=None)

    def by_id(self, clip_id: str) -> Clip:
        clip = next((entry for entry in self.clips() if entry.id == clip_id), None)
        if clip is None:
            raise LookupError("Видео не найдено или его метаданные неполные.")
        return clip
