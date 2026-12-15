import json
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.import_replay import ReplayImporter, SOURCE2_HEADER
from backend.replay_engine.demo_controller import Demo, current_tick, playing_match
from backend.replay_engine.dota_launcher import Install, find_demo, stage_demo
from backend.replay_engine.jobs import FINAL, Jobs, RenderError, exclusive
from backend.replay_engine.obs_controller import OBS, auth_response
from backend.replay_engine.recorder import capture_source
from backend.replay_engine.synchronizer import clock_seconds, transition, verify_clock
from backend.replays import ReplayStore
from test_inspector import DEATH, storage

HEADERS = {"X-DotaCoach-Local": "1"}


def local(app):
    return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 55555), headers=HEADERS)


def finished(get):
    for _ in range(150):
        result = get()
        if result["status"] in FINAL:
            return result
        time.sleep(.02)
    pytest.fail("Job did not terminate")


def test_disabled_and_remote_renderer(storage):
    assert local(create_app(storage, serve_frontend=False)).post(DEATH + "/render").status_code == 404
    app = create_app(storage, render_runner=lambda _: pytest.fail("remote control"))
    assert TestClient(app, headers=HEADERS).post(DEATH + "/render").status_code == 403
    client = local(app)
    assert client.post(DEATH + "/render", headers={"Origin": "https://example.org"}).status_code == 403
    assert client.post(DEATH + "/render", headers={"Host": "attacker.example"}).status_code == 403
    assert client.post(DEATH + "/render", headers={"X-DotaCoach-Local": ""}).status_code == 403
    assert client.post(DEATH.replace("600-0", "999-0") + "/render").status_code == 404
    assert client.post(DEATH.replace("600-0", "demo_pause") + "/render").status_code == 422


def test_local_upload_preserves_original_even_when_an_export_exists(storage, monkeypatch):
    def parse(_, source, export):
        export.write_text('{"match_id":"42","players":[]}')

    monkeypatch.setattr(ReplayImporter, "parse", parse)
    with local(create_app(storage, render_runner=lambda _: None)) as client:
        for suffix in (b"original", b"second"):
            result = client.post("/api/import", content=SOURCE2_HEADER + suffix,
                                 headers={"Content-Type": "application/octet-stream"})
            assert result.json()["already_imported"]
        assert (storage / "demos/42.dem").read_bytes() == SOURCE2_HEADER + b"original"


def test_single_job_stop_retry_and_history(storage):
    entered = threading.Event()
    calls = []

    def runner(job):
        calls.append(job.data["episode_id"])
        job.update("loading")
        if len(calls) == 1:
            entered.set()
            job.wait(5)
        job.update("synchronizing")

    with local(create_app(storage, render_runner=runner)) as client:
        response = client.post(DEATH + "/render")
        assert response.status_code == 202 and entered.wait(1)
        path = "/api/render-jobs/" + response.json()["id"]
        assert client.get(path).json()["status"] == "loading"
        assert client.post(DEATH + "/render").status_code == 409
        assert client.post(path + "/retry").status_code == 409
        client.delete(path)
        result = finished(lambda: client.get(path).json())
        assert [x["status"] for x in result["history"]] == ["pending", "loading", "cancelled"]
        other = client.post(path + "/retry").json()
        assert other["id"] != result["id"]
        assert finished(lambda: client.get("/api/render-jobs/" + other["id"]).json())["status"] == "completed"
        assert client.get(path).json()["status"] == "cancelled"
        assert calls == ["600-0", "600-0"]


def test_timeout_and_no_secret_in_error(tmp_path):
    jobs = Jobs(tmp_path, lambda job: job.wait(.05), timeout=.01)
    job = jobs.start("42", 0, "600-0")
    result = finished(lambda: jobs.get(job["id"]))
    assert result["status"] == "failed" and "время" in result["message"]

    def fail(_):
        raise RuntimeError("sensitive-data")

    jobs = Jobs(tmp_path, fail)
    job = jobs.start("42", 0, "600-0")
    result = finished(lambda: jobs.get(job["id"]))
    assert result["status"] == "failed"
    assert "sensitive-data" not in json.dumps(result) and "sensitive-data" not in (tmp_path / (job["id"] + ".json")).read_text()


