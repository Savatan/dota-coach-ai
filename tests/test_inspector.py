import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.import_replay import ReplayImporter, SOURCE2_HEADER
from backend.main import create_app
from backend.sync_video import register


MATCH = "/api/matches/42"
PLAYER = f"{MATCH}/players/0"
DEATH = f"{PLAYER}/episodes/600-0"


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def frame(tick, health):
    return {
        "tick": tick, "replay_time_seconds": tick / 30,
        "heroes": [
            {"player_id": 0, "entity_index": 8, "health": health, "max_health": 100, "mana": 0,
             "level": 6, "position": {"x": 1, "y": 1}},
            {"player_id": 1, "entity_index": 9, "position": {"x": 4, "y": 5}},
        ],
    }


@pytest.fixture
def storage(tmp_path):
    (tmp_path / "videos").mkdir()
    old = {"match_id": "42", "schema_version": 1, "game_build": 2, "players": []}
    write_json(tmp_path / "earlier.json", old)
    export = {
        "match_id": "42", "schema_version": 2, "game_build": 7, "last_tick": 720,
        "players": [{"player_id": 0, "name": "Player", "hero": "npc_dota_hero_lion", "team": 2, "steam_id64": "76561198000000421"},
                    {"player_id": 1, "name": "Other", "hero": "npc_dota_hero_sniper", "team": 3},
                    {"name": "Unidentified", "hero": "npc_dota_hero_axe", "team": 3}],
        "target_player": {"player_id": 0}, "tick_interval_seconds": 1 / 30,
        "hero_deaths": [
            {"tick": 600, "time_seconds": -1.5, "victim_hero": "npc_dota_hero_lion", "victim_team": 2, "reincarnating": True},
            {"tick": 700, "time_seconds": 1.8, "victim_hero": "npc_dota_hero_sniper", "victim_team": 3, "reincarnating": False},
        ],
        "hero_states": [frame(149, 100), frame(150, 100), frame(570, 25), frame(630, 80), frame(720, 80)],
        "combat_events": [
            {"kind": "damage", "tick": 149, "source": {"player_id": 1}, "target": {"player_id": 0}, "damage_amount": 10},
            {"kind": "damage", "tick": 150, "source": {"player_id": 1}, "target": {"player_id": 0}, "damage_amount": 0},
            {"kind": "ability_cast", "tick": 590, "source": {"player_id": 0}, "name": "lion_impale"},
            {"kind": "damage", "tick": 600, "source": {"player_id": 1}, "target": {"player_id": 0}, "damage_amount": 25},
            {"kind": "buyback", "tick": 720, "source": {"player_id": 0}},
            {"kind": "damage", "tick": 721, "source": {"player_id": 0}, "target": {"player_id": 1}, "damage_amount": 50},
        ],
        "action_state_changes": [
            {"this_array": "must not reach the browser"},
            {"tick": 630, "player_id": 0, "kind": "ability", "slot": 0, "state": None},
            {"tick": 570, "player_id": 0, "kind": "ability", "slot": 0, "state": {"entity_class": "lion_impale", "cooldown_seconds": 4.5}},
            {"tick": 600, "player_id": 0, "kind": "item", "slot": 0, "state": {"entity_class": "item_blink", "cooldown_seconds": 0, "charges": 0}},
            {"tick": 600, "player_id": 1, "kind": "item", "slot": 2, "state": {"entity_class": "item_tango"}},
        ],
        "situations": [{"at": {"frames": [{"tick": 600, "replay_time_seconds": 20, "target": frame(600, 0)["heroes"][0],
                                           "others": [{"state": frame(600, 0)["heroes"][1]}]}]}}],
    }
    write_json(tmp_path / "inspector.json", export)
    write_json(tmp_path / "unrelated.json", {"other": []})
    return tmp_path


@pytest.fixture
def client(storage):
    return TestClient(create_app(storage, serve_frontend=False))


