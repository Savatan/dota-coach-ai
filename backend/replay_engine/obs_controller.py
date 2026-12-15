"""OBS WebSocket 5, loopback only. No raw RPC data is sent to the browser."""
import base64
import hashlib
import json
import os
import time
from pathlib import Path
from uuid import uuid4

from .jobs import RenderError


def auth_response(password, auth):
    def digest(value):
        return base64.b64encode(hashlib.sha256(value.encode()).digest()).decode()
    return digest(digest(password + auth["salt"]) + auth["challenge"])


class OBS:
    def __init__(self, scene, connect=None):
        self.scene = scene
        self.open = connect
        self.ws = self.restore = None
        self.owned = False

    def _send(self, op, **data):
        self.ws.send(json.dumps({"op": op, "d": data}))

    def _recv(self, op):
        message = json.loads(self.ws.recv())
        if message["op"] != op:
            raise RenderError("Неожиданный ответ OBS WebSocket 5.")
        return message["d"]

    def rpc(self, command, **params):
        key = uuid4().hex
        self._send(6, requestType=command, requestId=key, requestData=params)
        response = self._recv(7)
        if response["requestId"] != key or not response["requestStatus"]["result"]:
            raise RenderError(f"OBS отклонил запрос {command}.")
        return response.get("responseData", {})

    def __enter__(self):
        try:
            if not self.open:
                from websocket import create_connection
                self.open = create_connection
            self.ws = self.open("ws://127.0.0.1:4455", timeout=4, http_no_proxy=["127.0.0.1"],
                                redirect_limit=0, suppress_origin=True)
            hello = self._recv(0)
            password = os.environ.get("OBS_WEBSOCKET_PASSWORD")
            if not password or "authentication" not in hello:
                raise RenderError("Включите авторизацию OBS и задайте OBS_WEBSOCKET_PASSWORD локально.")
            self._send(1, rpcVersion=1, eventSubscriptions=0,
                       authentication=auth_response(password, hello["authentication"]))
            self._recv(2)
            self.rpc("GetVersion")
            self.idle()
            scenes = self.rpc("GetSceneList")
            if self.scene not in [s["sceneName"] for s in scenes["scenes"]]:
                raise RenderError("Создайте сцену Dota 2 в OBS или укажите DOTACOACH_SCENE.")
            items = self.rpc("GetSceneItemList", sceneName=self.scene)["sceneItems"]
            enabled = [i for i in items if i["sceneItemEnabled"]]
            if len(enabled) != 1 or enabled[0].get("inputKind") not in {"game_capture", "window_capture"}:
                raise RenderError("В сцене нужен один видимый источник захвата игры или окна Dota 2.")
            settings = self.rpc("GetInputSettings", inputName=enabled[0]["sourceName"])["inputSettings"]
            if not settings.get("window", "").lower().endswith(":dota2.exe") or settings.get("capture_mode", "window") != "window":
                raise RenderError("Привяжите источник OBS к конкретному окну dota2.exe.")
            video = self.rpc("GetVideoSettings")
            if (video["outputWidth"], video["outputHeight"], video["fpsNumerator"] / video["fpsDenominator"]) != (1920, 1080, 60):
                raise RenderError("Выберите профиль OBS с выходом 1920×1080 и 60 кадрами/с.")
            if scenes["currentProgramSceneName"] != self.scene:
                self.restore = scenes["currentProgramSceneName"]
                self.rpc("SetCurrentProgramScene", sceneName=self.scene)
            return self
        except Exception as exc:
            self.close()
            if isinstance(exc, RenderError):
                raise
            raise RenderError("Проверьте OBS WebSocket 5 на 127.0.0.1:4455 и локальный пароль.") from exc

    def idle(self):
        if self.rpc("GetRecordStatus")["outputActive"] or self.rpc("GetStreamStatus")["outputActive"]:
            raise RenderError("В OBS идёт запись или трансляция. Задача не будет вмешиваться.")

    def start(self, job):
        self.idle()
        if self.rpc("GetCurrentProgramScene")["currentProgramSceneName"] != self.scene:
            raise RenderError("Сцена OBS изменилась.")
        self.rpc("StartRecord")
        self.owned = True
        until = time.monotonic() + 10
        while time.monotonic() < until:
            state = self.rpc("GetRecordStatus")
            if state["outputActive"] and not state["outputPaused"] and state["outputDuration"] >= 500:
                return
            job.wait(.15)
        raise RenderError("OBS не подтвердил начало записи.")

    def stop(self):
        if not self.owned:
            raise RenderError("Нет записи, запущенной этой задачей.")
        data = self.rpc("StopRecord")
        self.owned = False
        path = Path(data["outputPath"])
        if not path.is_absolute() or path.suffix.lower() not in {".mkv", ".mp4"} or not path.is_file():
            raise RenderError("OBS не вернул локальный MKV/MP4.")
        return path

    def close(self):
        if self.ws:
            try:
                if self.owned:
                    self.stop()
                if self.restore and not self.rpc("GetStreamStatus")["outputActive"] and self.rpc("GetCurrentProgramScene")["currentProgramSceneName"] == self.scene:
                    self.rpc("SetCurrentProgramScene", sceneName=self.restore)
            finally:
                self.ws.close()

    def __exit__(self, *_):
        self.close()
