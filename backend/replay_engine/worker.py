import os
import tempfile
import shutil
import time
from pathlib import Path

from ..sync_video import register
from .demo_controller import Demo
from .dota_launcher import discover, find_demo, open_replay, stage_demo
from .jobs import RenderError
from .obs_controller import OBS
from .recorder import WindowRecording, process
from .synchronizer import measure


class Worker:
    def __init__(self, replays):
        self.replays = replays

    def __call__(self, job):
        job.update("opening_replay")
        info = job.data
        match, pid = info["match_id"], info["player_id"]
        storage = self.replays.storage
        replay = self.replays.replay(match)
        player = replay.player(pid)
        episode = replay.episode(pid, info["episode_id"])
        interval = replay.info.get("tick_interval_seconds")
        if (episode["kind"] != "death" or not interval or episode["game_time_seconds"] is None
                or episode["game_time_seconds"] < 20):
            raise RenderError("Автозапись поддерживает подтверждённую смерть после 00:20 с известным временем.")
        install = discover()
        source = find_demo(storage, install, match)
        mode = os.getenv("DOTACOACH_CAPTURE", "obs" if os.getenv("OBS_WEBSOCKET_PASSWORD") else "window")
        if mode not in {"obs", "window"}:
            raise RenderError("Выберите DOTACOACH_CAPTURE=obs или window.")
        if mode == "obs" and not os.getenv("OBS_WEBSOCKET_PASSWORD"):
            raise RenderError("Настройте OBS WebSocket или выберите DOTACOACH_CAPTURE=window перед запуском.")
        job.check()
        name = stage_demo(source, install)
        hwnd, launched = open_replay(install, name, job)
        job.data.update(launched_client=launched, capture=mode)
        demo = Demo(install, hwnd, job)
        demo.loaded(match, launched)
        job.update("selecting_player")
        demo.select(player, replay.roster)
        job.update("seeking")
        observed_tick, clock = demo.seek(dict(episode, last_tick=replay.info.get("last_tick")), interval, player)
        job.data.update(seek_tick=observed_tick, start_clock=clock)
        job.check()
        videos = storage / "videos"
        videos.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=videos, prefix=".capture-") as directory:
            temp = Path(directory)
            recorder = (OBS(os.getenv("DOTACOACH_SCENE", "Dota 2")) if mode == "obs"
                        else WindowRecording(temp / "capture.mkv", hwnd))
            with recorder:
                job.check()
                recorder.start(job)
                try:
                    demo.command("demo_resume")
                    job.update("recording", f"Часы при старте {clock} с. Тик перемотки {observed_tick if observed_tick is not None else 'не указан'}.")
                    # This only sizes the recording. It is never a sync point.
                    end = time.monotonic() + 35
                    while time.monotonic() < end:
                        job.wait(.2)
                        if not demo.focused():
                            raise RenderError("Окно игры потеряло фокус во время записи.")
                finally:
                    if demo.focused():
                        demo.command("demo_pause", cleanup=True)
                raw = recorder.stop()
            job.update("processing_video")
            rendered = temp / "render.mp4"
            duration = process(job, raw, rendered)
            job.update("synchronizing")
            try:
                anchor = measure(job, rendered, duration, episode, player)
            except RenderError:
                # Quarantine for local diagnosis, never index a failed calibration.
                rendered.rename(job.path.with_suffix(".mp4"))
                raise
            job.check()
            output = videos / f"auto-{match}-{pid}-{episode['tick']}-{info['id']}.mp4"
            # Windows keeps the private TemporaryDirectory ACL on rename.
            # A new file inherits the same access as the public manifest.
            with output.open("xb") as dest:
                try:
                    with rendered.open("rb") as src:
                        shutil.copyfileobj(src, dest, length=1024 * 1024)
                except Exception:
                    dest.close()
                    output.unlink(missing_ok=True)
                    raise
            try:
                # The manifest is the publication step. Only verified video is exposed.
                with job.lock:
                    job.check()
                    register(storage, match, pid, episode["id"], output.name, duration, anchor, normal_speed=True,
                             confirmed_clock=bool(job.data.get("clock_edges")))
                    job.data["file"] = output.name
            except Exception:
                output.unlink(missing_ok=True)
                raise
