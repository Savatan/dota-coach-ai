from ..evidence import Evidence, finding, negative, unknown
from ..models import USES
from ..conditions import BLOCKERS, LABELS

RADIUS = 1200


def numbers(r):
    key = "outnumbered"
    if not r.frames or r.event["tick"] - r.frames[-1]["tick"] > r.ticks(1.5):
        return unknown(key, "Свежий снимок перед событием")
    f = r.frames[-1]
    others = f["others"]
    ids = {x["player_id"] for x in others}
    if (len(r.teams) != 10 or len(others) != 9 or ids != set(r.teams) - {r.player["player_id"]}
            or (f["hero"] or {}).get("life_state") != "alive"
            or any(x.get("life_state") not in {"alive", "dead", "dying", "reincarnating"}
                   or x["relation"] is None or x["life_state"] == "alive" and x["distance"] is None
                   for x in others)):
        return unknown(key, "Состав команд, состояние жизни и координаты всех живых героев")
    nearby = [x for x in others if x["life_state"] == "alive" and x["distance"] <= RADIUS]
    allies = 1 + sum(x["relation"] == "ally" for x in nearby)
    enemies = sum(x["relation"] == "enemy" for x in nearby)
    if enemies <= allies:
        return negative(key, "Локального численного перевеса противника в снимке нет.")
    evidence = [Evidence(f["tick"], "hero_states",
                         f"В радиусе {RADIUS} ед. свои (включая игрока) — {allies}, противники — {enemies}.")]
    for x in sorted(nearby, key=lambda x: x["distance"]):
        side = "Союзник" if x["relation"] == "ally" else "Противник"
        name = (x.get("hero") or str(x["player_id"])).removeprefix("npc_dota_hero_").replace("_", " ").title()
        evidence.append(Evidence(f["tick"], "hero_states", f"{side} {name} в {x['distance']:.0f} ед."))
    return finding(key, "Численный перевес по координатам наблюдателя. Участие в бою не установлено.",
                   evidence, missing=("Обзор игрока и возможность союзников помочь",))


def critical_cast(r):
    key = "critical_cast"
    d = r.decision
    if d is None:
        return unknown(key, "Тик применения способности")
    if d.basis != "action":
        return negative(key, "В выбранной точке нет зарегистрированного применения.")
    # Action-tick events are outcomes, never fed into pre-decision features.
    cast = next((e for e in r.events if e["tick"] == d.tick and e["kind"] == "ability_cast"
                 and r.own(e, "source")), None)
    if not cast:
        return negative(key, "Нет применения способности на выбранном тике.")
    target = cast.get("target") or {}
    team = r.teams.get(target.get("player_id"))
    if team not in (2, 3) or target.get("is_illusion") is not False or r.player.get("team") not in (2, 3):
        return unknown(key, "Подтверждённая цель применения")
    if team == r.player["team"]:
        return negative(key, "Цель не относится к противникам.")
    before = [f for f in r.frames if 0 < d.tick - f["tick"] <= r.ticks(1.2)]
    if not before or not before[-1]["hero"]:
        return unknown(key, "Свежий снимок до применения")
    f = before[-1]
    h = f["hero"]
    hp, maximum = h.get("health"), h.get("max_health")
    if h.get("life_state") != "alive" or hp is None or not maximum or not cast.get("name"):
        return unknown(key, "Состояние живого героя, запас здоровья и название способности")
    hits = [e for e in r.events if f["tick"] < e["tick"] < d.tick and
            e["kind"] == "damage" and r.own(e, "target")]
    if hits and hits[-1].get("target_health") is None:
        return unknown(key, "Здоровье после последнего удара")
    if hp <= 0 or hp > maximum * .25 or hits and not 0 < hits[-1]["target_health"] <= maximum * .25:
        return negative(key, "Низкий запас здоровья до применения не подтверждён.")
    control = (r.before_action or {}).get("control")
    if control and any(control["flags"].get(k) for k in BLOCKERS["ability"]):
        return unknown(key, "На предыдущем тике действовал контроль. Неизвестны момент приказа и исключения применения")
    return finding(key, "В последнем снимке перед применением на противника оставалось не более четверти HP.",
                   [Evidence(f["tick"], "hero_states", f"Здоровье {hp} из {maximum}."),
                    Evidence(d.tick, "combat_events", f"Применение {cast['name']} по герою противника.")],
                   hypothesis="Возможно, герой продолжил бой при критически низком здоровье. Применение могло помогать отступлению.",
                   missing=("Цель решения и безопасный путь отхода",), priority="high")


