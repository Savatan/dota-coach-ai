"""Rules requiring independent, tick-specific validation beyond the v2 log."""
from ..evidence import Evidence, finding, negative, unknown
from ..conditions import LABELS, restrictions


def proof(r, kind):
    if not r.decision:
        return None
    return next((p for p in r.opportunities if p.kind == kind and p.tick == r.decision.tick
                 and p.source.strip() and p.name.strip()), None)


def omission(r, kind, key):
    context = r.before_action or {}
    control = context.get("control")
    blocked = restrictions(control, kind)
    if blocked:
        labels = ", ".join(LABELS[name] for name in blocked)
        return unknown(key, f"Перед ориентиром действует ограничение ({labels}). "
                       "Нужна проверка исключений для конкретного действия и времени на применение")
    p = proof(r, kind)
    if not p or p.usable is None or p.unused is None or not p.entity_class:
        return unknown(key, "Проверенная защитная функция и соответствие слота журналу",
                       "Стоимость, заряды, цель, дальность и время на применение",
                       "Исключения и условия применения конкретного действия" if control else
                       "Контроль, безмолвие и запреты на применение")
    if not p.usable or not p.unused:
        return negative(key, "Действие недоступно или уже выполнено.")
    recent = [f for f in r.frames if 0 < p.tick - f["tick"] <= r.ticks(1.2)]
    if not recent or (recent[-1]["hero"] or {}).get("life_state") != "alive":
        return unknown(key, "Состояние живого героя до решения")
    slot = next((s for s in r.slots if s["kind"] == kind and s["slot"] == p.slot
                 and s["entity_class"] == p.entity_class and s["observed_tick"] < p.tick), None)
    if not slot or (kind == "item" and p.slot not in range(6)):
        return unknown(key, "Подтверждённый активный слот")
    if slot.get("hidden") is True or (slot.get("mana_cost") is not None and
            context.get("mana") is not None and slot["mana_cost"] > context["mana"]):
        return unknown(key, "Скрытый слот или нехватка маны по снимку. Нужна проверка в момент применения")
    expected = dict(activated=True, frozen_cooldown=False, indefinite_cooldown=False, in_ability_phase=False)
    if (slot.get("cooldown_seconds") != 0 or any(slot.get(k) is not v for k, v in expected.items())
            or kind == "ability" and not (slot.get("level") or 0) > 0):
        return unknown(key, "Согласованные данные об активации, уровне и перезарядке")
    if any(e.get("name") == p.name and e["kind"] in ("item_use", "ability_cast")
           and p.tick <= e["tick"] and r.own(e, "source") for e in r.events):
        return negative(key, "В журнале есть применение.")
    return finding(key, f"Доступность {p.name} подтверждена отдельно, применения не было.",
                   [Evidence(slot["observed_tick"], "action_state_changes", p.entity_class),
                    Evidence(p.tick, p.source, p.name)], hypothesis="Возможно, упущен момент для защиты.",
                   alternatives=(p.alternative or f"Применить {p.name} на тике {p.tick}.",))


def defense(r):
    return omission(r, "item", "unused_defense")


def ability(r):
    return omission(r, "ability", "unused_ability")


def retreat(r):
    key = "retreat"
    p = proof(r, key)
    if not p or p.route_safe is None or p.unused is None:
        return unknown(key, "Проверенный маршрут, проходимость, обзор, контроль и приказы движения")
    if not p.route_safe or not p.unused:
        return negative(key, "Маршрут небезопасен или отход уже начался.")
    return finding(key, "Доступный путь отхода не использован.", [Evidence(p.tick, p.source, p.name)],
                   hypothesis="Возможно, упущен момент для отхода.", alternatives=(p.alternative or p.name,))


def wasted(r):
    key = "wasted_item"
    p = proof(r, key)
    if not p or p.effect_wasted is None:
        return unknown(key, "Независимая проверка цели, эффекта и условий использования предмета")
    if not p.effect_wasted:
        return negative(key, "Бесполезное применение не подтверждено.")
    if not any(e["tick"] == p.tick and e["kind"] == "item_use" and e.get("name") == p.name
               and r.own(e, "source") for e in r.events):
        return unknown(key, "Подтверждённое применение предмета этим героем на выбранном тике")
    return finding(key, f"Проверка подтвердила безрезультатное применение {p.name}.",
                   [Evidence(p.tick, "combat_events", p.name), Evidence(p.tick, p.source, "Нет эффекта")],
                   alternatives=(p.alternative,) if p.alternative else ())
