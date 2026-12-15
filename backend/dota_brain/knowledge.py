"""Small, offline, version-gated DotaKnowledge registry. Sources in docs/dota-brain-3.md."""
from dataclasses import dataclass, replace

# Exact tested builds. End time is only a sanity check, never a patch predictor.
BUILDS = {
    6850: ("7.41d", 1780556400, 1785394800),
    6907: ("7.41e", 1785394800, 1789455600),
    7029: ("7.42a", 1795507200, 1797379200),  # evidence cutoff 2026-12-16 UTC
}


def patch_for(info):
    verified = BUILDS.get(info.get("game_build"))
    end = info.get("end_time_unix")
    if not verified or info.get("game_mode") != 22 or type(end) is not int:
        return None
    patch, start, stop = verified
    if not start <= end < stop or info.get("gameplay_patch", patch) != patch:
        return None
    return patch


@dataclass(frozen=True)
class Mechanic:
    key: str
    name: str
    entity: str
    targets: tuple[str, ...]
    mana: tuple[int, ...] | None
    cast_range: int | None
    cast_point: float
    hypothesis: str
    enemy_range: int | None = None
    root_blocks: bool = False
    damage_lock: float | None = None
    needs_charge: bool = False
    exceptions: tuple[str, ...] = ()

    @property
    def kind(self):
        return "item" if self.key.startswith("item_") else "ability"


def item(key, name, suffix, targets, mana, distance, hypothesis, **kwargs):
    return Mechanic("item_" + key, name, "CDOTA_Item_" + suffix if suffix else "item_" + key,
                    targets, (mana,), distance, 0, hypothesis, **kwargs)


def spell(key, name, suffix, targets, mana, distance, point, hypothesis, **kwargs):
    return Mechanic(key, name, "CDOTA_Ability_" + suffix, targets, mana, distance, point,
                    hypothesis, **kwargs)


NONE = ("none",)
POINT = ("point",)
FRIEND = ("self", "ally")
BOTH = (*FRIEND, "enemy")
RULES = (
    item("black_king_bar", "Black King Bar", "Black_King_Bar", NONE, 50, None,
         "До контроля Avatar может снять часть эффектов и защитить от последующих дебаффов. Некоторые эффекты проходят сквозь защиту."),
    item("blink", "Blink Dagger", "BlinkDagger", POINT, 0, 1200,
         "Смена позиции до попадания может разорвать дистанцию. Безопасность точки неизвестна.",
         root_blocks=True, damage_lock=3),
    item("force_staff", "Force Staff", "ForceStaff", BOTH, 150, 550,
         "Толчок по направлению взгляда может вывести из опасной зоны или приблизить к противнику.", enemy_range=850),
    item("hurricane_pike", "Hurricane Pike", "Hurricane_Pike", BOTH, 150, 650,
         "Толчок может увеличить дистанцию. Итог зависит от цели и направления взгляда.", enemy_range=425),
    item("manta", "Manta Style", "MantaStyle", NONE, 125, None,
         "Базовое развеивание может снять часть эффектов. Уклонение требует точного момента."),
    item("cyclone", "Eul’s Scepter", "Cyclone", ("self", "enemy"), 175, 550,
         "Циклон на себе может переждать урон, но после приземления опасность может сохраниться."),
    item("wind_waker", "Wind Waker", None, BOTH, 175, 550,
         "Циклон на себе позволяет переждать удар и сместиться."),
    item("ghost", "Ghost Scepter", "GhostScepter", NONE, 0, None,
         "Призрачная форма защищает от физического урона, но усиливает опасность магического."),
    item("glimmer_cape", "Glimmer Cape", "GlimmerCape", FRIEND, 125, 600,
         "После задержки барьер может поглотить часть магического урона. Скрытность не гарантирована."),
    item("lotus_orb", "Lotus Orb", None, FRIEND, 175, 900,
         "Развеивание и отражение направленного заклинания могут помочь, но исходное заклинание всё равно действует."),
    spell("storm_spirit_ball_lightning", "Ball Lightning", "StormSpirit_BallLightning", POINT,
          None, None, .3, "Перемещение может помочь уйти от удара. Дальность полёта зависит от запаса маны.", root_blocks=True),
    spell("storm_spirit_electric_vortex", "Electric Vortex", "StormSpirit_ElectricVortex", ("enemy",),
          (60, 70, 80, 90), 300, .3, "Контроль ближайшего противника может прервать его действие."),
    spell("monkey_king_tree_dance", "Tree Dance", "MonkeyKing_TreeDance", ("tree",), (0,), 900, .2,
          "Прыжок на дерево может разорвать дистанцию. Нужна подходящая цель.", root_blocks=True, damage_lock=3),
    spell("monkey_king_mischief", "Mischief", "MonkeyKing_Transform", NONE, (0,), None, 0,
          "Краткая защита в момент превращения может перекрыть один удар. Секундных снимков недостаточно для оценки тайминга."),
    spell("monkey_king_boundless_strike", "Boundless Strike", "MonkeyKing_Boundless_Strike", POINT,
          (85, 90, 95, 100), 1100, .4, "Оглушение по линии может задержать преследователей."),
    spell("axe_berserkers_call", "Berserker’s Call", "Axe_BerserkersCall", NONE,
          (90, 100, 110, 120), None, .3, "Дополнительная броня может снизить физический урон, но провокация привлекает атаки."),
    spell("skeleton_king_hellfire_blast", "Wraithfire Blast", "SkeletonKing_HellfireBlast", ("enemy",),
          (95, 110, 125, 140), 525, .35, "Оглушение может задержать преследователя."),
    spell("skeleton_king_reincarnation", "Reincarnation", "SkeletonKing_Reincarnation", ("self",),
          (220, 110, 0), 0, 0, "Ручной запуск приводит к смерти. Автоматическое воскрешение оценивается отдельно."),
)
PATCHES = {row[0] for row in BUILDS.values()}
BY_ENTITY = {(m.kind, m.entity): m for m in RULES}
BY_ENTITY.update({(m.kind, m.key): m for m in RULES})
BY_ITEM_NAME = {m.key.removeprefix("item_").replace("_", ""): m for m in RULES if m.kind == "item"}


def lookup(slot, patch):
    rule = BY_ENTITY.get((slot.get("kind"), slot.get("entity_class")))
    entity = slot.get("entity_class") or ""
    if not rule and slot.get("kind") == "item" and entity.startswith("CDOTA_Item_"):
        rule = BY_ITEM_NAME.get(entity.removeprefix("CDOTA_Item_").replace("_", "").lower())
    if rule and rule.key == "monkey_king_tree_dance" and patch == "7.42a":
        return replace(rule, cast_range=1000)
    return rule
