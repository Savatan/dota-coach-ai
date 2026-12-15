import ctypes
import hashlib
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .jobs import RenderError


@dataclass(frozen=True)
class Install:
    steam: Path
    game: Path

    @property
    def executable(self):
        return self.game.parent / "bin/win64/dota2.exe"


def discover():
    import winreg
    steam = os.getenv("DOTACOACH_STEAM")
    if not steam:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                steam = winreg.QueryValueEx(key, "SteamPath")[0]
        except OSError:
            steam = Path(os.getenv("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam"
    steam = Path(steam)
    if not (steam / "steam.exe").is_file():
        raise RenderError("Не найден Steam. Укажите его каталог через DOTACOACH_STEAM.")
    roots = [steam]
    libraries = steam / "steamapps/libraryfolders.vdf"
    if libraries.exists():
        paths = re.findall(r'"path"\s+"([^"]+)"', libraries.read_text(encoding="utf-8-sig"))
        roots.extend(Path(p.replace("\\\\", "\\")) for p in paths)
    for root in roots:
        app = Install(steam / "steam.exe", root / "steamapps/common/dota 2 beta/game/dota")
        if app.executable.is_file():
            return app
    raise RenderError("Не найден установленный клиент Dota 2 в библиотеках Steam.")


def find_demo(storage, install, match):
    if not re.fullmatch(r"[0-9]{1,20}", match):
        raise RenderError("Некорректный ID матча.")
    for folder in (storage / "demos", storage.parent / "replays", install.game / "replays"):
        path = folder / f"{match}.dem"
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as stream:
                header = stream.read(16)
            if (header[:8] != b"PBDEMS2\0" or len(header) != 16
                    or not 16 <= int.from_bytes(header[8:12], "little") < path.stat().st_size):
                raise RenderError("Неполный или повреждённый .dem Source 2. Загрузите оригинал повторно.")
            return path
    raise RenderError("Оригинал .dem не найден. Загрузите его один раз в локальном режиме.")


def stage_demo(source, install):
    target = install.game / "replays" / source.name
    target.parent.mkdir(exist_ok=True)
    if target.exists():
        if target.is_symlink():
            raise RenderError("Проверьте путь к реплею в каталоге Dota 2.")
        if not source.samefile(target):
            with source.open("rb") as a, target.open("rb") as b:
                if hashlib.file_digest(a, "sha256").digest() != hashlib.file_digest(b, "sha256").digest():
                    raise RenderError("В клиенте уже есть другой .dem с таким именем.")
    else:
        with target.open("xb") as dest, source.open("rb") as src:
            shutil.copyfileobj(src, dest, length=1024 * 1024)
    return "replays/" + target.stem


def game_window(install):
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user.FindWindowW.restype = wintypes.HWND
    hwnd = user.FindWindowW(None, "Dota 2")
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    kernel.OpenProcess.restype = wintypes.HANDLE
    # Query the executable name only. No process memory access.
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        raise RenderError("Не удалось подтвердить окно Dota 2.")
    try:
        name, size = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        if not kernel.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, name, ctypes.byref(size)) or Path(name.value) != install.executable:
            raise RenderError("Окно не принадлежит установленному клиенту Dota 2.")
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))
    return hwnd


def open_replay(install, name, job):
    if not re.fullmatch(r"replays/[0-9]+", name):
        raise RenderError("Некорректный путь к реплею.")
    hwnd = game_window(install)
    launched = hwnd is None
    if launched:
        subprocess.Popen([str(install.steam), "-applaunch", "570", "-novid", "-condebug", "+playdemo", name])
    job.update("loading")
    until = time.monotonic() + 90
    while not hwnd and time.monotonic() < until:
        job.wait(.5)
        hwnd = game_window(install)
    if not hwnd:
        raise RenderError("Клиент не открыл окно за 90 с. Проверьте Steam и совместимость демки.")
    if not ctypes.windll.user32.IsIconic(hwnd):
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    return hwnd, launched