def test_catalog_players_and_compact_ep_window(client):
    assert client.get("/api/matches").json() == [{"match_id": "42", "schema_version": 2, "game_build": 7, "last_tick": 720}]
    assert client.get(MATCH).json()["preferred_player_id"] == 0
    roster = client.get(f"{MATCH}/players").json()
    assert [row["player_id"] for row in roster] == [0, 1, None]
    assert "steam_id64" not in roster[0]
    selected = client.get(f"{PLAYER}/episodes").json()
    assert [(episode["tick"], episode["kind"]) for episode in selected] == [(600, "reincarnation")]
    assert client.get(f"{MATCH}/players/1/episodes").json()[0]["kind"] == "death"
    episode = client.get(DEATH).json()
    assert (episode["start_tick"], episode["end_tick"], episode["game_time_seconds"], episode["replay_time_seconds"]) == (150, 720, -1.5, 20)
    assert [event["tick"] for event in episode["events"]] == [150, 590, 600, 720]
    assert episode["events"][0]["damage_amount"] == 0
    assert [frame["tick"] for frame in episode["frames"]] == [150, 570, 600, 630, 720]
    assert episode["frames"][2]["hero"]["health"] == 0 and episode["frames"][2]["others"][0]["distance"] == 5
    assert episode["frames"][2]["others"][0]["relation"] == "enemy"
    assert not {"combat_events", "hero_states", "action_state_changes"} & episode.keys()
    assert episode["video"] is None


def test_state_uses_previous_tick_and_declines_stale_values(client):
    assert client.get(f"{PLAYER}/state", params={"tick": 599}).json()["frame"]["tick"] == 570
    data = client.get(f"{PLAYER}/state", params={"tick": 600}).json()
    assert data["requested_tick"] == 600
    assert data["frame"]["hero"]["mana"] == 0
    assert client.get(f"{PLAYER}/state?tick=300").json()["frame"] is None
    assert client.get(f"{PLAYER}/state?tick=50").json()["frame"] is None
    assert client.get(f"{PLAYER}/state?tick=-1").status_code == 422


def test_unknown_entities_return_404(client):
    for path in ("/api/matches/999", f"{MATCH}/players/8/episodes", f"{PLAYER}/episodes/missing", "/api/videos/missing"):
        assert client.get(path).status_code == 404


def test_frontend_routes_caching_and_explicit_cors(storage, monkeypatch):
    dist = storage / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    for filename in ("index", "inspector", "upload"):
        (dist / f"{filename}.html").write_text(f"<h1>{filename}</h1>", encoding="utf-8")
    (dist / "assets" / "page-DMt0VVfq.css").write_text("body{}" * 500, encoding="utf-8")
    (dist / "logo.svg").write_text("<svg/>", encoding="utf-8")
    monkeypatch.setattr("backend.main.ROOT", storage)
    monkeypatch.setenv("DOTA_COACH_CORS_ORIGINS", "https://coach.example")
    with TestClient(create_app(storage)) as browser:
        for path, label in (("/", "index"), ("/inspector?match=42", "inspector"), ("/upload", "upload")):
            page = browser.get(path)
            assert page.status_code == 200 and page.text == f"<h1>{label}</h1>"
            assert page.headers["cache-control"] == "no-cache"
            assert browser.head(path).status_code == 200
        static = browser.get("/assets/page-DMt0VVfq.css")
        assert static.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert static.headers["content-encoding"] == "gzip"
        part = browser.get("/assets/page-DMt0VVfq.css", headers={"Range": "bytes=0-5"})
        assert part.status_code == 206 and part.text == "body{}" and "content-encoding" not in part.headers
        assert "cache-control" not in browser.get("/logo.svg").headers
        allowed = {"Origin": "https://coach.example", "Access-Control-Request-Method": "POST"}
        headers = browser.options("/api/import", headers=allowed).headers
        assert headers["access-control-allow-origin"] == allowed["Origin"]
        assert "access-control-allow-origin" not in browser.get("/api/matches", headers={"Origin": "https://other.example"}).headers


