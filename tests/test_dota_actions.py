import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.dota_brain.actions import Target, evaluate
from backend.dota_brain.conditions import decode
from backend.dota_brain.context_builder import Timeline
from backend.dota_brain.decision_evaluator import analyze
from backend.dota_brain.decisions import opportunities, recent_hit, unit_target
from backend.dota_brain.feature_extractor import features
from backend.dota_brain.knowledge import RULES, lookup, patch_for
from backend.main import create_app
from backend.replays import ReplayStore
from test_inspector import PLAYER, storage, write_json

PATCH = dict(game_build=7029, end_time_unix=1797113935, game_mode=22)
BKB = dict(kind="item", entity_class="CDOTA_Item_Black_King_Bar", slot=0,
           activated=True, frozen_cooldown=False, hidden=False, cooldown_seconds=0,
           indefinite_cooldown=False, in_ability_phase=False, mana_cost=50, charges=0)


def check(key="item_black_king_bar", *, mask=0, mana=50, target=None, hit=None,
          patch="7.42a", custom=None, **changes):
    rule = custom or next(r for r in RULES if r.key == key)
    slot = dict(BKB, entity_class=rule.entity, kind=rule.kind, level=1,
                mana_cost=rule.mana[0] if rule.mana else None)
    slot.update(changes)
    return evaluate(rule, tick=570, patch=patch, slot=slot, hero=dict(mana=mana, life_state="alive"),
                    control=dict(observed_tick=560, flags=decode(7029, mask)),
                    target=target, damage_tick=hit)


@pytest.mark.parametrize("changes,status", [
    ({}, "available"), ({"cooldown_seconds": 1}, "unavailable"), ({"mana": 49}, "unavailable"),
    ({"slot": 6}, "unavailable"), ({"slot": 9}, "unavailable"), ({"activated": False}, "unavailable"),
    ({"mask": 32}, "unavailable"), ({"mask": 16}, "unavailable"), ({"mask": 8}, "available"),
    ({"mask": 1}, "available"), ({"mask": None}, "unknown"), ({"mana_cost": None}, "unknown"),
    ({"patch": "7.41c"}, "unknown"), ({"frozen_cooldown": None}, "unknown"),
    ({"hidden": None}, "unknown"), ({"in_ability_phase": True}, "unavailable"),
])
def test_defense_requires_evidence(changes, status):
    action = check(**changes)
    assert action["status"] == status
    assert action["evidence"]["action_state_changes"]["entity_class"] == BKB["entity_class"]
    if status != "available":
        assert action["missing"] or action["blocked"]


def test_charges_ability_level_and_specific_restrictions():
    charged = replace(lookup(BKB, "7.42a"), needs_charge=True)
    assert check(custom=charged)["status"] == "unavailable"
    assert check(custom=charged, charges=None)["status"] == "unknown"
    assert check(custom=charged, charges=1)["status"] == "available"
    assert check("axe_berserkers_call", mana=100, level=0)["status"] == "unavailable"
    assert check("axe_berserkers_call", mana=100, mask=8)["status"] == "unavailable"
    assert check("axe_berserkers_call", mana=100, mask=16)["status"] == "available"
    assert check("item_blink", mask=1)["status"] == "unavailable"
    assert check("item_force_staff", mask=1, mana=150)["status"] == "available"
    assert check("skeleton_king_reincarnation", mana=300)["status"] == "unknown"


@pytest.mark.parametrize("rule", [r for r in RULES if r.kind == "item"], ids=lambda r: r.key)
def test_item_registry(rule):
    point = Target("point", True, distance=500, source="verified") if rule.key == "item_blink" else None
    ready = check(rule.key, target=point, mana=rule.mana[0])
    assert ready["status"] == "available"
    assert check(rule.key, target=point, mana=200, mask=16)["status"] == "unavailable"
    assert check(rule.key, target=point, mana=200, activated=None)["status"] == "unknown"


def test_unit_targets():
    enemy = Target("enemy", True, True, 400, 425, "verified")
    assert check("item_glimmer_cape", mana=150, target=enemy)["status"] == "unavailable"
    assert check("item_cyclone", mana=175, target=replace(enemy, kind="ally"))["status"] == "unavailable"
    def pike(**kwargs):
        return check("item_hurricane_pike", mana=150, target=replace(enemy, **kwargs))["status"]
    assert pike() == "available"
    assert pike(valid=False) == pike(distance=426) == pike(visible=False) == "unavailable"
    assert pike(visible=None) == pike(distance=None) == pike(effective_range=None) == "unknown"


def test_patch_gate_and_tree_dance():
    assert patch_for(PATCH) == "7.42a"
    for mismatch in (dict(game_build=6850), dict(game_mode=1), dict(gameplay_patch="7.42"), dict(end_time_unix=None)):
        assert patch_for(PATCH | mismatch) is None
    spell = dict(kind="ability", entity_class="CDOTA_Ability_MonkeyKing_TreeDance")
    assert lookup(spell, "7.41d").cast_range == 900
    assert lookup(spell, "7.42a").cast_range == 1000
    assert lookup(dict(kind="item", entity_class="CDOTA_Item_Recipe_MantaStyle"), "7.42a") is None


