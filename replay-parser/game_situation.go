package main

import (
	"math"
	"sort"
)

type gameSituation struct {
	Kind      string           `json:"kind"`
	StartTick *uint32          `json:"start_tick"`
	EndTick   *uint32          `json:"end_tick"`
	Death     situationDeath   `json:"death"`
	Before    situationSegment `json:"before"`
	At        situationSegment `json:"at"`
	After     situationSegment `json:"after"`
}

type situationDeath struct {
	Tick          uint32   `json:"tick"`
	TimeSeconds   *float32 `json:"time_seconds"`
	VictimHero    string   `json:"victim_hero"`
	VictimTeam    *uint32  `json:"victim_team"`
	AttackerUnit  *string  `json:"attacker_unit"`
	AttackerTeam  *uint32  `json:"attacker_team"`
	Reincarnating *bool    `json:"reincarnating"`
}

type situationSegment struct {
	Frames         []situationFrame `json:"frames"`
	Events         []combatEvent    `json:"events"`
	DamageReceived *uint64          `json:"damage_received"`
	DamageDealt    *uint64          `json:"damage_dealt"`
}

type situationFrame struct {
	Tick              uint32          `json:"tick"`
	ReplayTimeSeconds *float64        `json:"replay_time_seconds"`
	Target            *heroState      `json:"target"`
	TargetHealthDelta *int64          `json:"target_health_delta"`
	Others            []situationHero `json:"others"`
}

type situationHero struct {
	State            heroState `json:"state"`
	Relationship     *string   `json:"relationship"`
	DistanceToTarget *float64  `json:"distance_to_target_xy"`
}

func buildSituations(match *matchData) []gameSituation {
	situations := []gameSituation{}
	if match.TargetPlayer == nil {
		return situations
	}
	target := match.TargetPlayer
	teams := make(map[int32]int32)
	for _, candidate := range match.Players {
		if candidate.ID != nil {
			teams[*candidate.ID] = candidate.Team
		}
	}
	for _, death := range match.HeroDeaths {
		victim := findRosterHero(match.Players, death.VictimHero, death.VictimTeam)
		if victim == nil || (!sameKnown(victim.ID, target.ID) && !sameKnown(victim.SteamID64, target.SteamID64)) {
			continue
		}
		situation := gameSituation{Kind: "death_reincarnation_unknown", Death: situationDeath{
			Tick: death.Tick, TimeSeconds: death.TimeSeconds, VictimHero: death.VictimHero,
			VictimTeam: known(death.VictimTeam, death.VictimTeam != 0), AttackerTeam: known(death.AttackerTeam, death.AttackerTeam != 0),
			AttackerUnit:  known(death.AttackerUnit, death.AttackerUnit != "" && death.AttackerUnit != "dota_unknown"),
			Reincarnating: death.Reincarnating,
		}}
		if death.Reincarnating != nil {
			situation.Kind = "death"
			if *death.Reincarnating {
				situation.Kind = "reincarnation"
			}
		}
		start, end := death.Tick, death.Tick
		if match.TickIntervalSeconds != nil {
			start, end = situationBounds(death.Tick, match.LastTick, *match.TickIntervalSeconds)
			situation.StartTick, situation.EndTick = &start, &end
		}
		beforeFrames, atFrames, afterFrames := splitTicks(match.HeroStates, func(frame heroStateFrame) uint32 { return frame.Tick }, start, death.Tick, end)
		if exact, ok := match.deathFrames[death.Tick]; ok {
			atFrames = []heroStateFrame{exact}
		}
		beforeEvents, atEvents, afterEvents := splitTicks(match.CombatEvents, func(event combatEvent) uint32 { return event.Tick }, start, death.Tick, end)
		var previousTarget *heroState
		situation.Before = buildSituationSegment(beforeFrames, beforeEvents, target, teams, match.TickIntervalSeconds != nil, &previousTarget)
		situation.At = buildSituationSegment(atFrames, atEvents, target, teams, match.TickIntervalSeconds != nil, &previousTarget)
		situation.After = buildSituationSegment(afterFrames, afterEvents, target, teams, match.TickIntervalSeconds != nil, &previousTarget)
		situations = append(situations, situation)
	}
	return situations
}

