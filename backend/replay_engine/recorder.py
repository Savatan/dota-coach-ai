import io
import subprocess
import time
from pathlib import Path

from .jobs import RenderError

FPS = 60


def ffmpeg():
    import imageio_ffmpeg
    return [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostats"]


def run(job, args, timeout=60):
    # communicate drains both pipes while a long decode is in progress.
    with subprocess.Popen(ffmpeg() + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            until = time.monotonic() + timeout
            while True:
                job.check()
                try:
                    output, _ = proc.communicate(timeout=.4)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= until:
                        raise RenderError("FFmpeg не получил кадры в отведённое время.")
            if proc.returncode:
                raise RenderError("FFmpeg не смог обработать запись. Проверьте кодек, NVENC и окно Dota 2.")
            return output
        finally:
            if proc.poll() is None:
                proc.kill()


def capture_source(hwnd):
    # Never fall back to desktop duplication, even when the game is minimized.
    if not isinstance(hwnd, int) or hwnd <= 0:
        raise RenderError("Нет окна клиента Dota 2.")
    return (f"gfxcapture=hwnd={hwnd}:capture_cursor=0:max_framerate=60:width=1920:height=1080:"
            "resize_mode=scale,hwdownload,format=bgra")


def read_frame(job, *, hwnd=None, path=None, seconds=0):
    from PIL import Image
    if hwnd is not None:
        source = ["-filter_complex", capture_source(hwnd)]
    else:
        source = ["-ss", str(seconds), "-i", str(path)]
    data = run(job, source + ["-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "pipe:1"], 8)
    if not data:
        raise RenderError("Нет кадра в окне Dota 2 или в видеозаписи.")
    return Image.open(io.BytesIO(data)).convert("RGB")


class WindowRecording:
    def __init__(self, path: Path, hwnd: int):
        self.path, self.hwnd, self.proc = path, hwnd, None

    def __enter__(self):
        return self

    def start(self, job):
        args = ["-n", "-filter_complex", capture_source(self.hwnd) + ",fps=60,format=yuv420p",
                "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-g", "60",
                "-t", "65", "-flush_packets", "1", "-cluster_time_limit", "300", str(self.path)]
        self.proc = subprocess.Popen(ffmpeg() + args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        until = time.monotonic() + 10
        while self.proc.poll() is None and time.monotonic() < until:
            if self.path.is_file() and self.path.stat().st_size > 2048:
                return
            job.wait(.15)
        raise RenderError("Нет записанных кадров. Проверьте Windows Graphics Capture и NVENC H.264.")

    def stop(self):
        if not self.proc:
            raise RenderError("Запись не запущена.")
        proc, self.proc = self.proc, None
        try:
            if proc.poll() is None:
                proc.communicate(input=b"q\n", timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise RenderError("FFmpeg не завершил запись вовремя.")
        if proc.returncode:
            raise RenderError("Ошибка захвата окна Dota 2.")
        return self.path

    def __exit__(self, *_):
        if self.proc:
            self.stop()


def process(job, source, target):
    if not source.is_file() or source.stat().st_size < 2048:
        raise RenderError("Файл записи пуст или повреждён.")
    # Keep only game pixels. Do not copy a user's global OBS mic/desktop tracks.
    run(job, ["-n", "-xerror", "-i", str(source), "-map", "0:v:0", "-an", "-map_metadata", "-1",
              "-c:v", "copy", "-movflags", "+faststart", str(target)])
    # Validate the stream, not just its extension. measure() checks every decoded frame.
    from imageio_ffmpeg import read_frames
    reader = read_frames(str(target))
    try:
        meta = next(reader)
    finally:
        reader.close()
    if meta["codec"] != "h264" or meta["size"] != (1920, 1080) or abs(meta["fps"] - FPS) > .01:
        raise RenderError("Ожидается H.264, 1920×1080, 60 FPS. Проверьте профиль записи.")
    if not 19 <= meta["duration"] <= 75:
        raise RenderError("Длительность записи вне допустимого диапазона.")
    return meta["duration"]
