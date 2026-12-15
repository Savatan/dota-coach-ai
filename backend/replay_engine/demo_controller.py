"""Replay-only control via the spectator panel and -condebug, with optional F8."""
import ctypes
import os
import re
import time
from uuid import uuid4

from .dota_launcher import game_window
from .jobs import RenderError
from .recorder import read_frame
from .panel import Panel, active_demo, layout
from .synchronizer import perspective, read_clock, replay_controls

# Neither filenames from uploads nor player names are interpreted as console text.
ALLOWED = re.compile(r"(?:demo_(?:info|pause|resume|timescale 1|gototick [0-9]+)|spec_player (?:[1-9]|10))")
HEADER = "// DotaCoach replay controller\n"


def current_tick(output):
    match = re.search(r"\b(?:current|playback|demo)\s+tick\s*[:=]\s*(\d+)", output, re.I)
    return int(match[1]) if match else None


def playing_match(output, match):
    return bool(re.search(rf"(?<![\w-]){re.escape(match)}\.dem\b", output, re.I))


class Demo:
    def __init__(self, install, hwnd, job):
        self.install, self.hwnd, self.job = install, hwnd, job
        self.cfg = install.game / "cfg/dotacoach_replay.cfg"
        self.log = install.game / "console.log"
        self.verified = False
        self.panel = None

    def focused(self):
        return game_window(self.install) == self.hwnd and ctypes.windll.user32.GetForegroundWindow() == self.hwnd

    def command(self, *commands, cleanup=False):
        if not commands or not all(ALLOWED.fullmatch(c) for c in commands):
            raise RenderError("Команда не входит в список управления реплеем.")
        if not self.verified and commands != ("demo_info",):
            raise RenderError("Нет подтверждения загруженной демки.")
        if self.panel and commands in (("demo_pause",), ("demo_resume",)):
            return self.panel.transport(commands[0] == "demo_resume", cleanup)
        if not self.log.is_file():
            raise RenderError("Нет console.log. Запустите Dota 2 с параметром -condebug.")
        if self.cfg.is_symlink() or self.cfg.exists() and not self.cfg.read_text(encoding="utf-8").startswith(HEADER):
            raise RenderError("Имя dotacoach_replay.cfg занято сторонним файлом.")
        token = "DCA" + uuid4().hex
        offset = self.log.stat().st_size
        tmp = self.cfg.with_name(token + ".cfg")
        tmp.write_text(HEADER + "\n".join([f"echo {token}A", *commands, f"echo {token}B", ""]), encoding="ascii")
        tmp.replace(self.cfg)
        try:
            if not cleanup:
                self.job.check()
            if not self.focused():
                raise RenderError("Фокус вне Dota 2. Откройте окно реплея и повторите задачу.")
            user = ctypes.windll.user32
            user.keybd_event(0x77, 0x42, 0, 0)
            user.keybd_event(0x77, 0x42, 2, 0)
            until = time.monotonic() + 4
            while time.monotonic() < until:
                with self.log.open("rb") as stream:
                    stream.seek(offset)
                    contents = stream.read(1024 * 1024).decode("utf-8", "replace")
                _, sep, body = contents.partition(token + "A")
                result, done, _ = body.partition(token + "B")
                if sep and done:
                    if re.search(r"Unknown command|not allowed|unrecognized command", result, re.I):
                        raise RenderError("Клиент не поддерживает запрошенную команду реплея.")
                    return result
                if cleanup:
                    time.sleep(.1)
                else:
                    self.job.wait(.1)
            raise RenderError("Не получен ответ из console.log. Проверьте привязку F8 и -condebug.")
        finally:
            self.cfg.write_text(HEADER, encoding="ascii")

    def loaded(self, match, launched):
        if not launched and not self.log.is_file():
            raise RenderError("Нужен перезапуск Dota 2 с -condebug. Инструкция в README Replay Engine.")
        until = time.monotonic() + (90 if launched else 15)
        last_failure = None
        while time.monotonic() < until:
            self.job.wait(.6)
            if not self.focused():
                continue
            panel = Panel(self)
            valid = self.log.is_file() and active_demo(panel.log(), match)
            if launched and not valid:
                continue
            try:
                image = read_frame(self.job, hwnd=self.hwnd)
                last_failure = None
            except RenderError as exc:
                if not launched:
                    raise
                last_failure = exc
                continue
            if valid and layout(image):
                self.panel = panel
                self.verified = True
                return
            if not valid and layout(image) and os.getenv("DOTACOACH_CONTROL") != "f8":
                raise RenderError("Журнал не подтверждает выбранный матч. Закройте Dota 2 и повторите задание.")
            if valid or os.getenv("DOTACOACH_CONTROL") != "f8" or not replay_controls(image):
                continue
            report = self.command("demo_info")
            if not playing_match(report, match):
                raise RenderError("demo_info не подтвердил имя нужной демки. Закройте клиент и повторите запуск через Steam.")
            self.verified = True
            return
        if last_failure:
            raise RenderError("Клиент открыл демку, но не отдал кадры. Проверьте загрузку и версию реплея.") from last_failure
        raise RenderError("Не видны кнопки реплея. Разверните панель повтора, проверьте фокус и версию Dota 2.")

    def select(self, player, roster):
        if self.panel:
            return self.panel.select(player, roster)
        self.command("demo_pause", "demo_timescale 1")
        if not perspective(read_frame(self.job, hwnd=self.hwnd), player):
            # spec_player takes a spectator slot, not a Manta player_id.
            slot = next(i for i, p in enumerate(roster, 1) if p["player_id"] == player["player_id"])
            self.command(f"spec_player {slot}")
            self.job.wait(.6)
            if not perspective(read_frame(self.job, hwnd=self.hwnd), player):
                raise RenderError("Камера не подтверждена. В панели повтора выберите «Глазами игрока» и нужного героя, затем повторите.")

    def seek(self, episode, interval, player):
        if self.panel:
            return self.panel.seek(episode, interval, player)
        target = max(0, episode["tick"] - round(20 / interval))
        expected = episode["game_time_seconds"] - (episode["tick"] - target) * interval
        self.command(f"demo_gototick {target}")
        until = time.monotonic() + 25
        previous = None
        while time.monotonic() < until:
            self.job.wait(.45)
            self.command("demo_pause")
            position = current_tick(self.command("demo_info"))
            image = read_frame(self.job, hwnd=self.hwnd)
            clock = read_clock(image)
            if (clock is not None and abs(clock + .5 - expected) < 1.5 and previous == clock
                    and (position is None or abs(position - target) <= round(1.5 / interval))
                    and perspective(image, player)):
                return position, clock
            previous = clock
        raise RenderError("Не подтверждена остановка перемотки на игровых часах. Проверьте версию реплея и HUD.")