def test_exclusive_lock(tmp_path):
    with exclusive(tmp_path / "lock"), pytest.raises(RenderError):
        with exclusive(tmp_path / "lock"):
            pytest.fail("two workers acquired the client")


def test_safe_discovery_and_staging(tmp_path):
    install = Install(tmp_path / "steam.exe", tmp_path / "game/dota")
    install.game.mkdir(parents=True)
    storage = tmp_path / "storage"
    originals = storage / "demos"
    originals.mkdir(parents=True)
    path = originals / "42.dem"
    with pytest.raises(RenderError):
        find_demo(storage, install, "../42")
    path.write_bytes(b"PBDEMS2\0")
    with pytest.raises(RenderError):
        find_demo(storage, install, "42")
    path.write_bytes(b"PBDEMS2\0" + (16).to_bytes(4, "little") + b"abcdmore")
    assert find_demo(storage, install, "42") == path
    assert stage_demo(path, install) == "replays/42"
    assert stage_demo(path, install) == "replays/42"
    path.write_bytes(b"changed")
    with pytest.raises(RenderError):
        stage_demo(path, install)


def test_alignment_from_observations_only():
    assert clock_seconds("4 : 10") == 250
    assert clock_seconds("4:70") is None
    assert current_tick("Current tick: 15658\nServer tick: 21111") == 15658
    assert current_tick("Server tick: 15658") is None
    assert playing_match("replays/9138984779.dem", "9138984779")
    assert not playing_match("replays/19138984779.dem", "9138984779")
    assert transition([False] * 1200 + [True] * 120, [True] * 1200 + [False] * 120) == 20
    for red in ([False] * 60, [True] * 60, ([False] * 30 + [True] * 30) * 2):
        with pytest.raises(RenderError):
            transition(red, [not x for x in red])
    verify_clock(250, 250.13333)
    for wrong in (None, 522, 16):
        with pytest.raises(RenderError):
            verify_clock(wrong, 250.13333)
    with pytest.raises(RenderError):
        capture_source(0)
    assert "hwnd=123" in capture_source(123) and "monitor_idx" not in capture_source(123)


def test_command_guard_and_confirmed_seek(tmp_path, monkeypatch):
    from backend.replay_engine import demo_controller as controller
    demo = Demo(Install(tmp_path, tmp_path), 1, SimpleNamespace(wait=lambda _: None))
    with pytest.raises(RenderError):
        demo.command("demo_pause;quit")
    with pytest.raises(RenderError):
        demo.command("demo_resume")
    calls = []
    def answer(cmd):
        calls.append(cmd)
        return "Playback tick: 15058"
    demo.command = answer
    monkeypatch.setattr(controller, "read_frame", lambda *a, **k: object())
    clocks = iter([252, 230, 230])
    monkeypatch.setattr(controller, "read_clock", lambda _: next(clocks))
    monkeypatch.setattr(controller, "perspective", lambda *a: True)
    ep = {"tick": 15658, "game_time_seconds": 250.13333}
    assert demo.seek(ep, 1 / 30, {}) == (15058, 230)
    assert calls[0] == "demo_gototick 15058" and calls.count("demo_info") == 3