def reaction(r):
    key = "rapid_loss"
    if len(r.frames) < 2:
        return unknown(key, "Последовательность снимков здоровья")
    valid = False
    for a, b in zip(r.frames, r.frames[1:]):
        x, y = a["hero"] or {}, b["hero"] or {}
        if (b["tick"] - a["tick"] > r.ticks(1.2) or not x.get("max_health")
                or x.get("max_health") != y.get("max_health")
                or any(h.get("life_state") != "alive" or h.get("health") is None for h in (x, y))):
            continue
        valid = True
        if x["health"] - y["health"] < x["max_health"] * .30:
            continue
        finish = b["tick"] + r.ticks(2)
        if finish >= r.event["tick"]:
            return unknown(key, "Две секунды наблюдения после быстрого падения HP до события")
        section = [e for e in r.events if a["tick"] <= e["tick"] <= finish]
        hits = [e for e in section if a["tick"] < e["tick"] <= b["tick"] and
                e["kind"] == "damage" and r.own(e, "target") and (e.get("damage_amount") or 0) > 0]
        if not hits:
            return unknown(key, "Входящий урон в журнале")
        if any(e["kind"] in USES and (e.get("source") or {}).get("player_id") == r.player["player_id"]
               for e in section):
            return negative(key, "В интервале было применение предмета или способности.")
        # Check the whole reaction window, not the unrelated last cast before death.
        for i, change in enumerate(r.controls):
            stop = r.controls[i+1]["tick"] if i+1 < len(r.controls) else r.event["tick"]
            if stop <= hits[0]["tick"] or change["tick"] > finish:
                continue
            if change["flags"] is None:
                return unknown(key, "Непрерывная история контроля в окне реакции")
            flags = change["flags"] or {}
            limits = [LABELS[k] for k in ("stunned", "hexed", "silenced", "muted") if flags.get(k)]
            if limits:
                return finding(key, "Потеря HP совпала с контролем. Задержку реакции оценить нельзя.",
                               [Evidence(a["tick"], "hero_states", f"До снижения {x['health']} HP."),
                                Evidence(b["tick"], "hero_states", f"После снижения {y['health']} HP."),
                                Evidence(max(change["tick"], hits[0]["tick"]), "control_changes", ", ".join(limits))],
                               missing=("Доступность конкретной защиты в оставшуюся часть окна",))
        return finding(key, "За один шаг наблюдения потеряно не менее 30% максимального HP.",
                       [Evidence(a["tick"], "hero_states", f"Было {x['health']} из {x['max_health']} HP."),
                        Evidence(b["tick"], "hero_states", f"Осталось {y['health']} HP."),
                        Evidence(hits[-1]["tick"], "combat_events", f"В интервале зарегистрировано {sum(e['damage_amount'] for e in hits)} ед. входящего урона."),
                        Evidence(finish, "combat_events", "До этой точки за две секунды после падения HP применений в журнале нет.")],
                       hypothesis="Возможна задержка реакции на потерю здоровья. Передвижение и приказы журнал не показывает.",
                       missing=("Приказы игрока, контроль и доступность защитных действий",))
    return negative(key, "Порог быстрого падения HP не достигнут.") if valid else unknown(key, "Сопоставимые снимки HP")


def repeated(r, results):
    key = "repeated_risk"
    current = {x.category for x in results if x.status in ("observed", "expert_hypothesis")}
    earlier = [x for x in r.previous if x["tick"] < r.event["tick"] and x["category"] in current]
    if not earlier:
        if not current and any(x.status == "insufficient_evidence" for x in results):
            return unknown(key, "Сопоставимое подтверждённое наблюдение")
        return negative(key, "Нет подтверждённого повторения в предыдущих эпизодах матча.")
    prev = earlier[-1]
    return finding(key, "В этом матче уже встречалась ситуация той же категории.",
                   [Evidence(t, "expert_rule", prev["title"]) for t in (prev["tick"], r.event["tick"])])
