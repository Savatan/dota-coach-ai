"""Read the 16:9 player HUD; never map a command timestamp to a game tick."""
import asyncio
import re

from .jobs import RenderError
from .recorder import FPS, read_frame, run


def ocr(image, lang="en-US"):
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter
    from PIL import ImageOps

    async def recognize():
        engine = OcrEngine.try_create_from_language(Language(lang))
        if not engine:
            return ""
        gray = ImageOps.invert(ImageOps.autocontrast(image.convert("L"))).resize((image.width * 4, image.height * 4))
        bitmap = SoftwareBitmap(BitmapPixelFormat.GRAY8, *gray.size)
        writer = DataWriter()
        try:
            writer.write_bytes(gray.tobytes())
            bitmap.copy_from_buffer(writer.detach_buffer())
            return (await asyncio.wait_for(engine.recognize_async(bitmap), 4)).text
        finally:
            bitmap.close()
            writer.close()

    return asyncio.run(recognize())


def clock_seconds(text):
    match = re.fullmatch(r"(\d{1,3})[:.•]{1,2}([0-5][0-9])", "".join(text.split()))
    if match and int(match[2]) < 60:
        return int(match[1]) * 60 + int(match[2])
    return None


# Binary 7x9 digit masks for the 1080p Dota HUD, ordered 0..9.
DIGITS = (0x87CFBBF3E7CDB3E, 0x38F060C183060C, 0x187CF83061C71E3E, 0x187C3871C3C1873E,
          0xC38F1E7DFC706, 0xC7CE1C3E3C1873E, 0x43861C3EFFCDBBE, 0x3EFCB830C1860C38,
          0x87CD9B3E7CCDBBE, 0xC7DDF1BF7C3861C)


def hud_clock(pixels):
    def digit(x):
        bits = 0
        for row in range(3, 12):
            for value in pixels[row*60+x:row*60+x+7]:
                bits = (bits << 1) | (value > 155)
        (distance, value), (second, _) = sorted(((bits ^ d).bit_count(), i) for i, d in enumerate(DIGITS))[:2]
        return value if distance <= 12 and second - distance >= 3 else None

    for columns in [(16, 29, 37), (12, 20, 33, 41)]:
        numbers = [digit(x) for x in columns]
        if None not in numbers and numbers[-2] < 6:
            return int("".join(map(str, numbers[:-2]))) * 60 + numbers[-2] * 10 + numbers[-1]
    return None


def read_clock(image):
    seconds = hud_clock(image.crop((930, 22, 990, 38)).convert("L").tobytes())
    if seconds is not None:
        return seconds
    # All crops are relative to the 1920x1080 capture, not monitor coordinates.
    for box, threshold in [((932, 23, 988, 38), 100), ((935, 24, 985, 37), 160),
                           ((939, 23, 980, 38), 155), ((932, 23, 988, 38), 205),
                           ((926, 22, 994, 39), 158)]:
        sample = image.crop(box).convert("L").point(lambda x: 255 if x > threshold else 0)
        text = "".join(ocr(sample).split())
        if text.isdecimal() and len(text) in (3, 4) and threshold >= 200:
            text = text[:-2] + ":" + text[-2:]
        seconds = clock_seconds(text)
        if seconds is not None:
            return seconds
    return None


def perspective(image, player):
    panel = image.crop((1698, 52, 1856, 90))
    name = image.crop((1705, 72, 1850, 89))
    expected = "".join((player.get("name") or "").upper().split())
    wide = image.crop((1707, 71, 1855, 93))
    samples = (name, wide, wide.split()[0], wide.convert("L").point(lambda x: 255 if x > 94 else 0))
    if not expected or not any(expected == "".join(ocr(sample).upper().split()) for sample in samples):
        return False
    return ("PLAYERPERSPECTIVE" in "".join(ocr(panel).upper().split())
            or "ГЛАЗАМИИГРОКА" in "".join(ocr(panel, "ru").upper().split()))


def replay_controls(image):
    panel = image.crop((1655, 210, 1910, 252))
    return ("NEXT" in ocr(panel).upper() or "МОМЕНТ" in ocr(panel, "ru").upper())


