import asyncio
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import ijson
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .analysis import checkpoint_observations
from .dota_brain.decision_evaluator import analyze
from .dota_brain.conditions import action_context, effects
from .dota_brain.decisions import at_tick, orders
from .dota_brain.context_builder import Timeline
from .media import VIDEO_TYPES, ClipStore
from .import_replay import ReplayImporter
from .replays import ReplayStore


ROOT = Path(__file__).resolve().parents[1]
HASHED_ASSET = re.compile(r"/assets/[\w.-]+-[\w-]{8,}\.[\w]+", re.ASCII)


class FrontendFiles(StaticFiles):
    def __init__(self, **options):
        super().__init__(**options)
        self.compressed = GZipMiddleware(super().__call__, minimum_size=1024, compresslevel=5)

    async def __call__(self, scope, receive, send):
        text_asset = scope["path"].endswith((".css", ".js", ".svg"))
        if text_asset and not any(name == b"range" for name, _ in scope["headers"]):
            await self.compressed(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        asset = path.replace("\\", "/")
        if response.status_code in (200, 304) and HASHED_ASSET.fullmatch(f"/{asset}"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def create_app(storage: Path | None = None, serve_frontend: bool = True, render_runner=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if hasattr(app.state, "render_jobs"):
                await asyncio.to_thread(app.state.render_jobs.shutdown)

    local_install = storage is None
    storage = storage.resolve() if storage is not None else ROOT / "storage"
    app = FastAPI(title="DotaCoach Replay Inspector", lifespan=lifespan)
    origins = [origin.strip() for origin in os.getenv("DOTA_COACH_CORS_ORIGINS", "").split(",") if origin.strip()]
    if origins:
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "HEAD", "POST"],
                           allow_headers=["Content-Type", "Range"], expose_headers=["Accept-Ranges", "Content-Range"])
    replays = ReplayStore(storage)
    clips = ClipStore(storage / "videos")
    if local_install and render_runner is None and os.name == "nt" and os.getenv("DOTACOACH_RENDER") == "1" and not os.getenv("RENDER"):
        from .replay_engine.worker import Worker
        render_runner = Worker(replays)
    if render_runner is not None:
        from .replay_engine.jobs import add_routes
        add_routes(app, replays, render_runner)
    importer = ReplayImporter(replays, ROOT / "replay-parser", keep_demo=render_runner is not None)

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

    @app.post("/api/import")
    async def import_replay(request: Request):
        return await importer.accept(request)

    @app.get("/api/matches/{match_id}")
    def match(match_id: str):
        replay = read_replay(match_id)
        return {**replay.info, "preferred_player_id": replay.preferred_player, "player_count": len(replay.roster)}

    @app.get("/api/matches/{match_id}/players")
    def players(match_id: str):
        return read_replay(match_id).roster

    player_path = "/api/matches/{match_id}/players/{player_id}"

    @app.get(player_path + "/episodes")
    def episodes(match_id: str, player_id: int):
        return read_replay(match_id).episodes(player_id)

    @app.get(player_path + "/episodes/{episode_id}")
    def episode(match_id: str, player_id: int, episode_id: str):
        item = read_replay(match_id).episode(player_id, episode_id)
        clip = clips.for_tick(match_id, player_id, item["tick"], item["start_tick"], item["end_tick"])
        return {**item, "video": clip.public() if clip else None, "observations": checkpoint_observations(item),
                "render_enabled": render_runner is not None}

    @app.get(player_path + "/episodes/{episode_id}/analysis")
    def episode_analysis(match_id: str, player_id: int, episode_id: str,
                         role: Annotated[int | None, Query(ge=1, le=5)] = None,
                         include_context: bool = False):
        return analyze(read_replay(match_id), player_id, episode_id, role, include_context)

    @app.get(player_path + "/context")
    def player_context(match_id: str, player_id: int, tick: Annotated[int, Query(ge=0)],
                       target_player_id: Annotated[int | None, Query(ge=0)] = None):
        timeline = Timeline(read_replay(match_id), player_id)
        return {**action_context(timeline, tick), "visibility": None,
                "action_options": at_tick(timeline, tick, target_player_id), "orders": orders(timeline, tick, tick+1),
                "modifiers": effects(timeline, max(0, tick-timeline.ticks(30)), tick+1)}

    @app.get(player_path + "/state")
    def state(match_id: str, player_id: int, tick: Annotated[int, Query(ge=0)]):
        return read_replay(match_id).state(player_id, tick)

    @app.get(player_path + "/actions")
    def actions(match_id: str, player_id: int, tick: Annotated[int, Query(ge=0)]):
        return read_replay(match_id).actions(player_id, tick)

    @app.api_route("/api/videos/{clip_id}", methods=["GET", "HEAD"])
    def video(clip_id: str):
        clip = clips.by_id(clip_id)
        return FileResponse(clip.file, media_type=VIDEO_TYPES[clip.file.suffix.lower()])

    frontend = ROOT / "frontend" / "dist"
    if serve_frontend and (frontend / "index.html").is_file():
        def page(filename):
            return FileResponse(frontend / filename, media_type="text/html", headers={"Cache-Control": "no-cache"})

        @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        def landing():
            return page("index.html")

        @app.api_route("/inspector", methods=["GET", "HEAD"], include_in_schema=False)
        def replay_inspector():
            return page("inspector.html")

        @app.api_route("/upload", methods=["GET", "HEAD"], include_in_schema=False)
        def replay_upload():
            return page("upload.html")

        app.mount("/", FrontendFiles(directory=frontend), name="inspector")
    return app


app = create_app()
