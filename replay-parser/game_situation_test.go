package main

import "testing"

func TestSituationWindowsAndNoFutureLeak(t *testing.T) {
	selected := player{ID: known(int32(0), true), Hero: "npc_dota_hero_lion", Team: 2}
	ally := player{ID: known(int32(1), true), Team: 2}
	enemy := player{ID: known(int32(2), true), Team: 3}
	match := &matchData{
		Players: []player{selected, ally, enemy}, TargetPlayer: &targetPlayer{ID: selected.ID, Team: selected.Team},
		TickIntervalSeconds: known(1.0/30, true), LastTick: 800, deathFrames: make(map[uint32]heroStateFrame),
		HeroDeaths: []heroDeath{{Tick: 500, VictimHero: selected.Hero, VictimTeam: 2, Reincarnating: known(true, true)}},
	}
	for _, tick := range []uint32{49, 50, 499, 500, 501, 650, 651} {
		match.HeroStates = append(match.HeroStates, testSituationFrame(tick, int32(600-tick)))
		match.CombatEvents = append(match.CombatEvents, combatEvent{
			Tick: tick, Kind: "damage", DamageAmount: known(tick, true), Source: &combatActor{PlayerID: enemy.ID}, Target: &combatActor{PlayerID: selected.ID},
		})
	}
	match.deathFrames[500] = testSituationFrame(500, 0)
	got := buildSituations(match)
	if len(got) != 1 || got[0].Kind != "reincarnation" {
		t.Fatalf("expected a separately classified reincarnation: %#v", got)
	}
	episode := got[0]
	if !sameKnown(episode.StartTick, known(uint32(50), true)) || !sameKnown(episode.EndTick, known(uint32(650), true)) {
		t.Fatalf("unexpected interval: %v to %v", episode.StartTick, episode.EndTick)
	}
	for _, test := range []struct {
		segment     situationSegment
		first, last uint32
		count       int
		received    uint64
	}{
		{episode.Before, 50, 499, 2, 549}, {episode.At, 500, 500, 1, 500}, {episode.After, 501, 650, 2, 1151},
	} {
		part := test.segment
		if len(part.Frames) != test.count || len(part.Events) != test.count || part.Frames[0].Tick != test.first ||
			part.Frames[test.count-1].Tick != test.last || part.Events[0].Tick != test.first || part.Events[test.count-1].Tick != test.last ||
			!sameKnown(part.DamageReceived, &test.received) || part.DamageDealt != nil {
			t.Fatalf("incorrect segment at ticks %d..%d: %#v", test.first, test.last, part)
		}
	}
	if !sameKnown(episode.At.Frames[0].Target.Health, known(int32(0), true)) ||
		!sameKnown(episode.At.Frames[0].TargetHealthDelta, known(int64(-101), true)) ||
		!sameKnown(episode.Before.Frames[1].TargetHealthDelta, known(int64(-449), true)) {
		t.Fatal("health deltas must use the exact death snapshot and only earlier samples")
	}
	others := episode.Before.Frames[0].Others
	if len(others) != 2 || !sameKnown(others[0].Relationship, known("ally", true)) ||
		!sameKnown(others[1].Relationship, known("enemy", true)) || !sameKnown(others[1].DistanceToTarget, known(5.0, true)) {
		t.Fatalf("unexpected surrounding heroes: %#v", others)
	}
	start, end := situationBounds(10, 30, 1.0/30)
	if start != 0 || end != 30 {
		t.Fatalf("window crossed the ends of the replay: %d..%d", start, end)
	}
}

func TestSituationWithoutClockDoesNotInventWindows(t *testing.T) {
	selected := player{ID: known(int32(0), true), Hero: "hero", Team: 2}
	match := &matchData{Players: []player{selected}, TargetPlayer: &targetPlayer{ID: selected.ID, Team: selected.Team},
		HeroDeaths: []heroDeath{{Tick: 4, VictimHero: "hero"}}, HeroStates: []heroStateFrame{testSituationFrame(4, 0)}}
	episode := buildSituations(match)[0]
	if episode.Kind != "death_reincarnation_unknown" || episode.StartTick != nil || episode.EndTick != nil ||
		len(episode.Before.Frames) != 0 || len(episode.After.Frames) != 0 || episode.At.Frames[0].ReplayTimeSeconds != nil {
		t.Fatalf("invented timing or outcome with no evidence: %#v", episode)
	}
}

func testSituationFrame(tick uint32, health int32) heroStateFrame {
	return heroStateFrame{Tick: tick, Heroes: []heroState{
		{PlayerID: 0, EntityIndex: known(int32(100), true), Health: &health, Position: worldPosition{X: known(float32(0), true), Y: known(float32(0), true)}},
		{PlayerID: 1},
		{PlayerID: 2, Position: worldPosition{X: known(float32(3), true), Y: known(float32(4), true)}},
	}}
}
