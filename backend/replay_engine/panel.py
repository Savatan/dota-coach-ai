"""Control the visible 16:9 replay panel when spectator bindings consume F8."""
import ctypes
import re
import time
from ctypes import wintypes

from .jobs import RenderError
from .recorder import read_frame
from .synchronizer import ocr, perspective, read_clock


def active_demo(text, match):
    states = re.findall(r"\[HostStateManager\] Host activate: (.*)|(\[CommandLine\] command line arguments:|Host deactivate:|ShutdownSource2Logging)", text)
    return bool(states and states[-1][0].strip().lower() == f"playing demo (replays/{match}.dem)")


def layout(image):
    # Centre of transport buttons. Panel height changes with camera and fog options.
    for y in (185, 135, 225):
        label = image.crop((1655, y + 25, 1910, y + 65))
        ru = ocr(label, "ru").upper()
        if ("МОМЕНТ" in ru or "СЛЕДУЮЩИЙ" in ru or "NEXT" in ocr(label).upper()
                or "МОМЕНТ" in ocr(image.crop((1690, y + 30, 1880, y + 61)), "ru").upper()):
            return y
    return None


def paused(image, y):
    # Triangle vs two separate bars in the central button.
    center = image.crop((1782, y - 3, 1786, y + 3)).convert("L")
    return sum(center.tobytes()) / 24 > 133


class Panel:
    def __init__(self, demo):
        self.demo = demo
        self.job = demo.job

    def log(self, offset=None):
        with self.demo.log.open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 8_000_000) if offset is None else offset)
            return f.read().decode("utf-8", "replace")

    def guard(self):
        if not self.demo.focused() or not active_demo(self.log(), self.job.data["match_id"]):
            raise RenderError("Не подтверждены окно и текущий повтор в console.log.")

    def image(self):
        self.guard()
        return read_frame(self.job, hwnd=self.demo.hwnd)

    def click(self, x, y, cleanup=False):
        if not cleanup:
            self.job.check()
        self.guard()
        user = ctypes.windll.user32
        rect, origin = wintypes.RECT(), wintypes.POINT()
        if not (user.GetClientRect(self.demo.hwnd, ctypes.byref(rect))
                and user.ClientToScreen(self.demo.hwnd, ctypes.byref(origin))
                and abs(rect.right / max(1, rect.bottom) - 16/9) < .01):
            raise RenderError("Требуется окно Dota 2 формата 16:9.")
        point = wintypes.POINT(origin.x + round(x * rect.right / 1920), origin.y + round(y * rect.bottom / 1080))
        user.SetCursorPos(point.x, point.y)
        time.sleep(.09)
        actual = wintypes.POINT()
        if (not user.GetCursorPos(ctypes.byref(actual)) or user.WindowFromPoint(actual) != self.demo.hwnd
                or abs(actual.x - point.x) + abs(actual.y - point.y) > 2 or not self.demo.focused()):
            raise RenderError("Курсор вне панели повтора или окно перекрыто.")
        user.mouse_event(2, 0, 0, 0, 0)
        try:
            time.sleep(.055)
        finally:
            user.mouse_event(4, 0, 0, 0, 0)
        time.sleep(.25)

    def select(self, player, roster):
        image = self.image()
        y = layout(image)
        if not y:
            raise RenderError("Не видны кнопки просмотра повтора.")
        if not paused(image, y):
            self.click(1784, y)
            image = self.image()
            if layout(image) != y or not paused(image, y):
                raise RenderError("Не удалось поставить повтор на паузу.")
        if y == 135:
            self.click(1855, 72)
            image = self.image()
            y = layout(image)
        if y == 225:
            self.click(1887, 124)
            menu = self.image().crop((1690, 133, 1919, 388))
            if "ГЛАЗАМИ" not in ocr(menu, "ru").upper() and "PLAYER" not in ocr(menu).upper():
                raise RenderError("Не найден пункт «Глазами игрока».")
            self.click(1789, 222)
            image = self.image()
        if layout(image) != 185:
            raise RenderError("Разверните настройки камеры повтора.")
        if not perspective(image, player):
            ids = sorted(p["player_id"] for p in roster)
            if ids != list(range(10)):
                raise RenderError("Не удалось определить расположение портретов команд.")
            slot = ids.index(player["player_id"])
            self.click((577 if slot < 5 else 1094) + (slot % 5) * 62, 18)
            image = self.image()
        self.verify(image, player)

    def verify(self, image, player):
        if layout(image) != 185 or not paused(image, 185) or not perspective(image, player):
            raise RenderError("Не подтверждены пауза и камера выбранного игрока. Проверьте панель повтора.")
        speed = image.crop((1760, 296, 1816, 328))
        if not any(re.fullmatch(r"[1lI][xх×]", "".join(ocr(speed, lang).split()), re.I)
                   for lang in ("ru", "en-US")):
            raise RenderError("Не подтверждена скорость воспроизведения 1×.")

    def transport(self, play, cleanup=False):
        if cleanup and self.job.stop.is_set():
            # Only click during cancellation if the replay controls are still present.
            from .jobs import Job
            image = read_frame(Job(self.job.path, "", 0, "", 5), hwnd=self.demo.hwnd)
        else:
            image = self.image()
        if layout(image) != 185:
            raise RenderError("Панель воспроизведения скрыта.")
        if paused(image, 185) == play:
            self.click(1784, 185, cleanup=cleanup)

    def jump(self, x):
        if not 1668 <= x <= 1900:
            raise RenderError("Точка перемотки выходит за пределы шкалы повтора.")
        offset = self.demo.log.stat().st_size
        self.click(x, 269)
        for _ in range(35):
            self.job.wait(.15)
            ticks = re.findall(r"\[Demo\] Demo Skipping finished at tick (\d+)", self.log(offset))
            if ticks:
                return int(ticks[-1])
        raise RenderError("Клиент не подтвердил тик перемотки в console.log.")

    def seek(self, episode, interval, player):
        total = episode.get("last_tick")
        if not total:
            raise RenderError("Нет длительности демки для управления шкалой.")
        target = episode["tick"] - round(20 / interval)
        # Calibrate with the actual logged demo ticks. The thumb itself is not clickable.
        x = 1667.625 + 241 * target / total
        away = -17 if x > 1690 else 17
        for _ in range(3):
            image = self.image()
            self.verify(image, player)
            # If the thumb is already near the destination, move it away first.
            if max(image.crop((int(x)-6, 259, int(x)+7, 263)).convert("L").getextrema()) > 135:
                self.jump(x + away)
            tick = self.jump(x)
            delay = (target - tick) * interval
            if .3 <= delay <= 24:
                break
            x += (target - tick - round(3 / interval)) * 241 / total
        else:
            raise RenderError("Не удалось откалибровать положение ползунка.")
        # A paused skip leaves a stale HUD clock until playback advances.
        self.click(1784, 185)
        try:
            self.job.wait(max(0, delay - .37))
        finally:
            if self.demo.focused():
                self.click(1784, 185, cleanup=True)
        image = self.image()
        self.verify(image, player)
        clock = read_clock(image)
        if clock is None or abs(clock + .5 - (episode["game_time_seconds"] - 20)) > 1:
            raise RenderError(f"Время после перемотки не подтверждено. Показание HUD в секундах: {clock}.")
        return tick, clock
