"""Observed restrictions, never a simulation of an order or enemy vision."""
from bisect import bisect_right
from .models import USES

# Low bits of Source 2 modifierstate. Only decode layouts checked on local replays.
BUILDS = {6850, 6907, 7029}
BITS = {0: "rooted", 1: "disarmed", 3: "silenced", 4: "muted", 5: "stunned", 6: "hexed"}
LABELS = {"rooted": "обездвиживание", "disarmed": "обезоруживание",
          "silenced": "безмолвие", "muted": "запрет предметов",
          "stunned": "оглушение", "hexed": "превращение"}
BLOCKERS = {"ability": ("stunned", "hexed", "silenced"), "item": ("stunned", "hexed", "muted")}

# Explicit, small expert dictionary. Not a field on the Manta modifier message.
BUFFS = {"modifier_rune_haste", "modifier_rune_arcane", "modifier_rune_doubledamage",
         "modifier_rune_regen", "modifier_rune_invis", "modifier_rune_shield",
         "modifier_axe_berserkers_call_armor", "modifier_fountain_aura_buff",
         "modifier_fountain_invulnerability", "modifier_tower_aura_bonus",
         "modifier_item_ring_of_basilius_effect", "modifier_item_phase_boots_active",
         "modifier_bottle_regeneration", "modifier_tango_heal",
         "modifier_drow_ranger_marksmanship_aura_bonus", "modifier_temp_attack_speed_boosted",
         "modifier_legion_commander_outfight_them_buff"}
DEBUFFS = {"modifier_stunned", "modifier_silence", "modifier_hexxed", "modifier_sheepstick_debuff",
           "modifier_lion_voodoo", "modifier_night_stalker_crippling_fear", "modifier_naga_siren_ensnare",
           "modifier_rod_of_atos_debuff", "modifier_drowranger_wave_of_silence",
           "modifier_item_radiance_debuff", "modifier_lina_slow_burn",
           "modifier_nevermore_requiem_fear", "modifier_nevermore_requiem_slow",
           "modifier_primal_beast_uproar_slow", "modifier_item_stormcrafter_slow",
           "modifier_invoker_cold_snap_freeze", "modifier_monkey_king_unperched_stunned"}


def decode(build, mask):
    if build not in BUILDS or type(mask) is not int or not 0 <= mask < 128:
        return None
    return {name: bool(mask & (1 << bit)) for bit, name in BITS.items()}


def control_at(timeline, tick):
    entries = timeline.replay.controls.get(timeline.pid, [])
    i = bisect_right(entries, tick, key=lambda x: x[0]) - 1
    last = timeline.replay.info.get("last_tick")
    if i < 0 or last is not None and tick > last:
        return None
    observed, mask = entries[i]
    flags = decode(timeline.replay.info.get("game_build"), mask)
    return dict(observed_tick=observed, flags=flags) if flags is not None else None


def control_window(timeline, start, stop):
    """Effective state on start plus changes strictly before stop."""
    start = max(start, 0)
    if start >= stop:
        return []
    entries = timeline.replay.controls.get(timeline.pid, [])
    pos = bisect_right(entries, start, key=lambda x: x[0])
    before = control_at(timeline, start)
    changes = [dict(tick=start, flags=before["flags"] if before else None)]
    for i in range(pos, len(entries)):
        t, mask = entries[i]
        if t >= stop:
            break
        flags = decode(timeline.replay.info.get("game_build"), mask)
        if changes[-1]["tick"] == t:
            changes[-1]["flags"] = flags
        else:
            changes.append(dict(tick=t, flags=flags))
    return changes


def effects(timeline, start, stop):
    """Observer-only. Do not expose future removals, even as a completion flag."""
    rows = []
    for m in timeline.replay.modifiers.get(timeline.pid, []):
        first, end, name = m["start_tick"], m.get("end_tick"), m.get("name")
        if first >= stop:
            break
        # Include only observed boundaries in this window. Never retain all
        # unpaired modifiers from the beginning of a long replay.
        if first < start and not (end is not None and start <= end < stop):
            continue
        category = None
        if timeline.replay.info.get("game_build") in BUILDS and isinstance(name, str):
            category = "buff" if name in BUFFS else "debuff" if name in DEBUFFS else None
        # A missing removal is not proof of persistence. Return the observation,
        # not a list of allegedly active effects.
        rows.append(dict(name=name, category=category, serial=m.get("serial"), start_tick=first,
                         end_tick=end if end is not None and end < stop else None))
    return rows


def restrictions(control, kind):
    if not control or not control.get("flags"):
        return []
    return [flag for flag in BLOCKERS[kind] if control["flags"].get(flag) is True]


def check_slot(slot, hero, control):
    """Only rule out ordinary casts. Exceptions, targets and costs may be dynamic."""
    blocked = restrictions(control, slot["kind"])
    observed = []
    if hero.get("life_state") in ("dead", "dying", "reincarnating"):
        observed.append("not_alive")
    if slot.get("hidden") is True:
        observed.append("hidden")
    if slot["kind"] == "ability" and slot.get("level") == 0:
        observed.append("unlearned")
    if slot.get("activated") is False:
        observed.append("inactive")
    if (slot.get("cooldown_seconds") or 0) > 0 or slot.get("indefinite_cooldown") is True:
        observed.append("cooldown")
    if slot.get("in_ability_phase") is True:
        observed.append("casting")
    mana, cost = hero.get("mana"), slot.get("mana_cost")
    if cost is not None and mana is not None and mana < cost:
        observed.append("below_listed_mana")
    # The snapshot is not the state at a later tick. A zero cooldown does not
    # establish an active ability, a charge, range, an eligible target or an order.
    return dict(kind=slot["kind"], slot=slot["slot"], entity_class=slot["entity_class"],
                mana_cost=cost, restrictions=blocked, snapshot_limits=observed,
                status="restricted" if blocked else "snapshot_limited" if observed else "unknown",
                ordinary_cast_blocked=bool(blocked) if control else None,
                usable=None)


def action_context(timeline, tick, slots=None):
    if slots is None:
        slots = timeline.slots(tick)
    control = control_at(timeline, tick)
    frame = timeline.replay.state(timeline.pid, tick)["frame"] or {}
    hero = frame.get("hero") or {}
    # Actual uses are retrospective evidence. Never pass these to features().
    uses = []
    for event in timeline.range(tick, tick+1)[1]:
        actor = event.get("source") or {}
        if (event["kind"] in USES and actor.get("player_id") == timeline.pid
                and actor.get("unit") == timeline.player["hero"] and actor.get("is_illusion") is False):
            uses.append(dict(tick=tick, kind=event["kind"], name=event.get("name")))
    return dict(tick=tick, control=control, snapshot_tick=frame.get("tick"),
                mana=hero.get("mana"), max_mana=hero.get("max_mana"),
                observed_uses=uses,
                actions=[check_slot(slot, hero, control) for slot in slots], verified_options=None)