def test_actions_use_only_observed_slots_and_apply_removals(client):
    def actions(tick, player=0):
        response = client.get(f"{MATCH}/players/{player}/actions", params={"tick": tick})
        assert response.status_code == 200 and response.json()["requested_tick"] == tick
        return response.json()["actions"]

    assert actions(569) == []
    ability, = actions(599)
    assert (ability["entity_class"], ability["observed_tick"], ability["cooldown_seconds"], ability["charges"]) == ("lion_impale", 570, 4.5, None)
    item, = actions(630)
    assert (item["entity_class"], item["cooldown_seconds"], item["charges"]) == ("item_blink", 0, 0)
    assert actions(630, 1)[0]["cooldown_seconds"] is None
    assert client.get(f"{MATCH}/players/8/actions?tick=600").status_code == 404


def manifest(file="clip.mp4", points=None, player=0):
    return {"match_id": "42", "player_id": player, "file": file, "start_tick": 300, "end_tick": 690,
            "start_game_time_seconds": -11.5, "duration_seconds": 22,
            "sync_points": points if points is not None else [{"tick": 300, "video_seconds": 2}, {"tick": 600, "video_seconds": 16}, {"tick": 690, "video_seconds": 21}]}


def test_video_metadata_and_http_range(client, storage):
    videos = storage / "videos"
    (videos / "clip.mp4").write_bytes(b"0123456789")
    write_json(videos / "clip.json", manifest())
    metadata = client.get(DEATH).json()["video"]
    assert metadata["sync_points"][1] == {"tick": 600, "video_seconds": 16.0}
    assert metadata["start_game_time_seconds"] == -11.5 and metadata["match_id"] == "42"
    response = client.get(metadata["url"], headers={"Range": "bytes=2-5"})
    assert response.status_code == 206 and response.content == b"2345"
    assert response.headers["content-range"] == "bytes 2-5/10"
    assert client.head(metadata["url"]).headers["accept-ranges"] == "bytes"
    assert client.get(metadata["url"], headers={"Range": "bytes=30-40"}).status_code == 416
    assert client.get(f"{MATCH}/players/1/episodes/700-1").json()["video"] is None


def test_bad_calibration_and_path_are_never_served(client, storage):
    videos = storage / "videos"
    (storage / "outside.mp4").write_bytes(b"outside")
    (videos / "clip.mp4").write_bytes(b"inside")
    write_json(videos / "escape.json", manifest(file="../outside.mp4"))
    write_json(videos / "bad.json", manifest(points=[{"tick": 300, "video_seconds": 9}, {"tick": 690, "video_seconds": 2}]))
    assert client.get(DEATH).json()["video"] is None
    assert client.get("/api/videos/escape").status_code == 404
    assert client.get("/api/videos/bad").status_code == 404


def test_observations_end_at_checkpoint_and_keep_reincarnation_distinct(client, storage):
    path = storage / "inspector.json"
    data = json.loads(path.read_text())
    data["combat_events"].extend([
        {"kind": "damage", "tick": 601, "target": {"player_id": 0}, "damage_amount": 999},
        {"kind": "damage", "tick": 599, "target": {"player_id": 0}, "damage_amount": None},
    ])
    data["hero_states"].remove(frame(150, 100))
    write_json(path, data)
    episode = client.get(DEATH).json()
    assert episode["initial_frame"]["tick"] == 149
    assert episode["kind"] == "reincarnation"
    notes = episode["observations"]
    assert all(150 <= t <= 600 for note in notes for t in note["evidence_ticks"])
    text = " ".join(n["text"] for n in notes)
    assert "25 → 0" in text and "Получено 25" in text and "отсутствует" in text
    assert "Нанесено" not in text and "999" not in text
    assert "ошиб" not in text.lower() and "видим" not in text.lower()


