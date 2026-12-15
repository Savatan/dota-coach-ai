"""Retrospective review. Rule assessments are never model input or expert labels."""
from dataclasses import asdict

from .context_builder import Timeline
from .evidence import Assessment, Evidence, unknown
from .models import VERSION
from .rules import RULES, repeated, critical_cast, wasted

TITLES = {key: title for key, (_, title) in RULES.items()}
MESSAGES = {
    "death": "В журнале зафиксирована смерть без признака воскрешения.",
    "reincarnation": "Подтверждено воскрешение. Его источник не установлен.",
    "death_reincarnation_unknown": "Исход события неизвестен. Нет подтверждённого признака воскрешения.",
    "action": "В журнале зафиксировано применение способности или предмета.",
}
SIGNALS = {"observed", "expert_hypothesis"}


def evaluate(review):
    results = []
    kind = review.event["kind"]
    for category, (rule, _) in RULES.items():
        if kind == "death_reincarnation_unknown":
            result = unknown(category, "Признак воскрешения")
        elif kind == "reincarnation":
            result = Assessment(category, "excluded", "Воскрешение исключено из оценки смертей.")
        elif not review.interval:
            result = unknown(category, "Длительность тика")
        elif kind == "action" and rule not in (critical_cast, wasted):
            result = Assessment(category, "excluded", "Проверка вне области этого события.")
        elif rule is repeated:
            result = repeated(review, results)
        else:
            result = rule(review)
        results.append(result)
    return results


def describe(timeline, review, results):
    event, d = review.event, review.decision
    kind = event["kind"]
    info, player = timeline.replay.info, timeline.player
    source = "combat_events" if kind == "action" else "hero_deaths"
    facts = [Evidence(event["tick"], source, MESSAGES[kind])]
    if d:
        if d.basis == "action":
            facts.append(Evidence(d.tick, "combat_events", f"Применение в журнале — {d.name or 'название неизвестно'}."))
        else:
            facts.append(Evidence(d.tick, "combat_events", "Получен урон. Это ориентир для просмотра, команда игрока неизвестна."))
        before = [f for f in review.frames if 0 < d.tick - f["tick"] <= review.ticks(1.2)]
        if before and (h := before[-1]["hero"]):
            values = [f"{label} {h[k]:g}" for k, label in (("health", "HP"), ("mana", "MP"), ("level", "Уровень"))
                      if h.get(k) is not None]
            if values:
                facts.append(Evidence(before[-1]["tick"], "hero_states", " · ".join(values)))
    findings = [r for r in results if r.status in SIGNALS]
    return dict(schema_version=VERSION, match_id=info["match_id"], player_id=timeline.pid,
                hero=player.get("hero"), hero_id=player.get("hero_id"), role=timeline.role,
                patch_version=info.get("patch_version"), game_build=info.get("game_build"),
                category=kind, decision_tick=d.tick if d else None, decision_basis=d.basis if d else None,
                decision_time_seconds=d.time_seconds if d else None,
                event_tick=event["tick"], game_time_seconds=event.get("game_time_seconds"),
                facts=[asdict(x) for x in facts], model_prediction=None,
                priority="high" if any(r.priority == "high" for r in findings) else "normal" if findings else None,
                source="expert_rule", rules=[dict(title=TITLES[r.category], **asdict(r)) for r in results])


def reviews(timeline):
    prior = []
    for event in timeline.episodes:
        review = timeline.review(event)
        review.previous = tuple(prior)
        results = evaluate(review)
        if event["kind"] == "death":
            prior.extend(dict(tick=event["tick"], category=r.category, title=TITLES[r.category]) for r in results
                         if r.status in SIGNALS and r.category != "repeated_risk")
        yield review, results


def analyze(replay, pid, episode_id, role=None, include_context=False):
    timeline = Timeline(replay, pid, role)
    for review, results in reviews(timeline):
        if review.event["id"] == episode_id:
            report = describe(timeline, review, results)
            if include_context:
                report["context"] = timeline.context(review)
            return report
    raise LookupError("Эпизод не найден.")
