"""Create a local episode manifest from measured positions in the final OBS file."""

import argparse
import re
from pathlib import Path

from .media import VIDEO_TYPES, VideoMetadata
from .replays import ReplayStore


def register(storage: Path, match: str, player: int, episode: str, file: str, duration: float,
             checkpoint: float, *, normal_speed: bool = False, confirmed_clock: bool = False,
             start: float | None = None, end: float | None = None) -> Path:
    root = (storage / "videos").resolve()
    path = root / file
    if (path.name != file or not re.fullmatch(r"[a-zA-Z0-9_-]+", path.stem)
            or path.suffix.lower() not in VIDEO_TYPES or not path.resolve().is_relative_to(root)
            or not path.is_file() or not path.stat().st_size):
        raise ValueError("Укажите имя существующего MP4/WebM в storage/videos (латиница, цифры, - и _).")
    replay = ReplayStore(storage).replay(match)
    item = replay.episode(player, episode)
    left, tick, right = item["start_tick"], item["tick"], item["end_tick"]
    if left is None or right is None or not left < tick < right:
        raise ValueError("Нет границ окна по обе стороны события. Задайте точки вручную.")
    if normal_speed and start is None and end is None:
        interval = replay.info["tick_interval_seconds"]
        start = round(checkpoint - (tick - left) * interval, 5)
        end = round(checkpoint + (right - tick) * interval, 5)
    elif normal_speed or start is None or end is None:
        raise ValueError("Укажите --normal-speed для непрерывной записи 1× или обе отметки --start и --end.")
    if not 0 <= start < checkpoint < end <= duration:
        raise ValueError("Проверьте отметки и длительность. Запись должна покрывать всё окно эпизода.")
    start_clock = None
    if confirmed_clock and normal_speed and item["game_time_seconds"] is not None:
        start_clock = round(item["game_time_seconds"] - (tick - left) * interval, 5)
    metadata = VideoMetadata(match_id=match, player_id=player, file=file, start_tick=left, end_tick=right,
                             duration_seconds=duration, start_game_time_seconds=start_clock,
                             sync_points=[{"tick": t, "video_seconds": s}
                                          for t, s in ((left, start), (tick, checkpoint), (right, end))])
    target = path.with_suffix(".json")
    with target.open("x", encoding="utf-8") as output:
        output.write(metadata.model_dump_json(indent=2) + "\n")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--match", required=True)
    parser.add_argument("--player", required=True, type=int)
    parser.add_argument("--episode", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--duration", required=True, type=float)
    parser.add_argument("--checkpoint", required=True, type=float)
    parser.add_argument("--normal-speed", action="store_true")
    parser.add_argument("--start", type=float)
    parser.add_argument("--end", type=float)
    try:
        print(register(Path(__file__).resolve().parents[1] / "storage", **vars(parser.parse_args())))
    except FileExistsError:
        parser.error("Манифест уже существует. Проверьте его или выберите другое имя записи.")
    except (ValueError, LookupError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
