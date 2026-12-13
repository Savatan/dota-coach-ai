from pathlib import Path
from typing import Annotated

import ijson
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .media import VIDEO_TYPES, ClipStore
from .replays import ReplayStore


ROOT = Path(__file__).resolve().parents[1]


def create_app(storage: Path | None = None, serve_frontend: bool = True) -> FastAPI:
    storage = storage if storage is not None else ROOT / "storage"
    app = FastAPI(title="DotaCoach Replay Inspector")
    replays = ReplayStore(storage)
    clips = ClipStore(storage / "videos")

    @app.exception_handler(LookupError)
    async def handle_missing(_request, exc: LookupError):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    def read_replay(match_id: str):
        try:
            return replays.replay(match_id)
        except (ValueError, ijson.JSONError, OSError) as exc:
            raise HTTPException(422, "Выгрузка матча повреждена или ещё записывается.") from exc

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/matches")
    def matches():
        return replays.matches()

    @app.get("/api/matches/{match_id}")
    def match(match_id: str):
        replay = read_replay(match_id)
        return {**replay.info, "preferred_player_id": replay.preferred_player, "player_count": len(replay.players)}

    @app.get("/api/matches/{match_id}/players")
    def players(match_id: str):
        return list(read_replay(match_id).players.values())

    player_path = "/api/matches/{match_id}/players/{player_id}"

    @app.get(player_path + "/episodes")
    def episodes(match_id: str, player_id: int):
        return read_replay(match_id).episodes(player_id)

    @app.get(player_path + "/episodes/{episode_id}")
    def episode(match_id: str, player_id: int, episode_id: str):
        item = read_replay(match_id).episode(player_id, episode_id)
        clip = clips.for_tick(match_id, player_id, item["tick"])
        return {**item, "video": clip.public() if clip else None}

    @app.get(player_path + "/state")
    def state(match_id: str, player_id: int, tick: Annotated[int, Query(ge=0)]):
        return read_replay(match_id).state(player_id, tick)

    @app.api_route("/api/videos/{clip_id}", methods=["GET", "HEAD"])
    def video(clip_id: str):
        clip = clips.by_id(clip_id)
        return FileResponse(clip.file, media_type=VIDEO_TYPES[clip.file.suffix.lower()])

    frontend = ROOT / "frontend" / "dist"
    if serve_frontend and (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="inspector")
    return app


app = create_app()
