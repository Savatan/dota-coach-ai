import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.dota_brain.conditions import action_context, check_slot, control_at, decode, effects
from backend.dota_brain.context_builder import Timeline
from backend.dota_brain.decision_evaluator import analyze
from backend.dota_brain.feature_extractor import features
from backend.dota_brain.models import Opportunity
from backend.dota_brain.rules import ability, defense, reaction
from backend.import_replay import ReplayImporter, SOURCE2_HEADER
from backend.main import create_app
from backend.replays import ReplayStore
from test_dota_brain import review
from test_inspector import storage, PLAYER, write_json


@pytest.fixture
def extended(storage):
    path = storage / "inspector.json"
    d = json.loads(path.read_text())
    d.update(context_version=2, game_build=7029,
             control_changes=[dict(player_id=0, tick=t, mask=mask)
                              for t, mask in [(500, 0), (580, 8), (590, 40), (600, None), (610, 0)]],
             modifier_intervals=[dict(player_id=0, start_tick=570, end_tick=600,
                                      name="modifier_stunned", serial=4),
                                 dict(player_id=0, start_tick=590, end_tick=None,
                                      name="modifier_rune_haste", serial=5)])
    d["hero_states"][2]["heroes"][0]["max_mana"] = 200
    d["action_state_changes"][2]["state"]["mana_cost"] = 100
    d["combat_events"][2]["source"].update(unit=d["players"][0]["hero"], is_illusion=False)
    d["combat_events"][2]["visible_radiant"] = True
    write_json(path, d)
    return Timeline(ReplayStore(storage).replay("42"), 0)


def test_control_edges_and_end_censoring(extended):
    t = extended
    assert control_at(t, 499) is None
    assert not any(control_at(t, 579)["flags"].values())
    assert control_at(t, 580)["flags"]["silenced"]
    assert not control_at(t, 589)["flags"]["stunned"]
    assert control_at(t, 590)["flags"]["stunned"]
    assert control_at(t, 600) is None and not any(control_at(t, 610)["flags"].values())
    assert control_at(t, 721) is None
    assert decode(99999, 32) is None and decode(7029, -1) is None
    assert effects(t, 0, 590) == [dict(name="modifier_stunned", category="debuff",
                                     start_tick=570, end_tick=None, serial=4)]
    assert effects(t, 590, 600)[0]["end_tick"] is None
    first, second = effects(t, 590, 601)
    assert first["end_tick"] == 600 and second["category"] == "buff" and second["end_tick"] is None
    extended.replay.info["game_build"] = 99999
    assert control_at(t, 590) is None
    assert all(m["category"] is None for m in effects(t, 0, 601))


@pytest.mark.parametrize("mask,spell,item", [(0, False, False), (1, False, False), (2, False, False),
                                             (8, True, False), (16, False, True), (24, True, True),
                                             (32, True, True), (64, True, True)])
def test_standard_restrictions_and_conflicting_evidence(review, mask, spell, item):
    review.before_action = dict(control=dict(flags=decode(7029, mask)), mana=10)
    for k, rule, blocked in [("ability", ability, spell), ("item", defense, item)]:
        slot = next(s for s in review.slots if s["kind"] == k)
        slot["mana_cost"] = 10
        result = check_slot(slot, {"mana": 10}, review.before_action["control"])
        assert result["ordinary_cast_blocked"] is blocked and result["usable"] is None
        review.opportunities = (Opportunity(210, "verified", k, "defence", 0, "class", usable=True, unused=True),)
        assert rule(review).status == ("insufficient_evidence" if blocked else "expert_hypothesis")
        slot["mana_cost"] = 11
        assert rule(review).status == "insufficient_evidence"


def test_reaction_checks_window_instead_of_final_tick(review):
    review.controls = (dict(tick=120, flags=decode(7029, 0)), dict(tick=191, flags=decode(7029, 32)))
    assert reaction(review).status == "expert_hypothesis"
    review.controls[1]["tick"] = 190
    assert reaction(review).status == "observed" and reaction(review).possible_mistake is None
    review.controls[1]["flags"] = None
    assert reaction(review).status == "insufficient_evidence"