def transition(red, white, candidates=None):
    # HP text changes from light to red on death. Ignore isolated compression artifacts.
    if len(red) != len(white):
        raise RenderError("Неполная последовательность кадров.")
    starts = [i for i in range(12, len(red) - 12) if red[i] and not red[i - 1]
              and sum(red[i:i + 12]) >= 10 and sum(white[i - 12:i]) >= 8]
    if candidates is not None:
        starts = [i for i in starts if candidates(i)]
    if len(starts) != 1:
        raise RenderError("На шкале здоровья нет единственного подтверждённого перехода к смерти.")
    return starts[0] / FPS


def measure(job, path, duration, episode, player):
    from PIL import Image, ImageChops
    if episode["kind"] != "death" or episode["game_time_seconds"] is None:
        raise RenderError("Для этого типа события автоматическая калибровка ещё не проверена.")
    # Decode the entire track with error checking. fps normalizes presentation times to 1/60 s.
    width, height = 128, 24
    raw = run(job, ["-xerror", "-i", str(path), "-vf", "fps=60,crop=128:24:854:1018,format=rgb24",
                    "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"])
    stride = width * height * 3
    if len(raw) % stride or abs(len(raw) / stride / FPS - duration) > .12:
        raise RenderError("Неполная запись или длительность не совпадает с декодированными кадрами.")
    red, white = [], []
    for pos in range(0, len(raw), stride):
        if pos % (FPS * stride) == 0:
            job.check()
        patch = Image.frombytes("RGB", (width, height), raw[pos:pos + stride])
        r, g, b = patch.split()
        red.append(sum(ImageChops.subtract(r, ImageChops.lighter(g, b)).histogram()[70:]) > 25)
        white.append(sum(ImageChops.darker(r, ImageChops.darker(g, b)).histogram()[158:]) > 25)
    # A player may inspect another unit while dead. Only count a switch at the event clock.
    clocks = run(job, ["-xerror", "-i", str(path), "-vf", "fps=60,crop=60:16:930:22,format=gray",
                       "-f", "rawvideo", "pipe:1"])
    if len(clocks) != len(red) * 960:
        raise RenderError("Разная длина дорожек часов и здоровья.")
    times = [hud_clock(clocks[i:i+960]) for i in range(0, len(clocks), 960)]
    event = episode["game_time_seconds"]

    def matches(i):
        clock = times[i]
        if clock is None:
            clock = read_clock(read_frame(job, path=path, seconds=i/FPS))
        return clock is not None and abs(clock + .5 - event) <= .65

    anchor = transition(red, white, matches)
    drift = [abs((i/FPS - anchor) - (t - event)) for i, t in enumerate(times)
             if i and t is not None and times[i-1] == t-1 and -15 <= i/FPS - anchor <= 5]
    if drift and max(drift) > .15:
        raise RenderError("Скачок игровых часов или скорость записи отличается от 1×.")
    if len(drift) >= 15:
        job.data["clock_edges"] = len(drift)
        job.data["max_clock_error_ms"] = round(max(drift) * 1000, 2)
    job.data["checkpoint_frame"] = round(anchor * FPS)
    if anchor < 15 or anchor + 5 > duration:
        raise RenderError("Видео не охватывает всё окно −15/+5 секунд.")
    for offset in (-14.5, -8.5, -2.5, .5, 4.5):
        for delta in (0, .22, -.22):
            image = read_frame(job, path=path, seconds=anchor + offset + delta)
            actual = read_clock(image)
            if actual is not None:
                break
        verify_clock(actual, episode["game_time_seconds"] + offset + delta)
        if offset in (-14.5, .5) and not perspective(image, player):
            raise RenderError("Не подтверждена перспектива игрока на записи.")
        if offset == .5:
            # A second, independent visual check: the respawn timer over the portrait.
            portrait = image.crop((582, 965, 664, 1022))
            r, g, b = portrait.split()
            if sum(ImageChops.subtract(r, ImageChops.lighter(g, b)).histogram()[105:]) < 90:
                raise RenderError("Нет подтверждения таймера возрождения на портрете героя.")
    return anchor


def verify_clock(actual, expected):
    if actual is None or abs(actual + .5 - expected) > .9:
        raise RenderError("Игровые часы не совпадают с эпизодом. Проверьте скорость, паузы и интерфейс.")
