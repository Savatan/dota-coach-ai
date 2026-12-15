from bisect import bisect_left, bisect_right
from math import isfinite

from .feature_extractor import features, summary
from .conditions import action_context, control_window, effects
from .models import Review
from .situation_detector import decision_point


class Timeline:
    """All slices are half-open in demo ticks. Game time comes from the log."""
    def __init__(self, replay, pid, role=None):
        self.replay = replay
        self.pid = pid
        self.player = replay.player(pid)
        self.role = role if role is not None else (
            replay.preferred_role if replay.preferred_player == pid else None)
        self.teams = {i: p.get("team") for i, p in replay.players.items()}
        dt = replay.info.get("tick_interval_seconds")
        self.dt = dt if isinstance(dt, (int, float)) and isfinite(dt) and 0 < dt <= 1 else None
        self.events = replay.events.get(pid, [])
        self.index = replay.event_ticks.get(pid, [])
        self.episodes = replay.episodes(pid)

    def ticks(self, seconds):
        return round(seconds / self.dt) if self.dt else 0

    def frame(self, tick, regular=False):
        raw = (self.replay.regular_frames if regular else self.replay.frames)[tick]
        result = self.replay.project_frame(raw, self.pid)
        by_id = {h["player_id"]: h for h in raw.get("heroes", []) if "player_id" in h}
        for other in result["others"]:
            source = by_id[other["player_id"]]
            other.update({k: source.get(k) for k in ("position", "life_state", "health", "max_health", "level")})
        return result

    def range(self, start, stop, regular=False):
        ticks = self.replay.frame_ticks
        frames = [self.frame(t, regular) for t in ticks[bisect_left(ticks, start):bisect_left(ticks, stop)]
                  if not regular or t in self.replay.regular_frames]
        return frames, self.events[bisect_left(self.index, start):bisect_left(self.index, stop)]

    def slots(self, tick):
        if not self.dt:
            return []
        idx = bisect_right(self.replay.frame_ticks, tick) - 1
        if idx < 0 or tick - self.replay.frame_ticks[idx] > self.ticks(2):
            return []
        if not (self.replay.state(self.pid, tick)["frame"] or {}).get("hero"):
            return []
        slots = []
        for (kind, slot), changes in sorted(self.replay.action_changes.get(self.pid, {}).items()):
            i = bisect_right(changes, tick, key=lambda x: x[0]) - 1
            if i < 0 or not changes[i][1]:
                continue
            observed, state = changes[i]
            fields = ("entity_class", "entity_index", "entity_serial", "level", "mana_cost", "hidden", "cooldown_seconds", "charges", "activated",
                      "frozen_cooldown", "indefinite_cooldown", "in_ability_phase")
            slots.append(dict(kind=kind, slot=slot, observed_tick=observed,
                              **{k: state.get(k) for k in fields}))
        return slots

    def review(self, event):
        end = event["tick"]
        frames, events = self.range(end - self.ticks(15), end)
        review = Review(event, None, frames, events, [], self.player, self.teams, self.dt)
        review.controls = tuple(control_window(self, end - self.ticks(15), end))
        review.decision = decision_point(review)
        if review.decision:
            review.slots = self.slots(review.decision.tick - 1)
            review.before_action = action_context(self, review.decision.tick - 1, review.slots)
            if event["kind"] == "action":
                review.events = events + self.range(end, end + 1)[1]
        return review

    def context(self, review):
        t = review.event["tick"]
        d = review.decision
        windows = {}
        frames, events = self.range(t - self.ticks(30), t)
        if self.dt:
            for n in (30, 15, 5):
                start = t - self.ticks(n)
                f = [x for x in frames if x["tick"] >= start]
                e = [x for x in events if x["tick"] >= start]
                windows[str(n)] = dict(start_tick=max(0, start), stop_exclusive=t,
                                       **summary(f, e, self.pid))
        at, on = self.range(t, t + 1)
        after, following = self.range(t + 1, t + 1 + self.ticks(5))
        before = dict(windows=windows, frames=frames, events=events,
                      controls=control_window(self, t - self.ticks(30), t),
                      modifiers=effects(self, t - self.ticks(30), t))
        return dict(
            player_before_decision=features(self, d.tick) if d and self.dt else None,
            observer=dict(visibility=None, before=before,
                          decision=dict(tick=d.tick, basis=d.basis, slots_before=review.slots,
                                        before_action=review.before_action,
                                        frame=self.replay.state(self.pid, d.tick)["frame"],
                                        events=self.range(d.tick, d.tick+1)[1]) if d else None,
                          event=dict(kind=review.event["kind"], tick=t, frames=at, events=on, slots=self.slots(t),
                                     action_context=action_context(self, t),
                                     modifiers=effects(self, t, t+1),
                                     latest_frame=self.replay.state(self.pid, t)["frame"]),
                          after=dict(frames=after, events=following,
                                     controls=control_window(self, t+1, t+1+self.ticks(5)),
                                     modifiers=effects(self, t+1, t+1+self.ticks(5)),
                                     **summary(after, following, self.pid))),
            verified_options=None)