@pytest.fixture
def sample(storage):
    path = storage / "inspector.json"
    d = json.loads(path.read_text())
    d.update(PATCH, context_version=3, control_changes=[dict(tick=520, player_id=0, mask=0)],
             player_orders=[dict(tick=t, player_id=0, order="ATTACK_TARGET", target_index=98) for t in (569, 570, 600)])
    d["hero_states"][2]["heroes"][0].update(life_state="alive", mana=50)
    d["action_state_changes"] = [dict(tick=570, player_id=0, kind="item", slot=0, state=BKB)]
    write_json(path, d)
    return Timeline(ReplayStore(storage).replay("42"), 0)


def test_damage_lock_requires_matching_actor_and_observed_cooldown(sample):
    src = dict(unit=sample.replay.player(1)["hero"], player_id=1, is_illusion=False)
    dst = dict(unit=sample.player["hero"], player_id=0, is_illusion=False)
    sample.events = [dict(tick=481, source=src, target=dst, kind="damage", damage_amount=30)]
    sample.index = [481]
    assert recent_hit(sample, 570, 3) == 481
    assert recent_hit(sample, 571, 3) is None
    assert recent_hit(sample, 480, 3) is None
    src["is_illusion"] = True
    assert recent_hit(sample, 570, 3) is None
    point = Target("point", True, distance=500, source="verified")
    blocked = check("item_blink", cooldown_seconds=.1, target=point, hit=481)
    assert blocked["status"] == "unavailable" and any("Blink" in s for s in blocked["blocked"])
    assert check("item_blink", target=point, hit=481)["status"] == "unknown"
    assert check("item_blink", target=point)["status"] == "available"


def test_window_boundaries_and_no_future_orders(sample):
    assert opportunities(sample, 150, 570) == []
    w, = opportunities(sample, 570, 571)
    assert w["first_tick"] == w["last_tick"] == 570 and w["status"] == "available"
    x = features(sample, 600)
    assert [o["tick"] for o in x["orders"]] == [569, 570]
    assert "target_index" not in str(x) and "hypothesis" not in str(x)
    sample.replay.orders[0][-1]["order"] = "STOP"
    sample.replay.controls[0].append((600, 32))
    sample.replay.action_changes[0]["item", 0].append((600, None))
    sample.replay.regular_frames[630]["heroes"][0]["mana"] = 0
    assert features(sample, 600) == x


def test_windows_split_on_intermediate_control_and_missing_snapshots(sample):
    replay = sample.replay
    for tick in (600, 660):
        replay.frames[tick] = replay.regular_frames[tick] = dict(replay.regular_frames[570], tick=tick)
    replay.frame_ticks = sorted(replay.frames)
    replay.controls[0].extend([(580, 32), (590, 0)])
    windows = opportunities(sample, 570, 661)
    assert [w["first_tick"] for w in windows if w["status"] == "available"] == [570, 600, 660]


def test_context_endpoint_and_unsampled_tick(storage, sample):
    target = unit_target(sample, 570, 1)
    assert target.kind == "enemy" and target.distance == 5 and target.visible is None
    assert unit_target(sample, 571, 1) is None
    client = TestClient(create_app(storage))
    def context(t):
        return client.get(f"{PLAYER}/context?tick={t}").json()
    assert context(570)["action_options"][0]["status"] == "available"
    assert context(570)["orders"][0]["target_index"] == 98
    assert context(571)["action_options"][0]["status"] == "unknown"


@pytest.mark.parametrize("match,pid,episode,key,tick,status,use", [
    ("9138984779", 0, "15658-4", "storm_spirit_ball_lightning", 15542, "unavailable", None),
    ("9138984779", 9, "18288-7", "monkey_king_mischief", 18002, "available", []),
    ("8883481260", 0, "17856-5", "axe_berserkers_call", 17646, "available", [17656]),
    ("8957316516", 0, "13726-3", "skeleton_king_hellfire_blast", 13476, "unavailable", None),
])
def test_real_windows(match, pid, episode, key, tick, status, use):
    root = Path(__file__).resolve().parents[1] / "storage"
    if not (root / f"match-{match}-context3.json").exists():
        pytest.skip("local v3 export unavailable")
    report = analyze(ReplayStore(root).replay(match), pid, episode)
    windows = report["alternatives"]["windows"]
    assert all(w["last_tick"] < report["decision_tick"] for w in windows)
    window = next(w for w in windows if w["key"] == key and any(s["tick"] == tick for s in w["samples"]))
    assert window["status"] == status and window.get("used_ticks") == use
    if use:
        assert "hypothesis" not in window
