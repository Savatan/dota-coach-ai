import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.dota_brain.context_builder import Timeline
from backend.dota_brain.dataset import partitions, rows
from backend.dota_brain.decision_evaluator import SIGNALS, analyze, evaluate
from backend.dota_brain.feature_extractor import features
from backend.dota_brain.models import Decision, Opportunity, Review
from backend.dota_brain.rules import ability, critical_cast, defense, numbers, reaction, repeated, retreat, wasted
from backend.main import create_app
from backend.replays import ReplayStore
from test_inspector import storage, DEATH, write_json, frame


def hero(hp):
    return dict(health=hp, max_health=100, life_state="alive")


def actor(pid):
    return dict(player_id=pid, unit="lion" if pid == 0 else "enemy", is_illusion=False)


@pytest.fixture
def review():
    others = [dict(player_id=i, relation="ally" if i < 5 else "enemy", distance=1200 if i in (5, 6) else 1201,
                   life_state="alive") for i in range(1, 10)]
    frames = [dict(tick=t, hero=hero(h), others=others) for t, h in [(100, 100), (130, 60), (200, 24), (230, 15)]]
    events = [dict(tick=120, kind="damage", damage_amount=40, target=actor(0)),
              dict(tick=210, kind="ability_cast", name="impale", source=actor(0), target=actor(5))]
    slots = [dict(kind=k, slot=0, entity_class="class", observed_tick=200, cooldown_seconds=0,
                  activated=True, frozen_cooldown=False, indefinite_cooldown=False, in_ability_phase=False, level=1)
             for k in ("item", "ability")]
    return Review(dict(kind="death", tick=240), Decision(210, "action", 7), frames, events, slots,
                  dict(player_id=0, team=2, hero="lion"), {i: 2 if i < 5 else 3 for i in range(10)}, 1 / 30)


@pytest.mark.parametrize("kind,rule", [("item", defense), ("ability", ability)])
def test_omission_needs_more_than_slot_and_cooldown(review, kind, rule):
    assert rule(review).status == "insufficient_evidence"
    p = Opportunity(210, "verified", kind, "save", 0, "class", usable=True, unused=True)
    review.opportunities = (p,)
    assert rule(review).status == "expert_hypothesis" and rule(review).alternatives
    for field in ("usable", "unused"):
        review.opportunities = (replace(p, **{field: False}),)
        assert rule(review).status == "not_detected"
        review.opportunities = (replace(p, **{field: None}),)
        assert rule(review).status == "insufficient_evidence"
    review.opportunities = (p,)
    slot = next(s for s in review.slots if s["kind"] == kind)
    for k, v in [("activated", False), ("cooldown_seconds", 1), ("in_ability_phase", True),
                 ("frozen_cooldown", True), ("indefinite_cooldown", None), ("observed_tick", 211)]:
        old, slot[k] = slot[k], v
        assert rule(review).status == "insufficient_evidence"
        slot[k] = old
    if kind == "ability":
        slot["level"] = 0
    else:
        slot["slot"] = 7
    assert rule(review).status == "insufficient_evidence"


def test_retreat_requires_verified_route(review):
    assert retreat(review).status == "insufficient_evidence"
    p = Opportunity(210, "verified", "retreat", "route A", route_safe=True, unused=True)
    review.opportunities = (p,)
    assert retreat(review).alternatives == ("route A",)
    review.opportunities = (replace(p, route_safe=False),)
    assert retreat(review).status == "not_detected"


def test_item_effect_requires_actual_use(review):
    p = Opportunity(210, "verified", "wasted_item", "item", effect_wasted=True)
    review.opportunities = (p,)
    assert wasted(review).status == "insufficient_evidence"
    review.events.append(dict(tick=210, source=actor(0), kind="item_use", name="item"))
    assert wasted(review).status == "observed"
    review.opportunities = (replace(p, effect_wasted=False),)
    assert wasted(review).status == "not_detected"


def test_numbers_include_self_exclude_dead_and_unknown(review):
    assert numbers(review).status == "observed"
    other = review.frames[-1]["others"][4]
    other["life_state"] = "dead"
    assert numbers(review).status == "not_detected"
    other.update(life_state="alive", distance=None)
    assert numbers(review).status == "insufficient_evidence"


def test_reaction_window_inclusive_and_missing_hits(review):
    assert reaction(review).status == "expert_hypothesis"
    review.events.append(dict(tick=190, kind="item_use", source=actor(0)))
    assert reaction(review).status == "not_detected"
    review.events.clear()
    assert reaction(review).status == "insufficient_evidence"


def test_cast_uses_pre_action_frame_only(review):
    assert critical_cast(review).status == "expert_hypothesis"
    review.frames[2]["hero"]["health"] = 26
    assert critical_cast(review).status == "not_detected"
    review.events[-1]["target"]["is_illusion"] = True
    assert critical_cast(review).status == "insufficient_evidence"


def test_recurrence_needs_earlier_same_category(review):
    findings = [numbers(review)]
    review.previous = (dict(tick=240, category="outnumbered"), dict(tick=100, category="rapid_loss"))
    assert repeated(review, findings).status == "not_detected"
    review.previous += (dict(tick=120, category="outnumbered", title="Перевес"),)
    assert repeated(review, findings).evidence[0].tick == 120


@pytest.mark.parametrize("kind,status", [("reincarnation", "excluded"),
                                        ("death_reincarnation_unknown", "insufficient_evidence")])
def test_special_events_excluded_even_with_positive_signals(review, kind, status):
    review.event["kind"] = kind
    assert [r.status for r in evaluate(review)] == [status] * 8