func situationBounds(tick, last uint32, interval float64) (uint32, uint32) {
	before := uint64(math.Round(15 / interval))
	after := uint64(math.Round(5 / interval))
	return uint32(uint64(tick) - min(uint64(tick), before)), uint32(min(uint64(max(last, tick)), uint64(tick)+after))
}

// The outer limits are inclusive. Everything on the anchor tick belongs to the
// event itself because packet order alone does not establish sub-tick causality.
func splitTicks[T any](items []T, tick func(T) uint32, start, anchor, end uint32) ([]T, []T, []T) {
	lo := sort.Search(len(items), func(i int) bool { return tick(items[i]) >= start })
	at := sort.Search(len(items), func(i int) bool { return tick(items[i]) >= anchor })
	after := sort.Search(len(items), func(i int) bool { return tick(items[i]) > anchor })
	hi := sort.Search(len(items), func(i int) bool { return tick(items[i]) > end })
	return items[lo:at], items[at:after], items[after:hi]
}

func buildSituationSegment(frames []heroStateFrame, events []combatEvent, target *targetPlayer, teams map[int32]int32, hasClock bool, previous **heroState) situationSegment {
	segment := situationSegment{Frames: []situationFrame{}, Events: []combatEvent{}}
	for _, frame := range frames {
		view := situationFrame{Tick: frame.Tick, ReplayTimeSeconds: known(frame.ReplayTimeSeconds, hasClock), Others: []situationHero{}}
		for i := range frame.Heroes {
			state := &frame.Heroes[i]
			if target.ID != nil && state.PlayerID == *target.ID {
				view.Target = state
				break
			}
		}
		view.TargetHealthDelta = healthDelta(*previous, view.Target)
		*previous = view.Target
		for _, state := range frame.Heroes {
			if target.ID != nil && state.PlayerID == *target.ID {
				continue
			}
			other := situationHero{State: state}
			if team, ok := teams[state.PlayerID]; ok && (team == 2 || team == 3) && (target.Team == 2 || target.Team == 3) {
				relation := "enemy"
				if team == target.Team {
					relation = "ally"
				}
				other.Relationship = &relation
			}
			if view.Target != nil {
				other.DistanceToTarget = distanceXY(view.Target.Position, state.Position)
			}
			view.Others = append(view.Others, other)
		}
		segment.Frames = append(segment.Frames, view)
	}
	for _, event := range events {
		sourceID, targetID := actorPlayerID(event.Source), actorPlayerID(event.Target)
		if sourceID == nil && targetID == nil {
			continue
		}
		segment.Events = append(segment.Events, event)
		if event.Kind == "damage" && event.DamageAmount != nil {
			if sameKnown(sourceID, target.ID) {
				segment.DamageDealt = addDamage(segment.DamageDealt, *event.DamageAmount)
			}
			if sameKnown(targetID, target.ID) {
				segment.DamageReceived = addDamage(segment.DamageReceived, *event.DamageAmount)
			}
		}
	}
	return segment
}

func actorPlayerID(actor *combatActor) *int32 {
	if actor == nil {
		return nil
	}
	return actor.PlayerID
}

func addDamage(total *uint64, amount uint32) *uint64 {
	if total == nil {
		return known(uint64(amount), true)
	}
	*total += uint64(amount)
	return total
}

func healthDelta(previous, current *heroState) *int64 {
	if previous == nil || current == nil || previous.Health == nil || current.Health == nil ||
		!sameKnown(previous.EntityIndex, current.EntityIndex) {
		return nil
	}
	return known(int64(*current.Health)-int64(*previous.Health), true)
}

func distanceXY(a, b worldPosition) *float64 {
	if a.X == nil || a.Y == nil || b.X == nil || b.Y == nil {
		return nil
	}
	return known(math.Hypot(float64(*a.X)-float64(*b.X), float64(*a.Y)-float64(*b.Y)), true)
}
