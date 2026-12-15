import asyncio
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import ijson
from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect

from .replays import Export, ReplayStore, export_header


MAX_REPLAY_BYTES = 512 * 1024 * 1024
SOURCE2_HEADER = b"PBDEMS2\0"


class ReplayImporter:
    def __init__(self, replays: ReplayStore, parser_dir: Path, keep_demo=False):
        self.replays = replays
        self.parser_dir = parser_dir
        self.lock = asyncio.Lock()
        self.keep_demo = keep_demo

    async def accept(self, request: Request) -> dict:
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/octet-stream":
            raise HTTPException(415, "Выберите файл .dem.")
        length = request.headers.get("content-length")
        if length and length.isdecimal() and int(length) > MAX_REPLAY_BYTES:
            raise HTTPException(413, "Размер демки превышает 512 МиБ.")
        if self.lock.locked():
            raise HTTPException(409, "Сейчас уже разбирается другая демка.")

        async with self.lock:
            try:
                self.replays.storage.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(prefix=".import-", dir=self.replays.storage) as directory:
                    replay, export = (Path(directory) / name for name in ("replay.dem", "match.json"))
                    with replay.open("wb") as file:
                        size = 0
                        async for chunk in request.stream():
                            size += len(chunk)
                            if size > MAX_REPLAY_BYTES:
                                raise HTTPException(413, "Размер демки превышает 512 МиБ.")
                            file.write(chunk)
                    with replay.open("rb") as file:
                        if file.read(len(SOURCE2_HEADER)) != SOURCE2_HEADER:
                            raise HTTPException(422, "Выберите оригинальную демку Dota 2 в формате Source 2 (.dem).")
                    await asyncio.to_thread(self.parse, replay, export)
                    stat = export.stat()
                    header = export_header(Export(export, stat.st_size, stat.st_mtime_ns))
                    match_id = header["match_id"]
                    previous = self.replays.catalog().get(match_id)
                    version = header.get("context_version") or 0
                    upgrade = previous and version > (previous[0].get("context_version") or 0)
                    existing = previous is not None and not upgrade
                    if self.keep_demo:
                        originals = self.replays.storage / "demos"
                        originals.mkdir(exist_ok=True)
                        try:
                            (originals / f"{match_id}.dem").hardlink_to(replay)
                        except FileExistsError:
                            pass
                    if not existing:
                        suffix = f"-context{version}" if upgrade else ""
                        destination = self.replays.storage / f"match-{match_id}{suffix}.json"
                        try:
                            destination.hardlink_to(export)
                        except FileExistsError:
                            existing = True
                    return {"match_id": match_id, "already_imported": existing}
            except ClientDisconnect as exc:
                raise HTTPException(400, "Загрузка демки прервана.") from exc
            except subprocess.TimeoutExpired as exc:
                raise HTTPException(504, "Разбор демки занял слишком много времени.") from exc
            except (subprocess.CalledProcessError, ValueError, ijson.JSONError) as exc:
                raise HTTPException(422, "Парсеру не удалось прочитать демку или определить матч.") from exc
            except OSError as exc:
                raise HTTPException(503, "Проверьте установку Go и доступ к локальному хранилищу.") from exc

    def parse(self, replay: Path, export: Path) -> None:
        subprocess.run(
            ["go", "run", "-mod=readonly", ".", "-output", str(export), str(replay)],
            cwd=self.parser_dir, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            check=True, timeout=180,
        )