def test_analysis_api(storage):
    client = TestClient(create_app(storage, serve_frontend=False))
    url = DEATH + "/analysis"
    report = client.get(url + "?role=5").json()
    assert "context" not in report and report["role"] == 5 and report["model_prediction"] is None
    assert report["decision_tick"] is None and report["category"] == "reincarnation"
    assert client.get(url + "?role=6").status_code == 422
    assert client.get(url.replace("600-0", "999-0")).status_code == 404
    context = client.get(url + "?include_context=true").json()["context"]
    assert context["player_before_decision"] is None
    assert context["observer"]["visibility"] is None
    assert context["observer"]["before"]["windows"]["15"]["received"] == 0
    assert context["observer"]["before"]["windows"]["5"]["received"] is None


def test_no_leakage_and_window_boundaries(storage):
    path = storage / "inspector.json"
    d = json.loads(path.read_text())
    d["hero_deaths"][0].update(tick=1200, reincarnating=False)
    d.update(last_tick=1400, situations=[])
    d["hero_states"] = [frame(t, 50) for t in (299, 300, 749, 750, 1049, 1050, 1100, 1110, 1200, 1350, 1351)]
    d["combat_events"] = [dict(kind="ability_cast", tick=t, name="spell", source=dict(actor(0), unit="npc_dota_hero_lion"))
                          for t in (1100, 1110, 1200, 1350, 1351)]
    d["action_state_changes"].append(dict(tick=1110, player_id=0, kind="ability", slot=0, state={"entity_class": "future"}))
    write_json(path, d)
    replay = ReplayStore(storage).replay("42")
    tl = Timeline(replay, 0)
    report = analyze(replay, 0, "1200-0", include_context=True)
    assert report["decision_tick"] == 1110
    obs = report["context"]["observer"]
    assert [obs["before"]["windows"][key]["samples"] for key in ("30", "15", "5")] == [7, 5, 3]
    assert [e["tick"] for e in obs["event"]["events"]] == [1200]
    assert [e["tick"] for e in obs["after"]["events"]] == [1350]
    data = list(rows(tl, "test", True))
    assert len(data) == 6 and data[-1]["consequences"]["anchor"]["kind"] == "action"
    assert data[-1]["consequences"]["next_5s"]["reaches_end"] is False
    assert data[0]["expert_labels"] is None and data[0]["actions"][0]["tick"] == 1110
    x = data[0]["features_before"]
    assert x == data[2]["features_before"] == report["context"]["player_before_decision"]
    assert all(v["tick"] < 1110 for v in x["states"] + x["events"])
    assert "future" not in json.dumps(x) and "others" not in json.dumps(x)
    assert "steam_id64" not in json.dumps(data)
    snapshot = json.dumps(x, sort_keys=True)
    replay.frames[1110]["heroes"][0]["health"] = 0
    replay.events[0][1]["name"] = "changed"
    replay.action_changes[0][("ability", 0)][-1][1]["entity_class"] = "changed"
    replay.deaths.clear()
    assert snapshot == json.dumps(features(tl, 1110), sort_keys=True)
    tl.dt = None
    assert all(a.status == "insufficient_evidence" for a in evaluate(tl.review(dict(kind="death", tick=1200))))


def test_partition_guards():
    ids = {"1", "2"}
    assert partitions(ids, {"2"}) == {"1": "train", "2": "test"}
    with pytest.raises(ValueError):
        partitions(ids, {"2"}, {m: {"player_groups": ["p"]} for m in ids})
    with pytest.raises(ValueError):
        partitions(ids, {"2"}, {"1": {"unix_time": 50}, "2": {"unix_time": 10}})


def test_observer_only_damage_and_illusions_do_not_enter_features(storage):
    replay = ReplayStore(storage).replay("42")
    me = dict(actor(0), unit=replay.player(0)["hero"])
    replay.events[0] = [
        dict(tick=550, kind="damage", source=me, target=actor(1), damage_amount=10),
        dict(tick=551, kind="damage", source=actor(1), target=me, damage_amount=8),
        dict(tick=552, kind="ability_cast", source=dict(me, is_illusion=True), name="fake"),
    ]
    replay.event_ticks[0] = [550, 551, 552]
    tl = Timeline(replay, 0)
    row = features(tl, 600)
    assert [e["tick"] for e in row["events"]] == [551]
    assert row["windows"]["5"]["dealt"] is None and row["windows"]["5"]["received"] == 8
    assert tl.context(tl.review(replay.episodes(0)[0]))["observer"]["before"]["windows"]["5"]["dealt"] == 10


@pytest.mark.parametrize("match,pid,episode,decision,category", [
    ("9138984779", 0, "15658-4", 15552, None),
    ("9138984779", 9, "18288-7", 18140, None),
    ("9138984779", 9, "34298-26", 34238, "rapid_loss"),
    ("8883481260", 0, "17856-5", 17782, "critical_cast"),
    ("8957316516", 0, "13726-3", 13596, "outnumbered"),
    ("8957316516", 0, "23272-13", 23150, None),
])
def test_real_local_exports(match, pid, episode, decision, category):
    root = Path(__file__).resolve().parents[1] / "storage"
    if not (root / f"match-{match}-situations.json").exists():
        pytest.skip("local export unavailable")
    replay = ReplayStore(root).replay(match)
    report = analyze(replay, pid, episode, include_context=True)
    assert report["decision_tick"] == decision
    findings = {r["category"] for r in report["rules"] if r["status"] in SIGNALS}
    assert (category in findings if category else not findings)
    if episode == "23272-13":
        assert report["category"] == "reincarnation" and all(r["status"] == "excluded" for r in report["rules"])
    assert all(f["tick"] < decision for f in report["context"]["player_before_decision"]["states"])