def test_no_hidden_or_future_context_in_features(extended):
    x = features(extended, 590)
    assert x["control"]["flags"]["silenced"] and not x["control"]["flags"]["stunned"]
    assert x["states"][-1]["hero"]["max_mana"] == 200
    assert x["slots"][0]["mana_cost"] == 100
    assert x["action_constraints"][0]["snapshot_limits"] == ["cooldown", "below_listed_mana"]
    before = json.dumps(x)
    assert all(key not in before for key in ("visible_radiant", "modifier_stunned", "end_tick", "observed_uses"))
    extended.replay.modifiers[0][0]["end_tick"] = 700
    extended.replay.controls[0][2] = (590, 16)
    extended.replay.events[0][2]["visible_radiant"] = False
    assert before == json.dumps(features(extended, 590))


def test_legacy_replay_has_unknown_fields(storage):
    t = Timeline(ReplayStore(storage).replay("42"), 0)
    ctx = action_context(t, 570)
    assert ctx["max_mana"] is None and ctx["control"] is None
    assert ctx["actions"][0]["mana_cost"] is None
    assert ctx["actions"][0]["ordinary_cast_blocked"] is None
    assert ctx["verified_options"] is None


def test_context_endpoint_and_observed_action(extended, storage):
    client = TestClient(create_app(storage, serve_frontend=False))
    response = client.get(PLAYER + "/context?tick=590").json()
    assert response["control"]["flags"]["stunned"] and response["visibility"] is None
    assert response["modifiers"][0]["end_tick"] is None
    assert response["observed_uses"] == [{"tick": 590, "kind": "ability_cast", "name": "lion_impale"}]
    assert response["verified_options"] is None
    assert client.get(PLAYER + "/context?tick=-1").status_code == 422


def test_reimport_upgrades_without_overwriting(storage, monkeypatch):
    old = storage / "inspector.json"
    original = old.read_bytes()

    def parse(self, replay, export):
        write_json(export, dict(match_id="42", schema_version=2, context_version=2, players=[]))

    monkeypatch.setattr(ReplayImporter, "parse", parse)
    client = TestClient(create_app(storage, serve_frontend=False))
    for already in (False, True):
        result = client.post("/api/import", content=SOURCE2_HEADER + b"test",
                             headers={"content-type": "application/octet-stream"})
        assert result.json()["already_imported"] is already
    assert ReplayStore(storage).replay("42").info["context_version"] == 2
    assert old.read_bytes() == original


@pytest.mark.parametrize("match,pid,episode,flag", [
    ("9138984779", 9, "18288-7", "silenced"),
    ("8957316516", 0, "62700-72", "stunned"),
    ("8883481260", 0, "62314-67", "stunned"),
])
def test_control_on_real_heroes(match, pid, episode, flag):
    root = Path(__file__).resolve().parents[1] / "storage"
    if not (root / f"match-{match}-context2.json").exists():
        pytest.skip("local DotaBrain 2 export unavailable")
    r = ReplayStore(root).replay(match)
    report = analyze(r, pid, episode, include_context=True)
    ctx = report["context"]
    assert ctx["observer"]["visibility"] is None
    assert any((e["flags"] or {}).get(flag) for e in ctx["observer"]["before"]["controls"])
    assert ctx["observer"]["decision"]["before_action"]["max_mana"] > 0
    if pid == 9:
        assert report["control_before"]["flags"]["silenced"]
        assert not report["control_before"]["flags"]["muted"]
        assert any(m["start_tick"] == 18082 and m["end_tick"] == 18232 for m in report["modifiers"])
        assert report["context"]["player_before_decision"]["action_constraints"][0]["mana_cost"] == 85
    if match == "8957316516":
        assert next(a for a in report["rules"] if a["category"] == "rapid_loss")["status"] == "observed"
