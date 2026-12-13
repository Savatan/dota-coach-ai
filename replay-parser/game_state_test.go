package main

import (
	"bytes"
	"encoding/json"
	"io"
	"math"
	"os"
	"testing"
)

func TestHeroStateUnknownValues(t *testing.T) {
	data, err := json.Marshal(readHeroState(0, nil))
	if err != nil {
		t.Fatal(err)
	}
	const expected = `{"player_id":0,"entity_index":null,"position":{"x":null,"y":null,"z":null},"health":null,"max_health":null,"mana":null,"level":null,"life_state":null,"reincarnating":null}`
	if string(data) != expected {
		t.Fatalf("unexpected unknown values: %s", data)
	}
	if value := finiteFloat(0, true); value == nil || *value != 0 {
		t.Fatal("an observed zero must remain a number")
	}
	if finiteFloat(float32(math.NaN()), true) != nil {
		t.Fatal("a nonfinite value must be unknown")
	}
}

func TestWorldCoordinateAcrossCellBoundary(t *testing.T) {
	if origin := worldCoordinate(128, 0); origin != 0 {
		t.Fatalf("unexpected world origin: %v", origin)
	}
	before := worldCoordinate(74, 244.59375)
	after := worldCoordinate(76, 2)
	if delta := after - before; delta != 13.40625 {
		t.Fatalf("unexpected movement across the observed cell boundary: %v", delta)
	}
}

func TestHeroLifeState(t *testing.T) {
	for _, test := range []struct {
		raw           uint64
		reincarnating bool
		want          string
	}{
		{0, false, "alive"}, {1, false, "dying"}, {2, false, "dead"}, {1, true, "reincarnating"},
	} {
		state := heroLifeState(&test.raw, &test.reincarnating)
		if state == nil || *state != test.want {
			t.Errorf("raw state %d, reincarnating %t: expected %q, got %v", test.raw, test.reincarnating, test.want, state)
		}
	}
	if heroLifeState(known(uint64(99), true), nil) != nil || heroLifeState(nil, nil) != nil {
		t.Fatal("unrecognized life state must remain unknown")
	}
}

func TestMatchDeathFlag(t *testing.T) {
	const hero = "npc_dota_hero_skeleton_king"
	players := []player{{ID: known(int32(0), true), Hero: hero, Team: 2}, {ID: known(int32(1), true), Hero: hero, Team: 3}}
	flags := map[int32]bool{0: true, 1: false}
	if flag := matchDeathFlag(heroDeath{VictimHero: hero, VictimTeam: 2}, players, flags); flag == nil || !*flag {
		t.Fatal("expected the Radiant player's observed reincarnation")
	}
	if flag := matchDeathFlag(heroDeath{VictimHero: hero, VictimTeam: 3}, players, flags); flag == nil || *flag {
		t.Fatal("expected the Dire player's observed false flag")
	}
	if matchDeathFlag(heroDeath{VictimHero: hero}, players, flags) != nil ||
		matchDeathFlag(heroDeath{VictimHero: hero, VictimTeam: 2}, players, nil) != nil {
		t.Fatal("ambiguous victims and missing flags must stay unknown")
	}
}

func TestSteamReplay8957316516(t *testing.T) {
	path := os.Getenv("DOTA_COACH_TEST_REPLAY")
	if path == "" {
		t.Skip("set DOTA_COACH_TEST_REPLAY to the Steam replay 8957316516.dem")
	}
	var output bytes.Buffer
	if err := run([]string{"-json", path}, &output, io.Discard); err != nil {
		t.Fatal(err)
	}
	var match matchData
	if err := json.Unmarshal(output.Bytes(), &match); err != nil {
		t.Fatal(err)
	}
	if match.MatchID != 8957316516 || match.GameBuild != 6907 || match.LastTick != 87707 ||
		len(match.Players) != 10 || len(match.HeroKills) != 93 || len(match.HeroDeaths) != 103 {
		t.Fatalf("unexpected replay metadata or event counts: match %d, build %d, last tick %d, players %d, kills %d, deaths %d",
			match.MatchID, match.GameBuild, match.LastTick, len(match.Players), len(match.HeroKills), len(match.HeroDeaths))
	}
	if time := match.HeroKills[0].TimeSeconds; time == nil || math.Abs(float64(*time)-42.8) > 0.01 {
		t.Fatalf("unexpected first kill time: %v", time)
	}
	var wraithKing, sniper int
	for _, death := range match.HeroDeaths {
		if death.Reincarnating != nil && *death.Reincarnating {
			switch death.VictimHero {
			case "npc_dota_hero_skeleton_king":
				wraithKing++
			case "npc_dota_hero_sniper":
				sniper++
			}
		}
	}
	if wraithKing != 8 || sniper != 1 {
		t.Fatalf("unexpected observed reincarnations: Wraith King %d, Sniper %d", wraithKing, sniper)
	}
	assertDeathFlag(t, match.HeroDeaths, 13726, "npc_dota_hero_skeleton_king", false)
	assertDeathFlag(t, match.HeroDeaths, 23272, "npc_dota_hero_skeleton_king", true)
	assertDeathFlag(t, match.HeroDeaths, 33866, "npc_dota_hero_spirit_breaker", false)
	assertDeathFlag(t, match.HeroDeaths, 80022, "npc_dota_hero_sniper", true)
	for _, kill := range match.HeroKills {
		if kill.Tick == 23272 || (kill.Tick == 33866 && kill.VictimPlayerID == 0) ||
			(kill.Tick == 80022 && kill.VictimPlayerID == 3) {
			t.Fatalf("gave kill credit for a reincarnation: %#v", kill)
		}
	}
	if len(match.HeroStates) < 2800 || len(match.HeroStates) > 3000 {
		t.Fatalf("expected roughly one frame per second, got %d", len(match.HeroStates))
	}
	for i, frame := range match.HeroStates {
		if i > 0 && frame.Tick <= match.HeroStates[i-1].Tick {
			t.Fatalf("frames are not ordered at tick %d", frame.Tick)
		}
	}
	assertHeroFrame(t, match.HeroStates, 23272, 0, "reincarnating", false)
	assertHeroFrame(t, match.HeroStates, 23364, 0, "alive", true)
	assertHeroFrame(t, match.HeroStates, 80022, 3, "reincarnating", false)
	assertHeroFrame(t, match.HeroStates, 80176, 3, "alive", true)
	assertHeroFrame(t, match.HeroStates, 74068, 1, "alive", true)
}

func assertDeathFlag(t *testing.T, deaths []heroDeath, tick uint32, hero string, expected bool) {
	t.Helper()
	for _, death := range deaths {
		if death.Tick == tick && death.VictimHero == hero && death.Reincarnating != nil && *death.Reincarnating == expected {
			return
		}
	}
	t.Errorf("expected %s at tick %d with reincarnating=%t", hero, tick, expected)
}

func assertHeroFrame(t *testing.T, frames []heroStateFrame, tick uint32, playerID int32, life string, alive bool) {
	t.Helper()
	for _, frame := range frames {
		if frame.Tick < tick || frame.Tick > tick+30 {
			continue
		}
		for _, state := range frame.Heroes {
			if state.PlayerID == playerID && state.LifeState != nil && *state.LifeState == life &&
				state.Health != nil && (*state.Health > 0) == alive && state.MaxHealth != nil &&
				state.Mana != nil && state.Level != nil && state.Position.X != nil && state.Position.Y != nil && state.Position.Z != nil {
				return
			}
		}
	}
	t.Errorf("expected player %d with state %q and populated telemetry within a second of tick %d", playerID, life, tick)
}