class Socket:
    def __init__(self, path, active=False):
        self.active, self.path = active, path
        self.sent, self.closed = [], False
        self.scene = "Original"

    def send(self, value):
        self.sent.append(json.loads(value))

    def recv(self):
        if not self.sent:
            return json.dumps({"op": 0, "d": {"authentication": {"salt": "a", "challenge": "b"}}})
        msg = self.sent[-1]
        if msg["op"] == 1:
            return '{"op":2,"d":{}}'
        data = msg["d"]
        kind = data["requestType"]
        if kind == "SetCurrentProgramScene":
            self.scene = data["requestData"]["sceneName"]
        if kind in {"StartRecord", "StopRecord"}:
            self.active = kind == "StartRecord"
        response = {
            "GetRecordStatus": dict(outputActive=self.active, outputPaused=False, outputDuration=700),
            "GetStreamStatus": dict(outputActive=False),
            "GetSceneList": dict(scenes=[dict(sceneName="Dota 2")], currentProgramSceneName=self.scene),
            "GetSceneItemList": dict(sceneItems=[dict(sceneItemEnabled=True, inputKind="game_capture", sourceName="game")]),
            "GetInputSettings": dict(inputSettings=dict(window="Dota 2:SDL_app:dota2.exe", capture_mode="window")),
            "GetVideoSettings": dict(outputWidth=1920, outputHeight=1080, fpsNumerator=60, fpsDenominator=1),
            "GetCurrentProgramScene": dict(currentProgramSceneName=self.scene),
            "StopRecord": dict(outputPath=str(self.path)),
        }.get(kind, {})
        return json.dumps({"op": 7, "d": dict(requestId=data["requestId"], requestStatus=dict(result=True), responseData=response)})

    def close(self):
        self.closed = True


@pytest.mark.parametrize("active", [True, False])
def test_obs_auth_scene_and_record_ownership(tmp_path, monkeypatch, active):
    monkeypatch.setenv("OBS_WEBSOCKET_PASSWORD", "private-password")
    path = tmp_path / "capture.mkv"
    path.touch()
    socket = Socket(path, active)
    def connect(url, **kwargs):
        assert url == "ws://127.0.0.1:4455"
        return socket
    if active:
        with pytest.raises(RenderError), OBS("Dota 2", connect):
            pytest.fail("must not stop another recording")
        assert socket.active
    else:
        with OBS("Dota 2", connect) as obs:
            obs.start(None)
            assert socket.active and socket.scene == "Dota 2"
            assert obs.stop() == path
        assert not socket.active
    assert socket.closed and socket.scene == "Original"
    assert socket.sent[0]["d"]["authentication"] == auth_response("private-password", {"salt": "a", "challenge": "b"})
    assert "private-password" not in json.dumps(socket.sent)


@pytest.mark.parametrize("measured", [False, True])
def test_worker_publishes_only_after_measured_checkpoint(storage, monkeypatch, measured):
    """Controller contract test in tmp_path. No real video capture or encoder is involved."""
    from backend.replay_engine import worker
    data = json.loads((storage / "inspector.json").read_text())
    data["hero_deaths"][0].update(time_seconds=250.13333, reincarnating=False)
    (storage / "inspector.json").write_text(json.dumps(data))
    calls = []

    class Recorder:
        def __init__(self, path, hwnd):
            self.path = path

        def __enter__(self):
            return self

        def start(self, job):
            calls.append("start")

        def stop(self):
            calls.append("stop")
            return self.path

        def __exit__(self, *_):
            calls.append("close")

    def calibrate(*_):
        if not measured:
            raise RenderError("Нет подтверждения на кадрах.")
        return 21.75

    fake = SimpleNamespace(loaded=lambda *_: None, select=lambda *_: None, seek=lambda *_: (None, 230),
                           command=lambda cmd, **kwargs: calls.append(cmd), focused=lambda: True)
    monkeypatch.setenv("DOTACOACH_CAPTURE", "window")
    monkeypatch.setattr(worker, "discover", lambda: None)
    monkeypatch.setattr(worker, "find_demo", lambda *_: None)
    monkeypatch.setattr(worker, "stage_demo", lambda *_: "replays/42")
    def open_replay(install, name, job):
        job.update("loading")
        return 1, True

    monkeypatch.setattr(worker, "open_replay", open_replay)
    monkeypatch.setattr(worker, "Demo", lambda *_: fake)
    monkeypatch.setattr(worker, "WindowRecording", Recorder)
    monkeypatch.setattr(worker, "time", SimpleNamespace(monotonic=iter([0, 36]).__next__))
    monkeypatch.setattr(worker, "process", lambda job, src, dest: dest.write_bytes(b"unit-test") and 36)
    monkeypatch.setattr(worker, "measure", calibrate)
    with local(create_app(storage, render_runner=worker.Worker(ReplayStore(storage)))) as client:
        job = client.post(DEATH + "/render").json()
        result = finished(lambda: client.get("/api/render-jobs/" + job["id"]).json())
        assert calls == ["start", "demo_resume", "demo_pause", "stop", "close"]
        assert [x["status"] for x in result["history"]][:-1] == [
            "pending", "opening_replay", "loading", "selecting_player", "seeking", "recording",
            "processing_video", "synchronizing"]
        clip = client.get(DEATH).json()["video"]
        if measured:
            assert result["status"] == "completed"
            assert clip["sync_points"][1] == {"tick": 600, "video_seconds": 21.75}
        else:
            assert result["status"] == "failed"
            assert clip is None and not list((storage / "videos").iterdir())