def test_register_uses_replay_interval_and_prefers_full_window_to_shorter_clip(client, storage):
    videos = storage / "videos"
    (videos / "clip.mp4").write_bytes(b"012345")
    write_json(videos / "clip.json", manifest())
    (videos / "full.webm").write_bytes(b"range")
    path = register(storage, "42", 0, "600-0", "full.webm", 25, 16.25, normal_speed=True)
    assert path == videos / "full.json"
    clip = client.get(DEATH).json()["video"]
    assert clip["id"] == "full" and clip["start_game_time_seconds"] is None
    assert clip["sync_points"] == [{"tick": 150, "video_seconds": 1.25}, {"tick": 600, "video_seconds": 16.25},
                                   {"tick": 720, "video_seconds": 20.25}]
    response = client.get(clip["url"], headers={"Range": "bytes=1-3"})
    assert response.status_code == 206 and response.headers["content-type"] == "video/webm"
    with pytest.raises(FileExistsError):
        register(storage, "42", 0, "600-0", "full.webm", 25, 16.25, normal_speed=True)


def test_register_requires_measured_bounds_or_explicit_normal_speed(storage):
    (storage / "videos" / "obs.mp4").write_bytes(b"range")
    args = (storage, "42", 0, "600-0", "obs.mp4", 20, 12)
    for options in ({}, {"normal_speed": True}, {"start": 10, "end": 21}, {"start": 12, "end": 18}):
        with pytest.raises(ValueError):
            register(*args, **options)
    path = register(*args, start=1.5, end=18.2)
    assert [p["video_seconds"] for p in json.loads(path.read_text())["sync_points"]] == [1.5, 12, 18.2]


def test_local_storm_checkpoint_when_export_is_available():
    storage = Path(__file__).resolve().parents[1] / "storage"
    if not (storage / "match-9138984779-situations.json").is_file():
        pytest.skip("Optional local replay export is absent")
    with TestClient(create_app(storage, serve_frontend=False)) as local:
        item = local.get("/api/matches/9138984779/players/0/episodes/15658-4").json()
    assert (item["start_tick"], item["tick"], item["end_tick"]) == (15208, 15658, 15808)
    assert item["game_time_seconds"] == pytest.approx(250.13333)
    assert item["replay_time_seconds"] == pytest.approx(521.933)
    assert item["attacker_unit"] == "npc_dota_hero_nevermore"
    hero = next(f["hero"] for f in item["frames"] if f["tick"] == item["tick"])
    assert (hero["health"], round(hero["mana"]), hero["level"]) == (0, 373, 4)
    assert item["initial_frame"]["tick"] == 15182
    text = " ".join(n["text"] for n in item["observations"])
    assert "33 → 0" in text and "Получено 602" in text and "Нанесено 821" in text


def test_import_publishes_only_a_completed_new_match(client, storage, monkeypatch):
    def parse(_importer, replay, export):
        assert replay.read_bytes() == SOURCE2_HEADER + b"test replay"
        write_json(export, {"match_id": "43", "schema_version": 2, "players": []})

    monkeypatch.setattr(ReplayImporter, "parse", parse)
    data = SOURCE2_HEADER + b"test replay"
    headers = {"Content-Type": "application/octet-stream"}
    response = client.post("/api/import", content=data, headers=headers)
    assert response.status_code == 200 and response.json() == {"match_id": "43", "already_imported": False}
    assert client.get("/api/matches").json()[0]["match_id"] == "43"
    response = client.post("/api/import", content=data, headers=headers)
    assert response.json() == {"match_id": "43", "already_imported": True}
    assert not list(storage.glob(".import-*"))


def test_import_rejects_non_replays_and_oversized_bodies(client, storage, monkeypatch):
    monkeypatch.setattr("backend.import_replay.MAX_REPLAY_BYTES", 16)
    headers = {"Content-Type": "application/octet-stream"}
    assert client.post("/api/import", content=b"not a demo", headers=headers).status_code == 422
    assert client.post("/api/import", content=SOURCE2_HEADER + b"x" * 10, headers=headers).status_code == 413
    assert client.post("/api/import", json={"file": "replay.dem"}).status_code == 415
    assert len(client.get("/api/matches").json()) == 1
    assert not list(storage.glob(".import-*"))
