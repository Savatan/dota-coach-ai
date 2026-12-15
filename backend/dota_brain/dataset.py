"""Stream local UTF-8 JSONL. Only features_before is a candidate model input."""
import argparse
import json
from pathlib import Path

from ..replays import ReplayStore
from .context_builder import Timeline
from .conditions import control_window, effects
from .decision_evaluator import describe, evaluate, reviews
from .feature_extractor import features, summary
from .models import VERSION, USES
from .situation_detector import actions


def sample(timeline, review, results, split):
    report = describe(timeline, review, results)
    d = review.decision
    before, chosen, after = None, None, None
    if d:
        before = features(timeline, d.tick)
        _, during = timeline.range(d.tick, d.tick + 1)
        chosen = [e for e in during if e["kind"] in USES and review.own(e, "source")]
        end = d.tick + timeline.ticks(5)
        frames, events = timeline.range(d.tick + 1, end + 1)
        last = timeline.replay.info.get("last_tick")
        after = dict(end_tick=end, reaches_end=end <= last if last is not None else None,
                     control_history=control_window(timeline, d.tick+1, end+1),
                     modifiers=effects(timeline, d.tick+1, end+1),
                     hero_events=[e for e in timeline.episodes if d.tick < e["tick"] <= end],
                     frames=frames, events=events, **summary(frames, events, timeline.pid))
    return dict(schema_version=VERSION, split=split, match_id=report["match_id"],
                player_id=timeline.pid, game_build=report["game_build"], decision_tick=report["decision_tick"],
                features_before=before, actions=chosen,
                consequences=dict(next_5s=after, anchor=review.event),
                expert_labels=None, rule_assessments=report["rules"])


def rows(timeline, split, include_actions=False):
    for review, results in reviews(timeline):
        yield sample(timeline, review, results, split)
    if include_actions and timeline.dt:
        # Sampling must not depend on whether this hero dies in the future.
        for event in actions(timeline):
            review = timeline.review(event)
            yield sample(timeline, review, evaluate(review), split)


def partitions(ids, held_out, metadata=None):
    if not held_out <= ids:
        raise ValueError("Тестовый матч отсутствует в экспорте")
    # Optional external grouping only. Player IDs in v2 are local to the match.
    if metadata is not None:
        seen = {}
        for match in ids:
            for group in metadata[match].get("player_groups", []):
                if seen.setdefault(group, match in held_out) != (match in held_out):
                    raise ValueError("Один игрок попал в обе выборки")
        if any("unix_time" in metadata[m] for m in ids) and held_out and ids - held_out:
            if max(metadata[m]["unix_time"] for m in ids - held_out) >= min(
                    metadata[m]["unix_time"] for m in held_out):
                raise ValueError("Обучающие матчи должны предшествовать тестовым")
    return {match: "test" if match in held_out else "train" for match in ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage", type=Path, default=Path("storage"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--test-match", action="append", default=[])
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--actions", action="store_true")
    parser.add_argument("--player", action="append", help="MATCH_ID:PLAYER_ID (repeatable)")
    args = parser.parse_args()
    store = ReplayStore(args.storage)
    selection = {}
    for value in args.player or []:
        match, pid = value.split(":")
        selection.setdefault(match, set()).add(int(pid))
    ids = set(selection or store.catalog())
    groups = json.loads(args.metadata.read_text(encoding="utf-8")) if args.metadata else None
    splits = partitions(ids, set(args.test_match), groups)
    if args.output.suffix != ".jsonl" or not ids:
        parser.error("Нужны обработанные матчи и выходной файл .jsonl")
    args.output.parent.mkdir(exist_ok=True, parents=True)
    count = 0
    with args.output.open("x", encoding="utf-8") as file:
        for match in sorted(ids):
            replay = store.replay(match)
            for pid in sorted(selection.get(match, replay.players)):
                for row in rows(Timeline(replay, pid), splits[match], args.actions):
                    file.write(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
                    count += 1
    print(f"{count} rows written to {args.output}")


if __name__ == "__main__":
    main()
