import json
import logging
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, Request

STAGES = ("pending", "opening_replay", "loading", "selecting_player", "seeking",
          "recording", "processing_video", "synchronizing", "completed", "failed", "cancelled")
FINAL = set(STAGES[-3:])
logger = logging.getLogger(__name__)


class RenderError(RuntimeError):
    """Only vetted messages from the engine are returned to the browser."""


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, path, match, player, episode, timeout):
        self.path = path
        self.stop = threading.Event()
        self.deadline = time.monotonic() + timeout
        self.lock = threading.RLock()
        self.data = dict(id=path.stem, match_id=match, player_id=player, episode_id=episode,
                         status="pending", message="", history=[])

    def check(self):
        if self.stop.is_set():
            raise Cancelled
        if time.monotonic() > self.deadline:
            raise RenderError("Истекло время подготовки эпизода.")

    def wait(self, seconds):
        self.stop.wait(seconds)
        self.check()

    def update(self, status, message=""):
        if status not in STAGES:
            raise ValueError(status)
        with self.lock:
            self.data.update(status=status, message=message)
            self.data["history"].append(dict(status=status, at=time.time(), message=message))
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
            temp.replace(self.path)

    def public(self):
        with self.lock:
            return dict(self.data, history=self.data["history"].copy())


@contextmanager
def exclusive(path: Path):
    # The OS releases byte-range locks on process exit, including abnormal exit.
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RenderError("Другой процесс уже управляет Dota 2.") from exc
        yield


class Jobs:
    def __init__(self, root, runner, timeout=300):
        self.root, self.runner, self.timeout = root, runner, timeout
        root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.active = None
        self.thread = None

    def shutdown(self):
        with self.lock:
            if self.active:
                self.active.stop.set()
        if self.thread:
            self.thread.join(timeout=18)

    def start(self, match, player, episode):
        with self.lock:
            if self.active and self.active.data["status"] not in FINAL:
                raise HTTPException(409, "Уже готовится другой эпизод. Дождитесь окончания или отмените задачу.")
            job = Job(self.root / f"{uuid4().hex}.json", match, player, episode, self.timeout)
            job.update("pending")
            self.active = job
            self.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
            self.thread.start()
            return job.public()

    def _run(self, job):
        try:
            with exclusive(self.root / "client.lock"):
                job.check()
                self.runner(job)
            job.update("completed")
        except Cancelled:
            job.update("cancelled", "Подготовка отменена.")
        except RenderError as exc:
            job.update("failed", str(exc))
        except Exception as exc:
            logger.error("Replay job %s failed: %s", job.path.stem, type(exc).__name__)
            job.update("failed", f"Ошибка обработки ({type(exc).__name__}). Проверьте локальные настройки.")

    def get(self, job_id, cancel=False):
        if not re.fullmatch("[a-f0-9]{32}", job_id):
            raise LookupError("Задача не найдена.")
        with self.lock:
            if self.active and self.active.path.stem == job_id:
                with self.active.lock:
                    if cancel and self.active.data["status"] not in FINAL:
                        self.active.stop.set()
                    return self.active.public()
            path = self.root / f"{job_id}.json"
            if not path.is_file():
                raise LookupError("Задача не найдена.")
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["status"] not in FINAL:
                try:
                    with exclusive(self.root / "client.lock"):
                        data.update(status="failed", message="Исполнитель был остановлен. Повторите задачу.")
                except RenderError:
                    pass
            return data


def local_only(request: Request):
    if (request.client is None or request.client.host not in ("127.0.0.1", "::1")
            or request.url.hostname not in ("localhost", "127.0.0.1", "::1")
            or request.headers.get("origin", str(request.base_url).rstrip("/")) != str(request.base_url).rstrip("/")
            or request.headers.get("x-dotacoach-local") != "1"):
        raise HTTPException(403, "Управление клиентом доступно только с локальной страницы.")


def add_routes(app, replays, runner):
    jobs = Jobs(replays.storage / "render-jobs", runner)
    app.state.render_jobs = jobs

    @app.post("/api/matches/{match_id}/players/{player_id}/episodes/{episode_id}/render", status_code=202)
    def start(match_id: str, player_id: int, episode_id: str, request: Request):
        local_only(request)
        if not re.fullmatch("[0-9]{1,20}", match_id) or not re.fullmatch("[0-9]+-[0-9]+", episode_id):
            raise HTTPException(422, "Некорректный идентификатор.")
        replays.replay(match_id).episode(player_id, episode_id)
        return jobs.start(match_id, player_id, episode_id)

    @app.get("/api/render-jobs/{job_id}")
    def status(job_id: str, request: Request):
        local_only(request)
        return jobs.get(job_id)

    @app.delete("/api/render-jobs/{job_id}")
    def cancel(job_id: str, request: Request):
        local_only(request)
        return jobs.get(job_id, cancel=True)

    @app.post("/api/render-jobs/{job_id}/retry", status_code=202)
    def retry(job_id: str, request: Request):
        local_only(request)
        data = jobs.get(job_id)
        if data["status"] not in FINAL:
            raise HTTPException(409, "Задача ещё выполняется.")
        return jobs.start(data["match_id"], data["player_id"], data["episode_id"])
