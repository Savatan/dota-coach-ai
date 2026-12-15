"""Evaluate initiation at one sampled tick, independently of later results."""
from dataclasses import dataclass
from math import isfinite

from .conditions import BLOCKERS, LABELS
from .knowledge import Mechanic, PATCHES, lookup


@dataclass(frozen=True)
class Target:
    kind: str
    valid: bool | None = None  # includes target immunity, terrain / tree validity
    visible: bool | None = None
    distance: float | None = None
    effective_range: float | None = None  # after bonuses, never infer from base range
    source: str | None = None


def number(value):
    return type(value) in (float, int) and isfinite(value) and value >= 0


def evaluate(rule: Mechanic, *, tick, patch, slot, hero, control, target=None,
             damage_tick=None, modifiers=(), present=None, fresh=True):
    blocked, missing = [], []
    target = target or Target(rule.targets[0])
    flags = (control or {}).get("flags") or {}
    s = slot or {}
    cost, mana = s.get("mana_cost"), hero.get("mana")
    cd, level = s.get("cooldown_seconds"), s.get("level")
    base_range = rule.enemy_range if target.kind == "enemy" and rule.enemy_range else rule.cast_range
    evidence = dict(
        hero_states=dict(tick=tick if fresh else None, life_state=hero.get("life_state"), mana=mana),
        action_state_changes=dict(s), control_changes=control, damage_tick=damage_tick,
        target=vars(target), modifiers=sorted(modifiers),
    )

    def result():
        status = "unavailable" if blocked else "unknown" if missing else "available"
        return dict(key=rule.key, name=rule.name, tick=tick, status=status,
                    blocked=blocked, missing=missing, evidence=evidence,
                    confidence="limited" if status == "available" else "direct" if blocked else None)

    if patch not in PATCHES:
        missing.append("Сборка, режим или дата матча не подтверждены")
        return result()

    evidence["knowledge"] = dict(patch=patch, source=rule.key, base_range=base_range,
                                 cast_point=rule.cast_point, target_types=rule.targets,
                                 base_mana=rule.mana, needs_charge=rule.needs_charge)
    if present is False:
        blocked.append("Действие отсутствует")
        return result()
    if not slot or getattr(lookup(s, patch), "key", None) != rule.key:
        missing.append("Нет подтверждения действия в слоте")
        return result()

    blockers = BLOCKERS[rule.kind] + (("rooted",) if rule.root_blocks else ())
    for flag in blockers:
        if flag in rule.exceptions:
            continue
        if flags.get(flag) is True:
            blocked.append(LABELS[flag].capitalize())
        elif flags.get(flag) is not False:
            missing.append("Не проверено состояние «" + LABELS[flag] + "»")
    if not fresh or s.get("observed_tick", tick) > tick:
        missing.append("Нет одновременного снимка героя и слотов")
        return result()
    if hero.get("life_state") in ("dead", "dying", "reincarnating"):
        blocked.append("Герой не жив")
    elif hero.get("life_state") != "alive":
        missing.append("Неизвестно состояние жизни")
    if type(s.get("slot")) is not int or s["slot"] < 0:
        missing.append("Слот неизвестен")
    elif rule.kind == "item" and s["slot"] >= 6:
        blocked.append("Вне активного инвентаря")
    if rule.kind == "ability":
        if not number(level):
            missing.append("Уровень способности неизвестен")
        elif level == 0:
            blocked.append("Способность не изучена")
    for field, value, label in (
        ("hidden", True, "Действие скрыто"), ("activated", False, "Действие отключено"),
        ("in_ability_phase", True, "Уже применяется"),
        ("indefinite_cooldown", True, "Бессрочная перезарядка"),
    ):
        if s.get(field) is value:
            blocked.append(label)
        elif type(s.get(field)) is not bool:
            missing.append("Нет данных о признаке «" + label.lower() + "»")
    if not number(cd):
        missing.append("Неизвестна перезарядка")
    elif cd > 0:
        blocked.append(f"Перезарядка {cd:.2f} с")
    elif s.get("frozen_cooldown") is not False:
        missing.append("Состояние заморозки перезарядки не подтверждено")
    if rule.needs_charge:
        if not number(s.get("charges")):
            missing.append("Неизвестно число зарядов")
        elif not s["charges"]:
            blocked.append("Заряды закончились")
    if not number(cost) or not number(mana):
        missing.append("Нет стоимости или запаса маны")
    elif mana < cost:
        blocked.append(f"Недостаточно маны ({mana:.1f} из {cost})")
    if rule.damage_lock and damage_tick is not None:
        evidence["knowledge"]["damage_lock_seconds"] = rule.damage_lock
        if number(cd) and cd > 0:
            blocked.append(f"{rule.name} на перезарядке, недавний урон на тике {damage_tick}")
        else:
            missing.append("Недавний урон требует проверки блокировки")
    if rule.key == "skeleton_king_reincarnation":
        missing.append("Условия ручной активации не подтверждены")
    if rule.key == "storm_spirit_electric_vortex" and "enemy" in rule.targets and any(
            "ultimate_scepter" in m for m in modifiers):
        missing.append("Форма применения с улучшением требует проверки")
    if modifiers:
        uncertain = set(modifiers) - {"modifier_item_ultimate_scepter", "modifier_item_ultimate_scepter_consumed"}
        if uncertain:
            missing.append("Нужно проверить действие особого эффекта")
    if target.kind not in rule.targets:
        blocked.append("Недопустимый тип цели")
    elif target.kind not in ("none", "self"):
        if not target.source:
            missing.append("Нет источника данных о цели")
        elif target.valid is False:
            blocked.append("Недопустимая цель")
        elif target.valid is not True:
            missing.append("Допустимость цели неизвестна")
        if target.kind in ("enemy", "ally", "tree"):
            if target.source and target.visible is False:
                blocked.append("Цель не видна")
            elif target.visible is not True:
                missing.append("Видимость цели неизвестна")
        if not number(target.distance):
            missing.append("Дальность до цели неизвестна")
        elif rule.key == "storm_spirit_ball_lightning":
            # The replay provides the initial cost, not the cost of the full route.
            missing.append("Расход маны на маршрут не проверен")
        elif rule.key == "item_blink":
            if target.distance > base_range:
                missing.append("Точка за пределом базового прыжка, конечная позиция неизвестна")
        elif not number(target.effective_range):
            missing.append("Дальность с учётом бонусов неизвестна")
        elif target.source and target.distance > target.effective_range:
            blocked.append("Цель вне дальности немедленного применения")
    return result()