def test_replay_panel_requires_latest_client_state():
    from backend.replay_engine.panel import active_demo
    log = "12/14 20:13:42 [HostStateManager] Host activate: Playing Demo (replays/4242.dem)\r\n"
    assert active_demo(log, "4242")
    assert not active_demo(log, "42")
    for change in ("[HostStateManager] Host activate: Idle (levelload)",
                   "[HostStateManager] Host activate: Playing Demo (replays/22.dem)",
                   "[CommandLine] command line arguments:", "ShutdownSource2Logging"):
        assert not active_demo(log + change, "4242")


def test_reselected_unit_requires_unambiguous_death_clock():
    red = ([False] * 60 + [True] * 60) * 2
    white = [not x for x in red]
    assert transition(red, white, lambda i: i == 60) == 1
    assert transition(red, white, lambda i: i == 180) == 3
    with pytest.raises(RenderError):
        transition(red, white, lambda _: False)


def test_hud_digits_allow_unknown():
    from backend.replay_engine.synchronizer import DIGITS, hud_clock
    frame = bytearray(960)
    assert hud_clock(frame) is None
    for pos, digit in [(16, 5), (29, 3), (37, 7)]:
        for i, bit in enumerate(f"{DIGITS[digit]:063b}"):
            frame[(i // 7 + 3) * 60 + pos + i % 7] = 220 * int(bit)
    assert hud_clock(frame) == 337

@pytest.mark.parametrize("tick, duration, observed, game", [(15658, 110980, 15025, 250.13333),
                                                          (17856, 80509, 16905, 404.30002)])
def test_panel_uses_logged_demo_tick_and_independent_clock(monkeypatch, tick, duration, observed, game):
    from backend.replay_engine import panel
    waits = []
    controller = panel.Panel(SimpleNamespace(job=SimpleNamespace(wait=waits.append), focused=lambda: True))
    frame = SimpleNamespace(crop=lambda box: SimpleNamespace(convert=lambda mode: SimpleNamespace(getextrema=lambda: (0, 0))))
    monkeypatch.setattr(controller, "image", lambda: frame)
    monkeypatch.setattr(controller, "verify", lambda *args: None)
    monkeypatch.setattr(controller, "click", lambda *args, **kwargs: None)
    monkeypatch.setattr(controller, "jump", lambda x: observed)
    monkeypatch.setattr(panel, "read_clock", lambda image: int(game - 20))
    episode = dict(tick=tick, last_tick=duration, game_time_seconds=game)
    assert controller.seek(episode, 1/30, {}) == (observed, int(game - 20))
    assert waits[0] == pytest.approx((tick - 600 - observed)/30 - .37)
    monkeypatch.setattr(panel, "read_clock", lambda image: None)
    with pytest.raises(RenderError):
        controller.seek(episode, 1/30, {})
