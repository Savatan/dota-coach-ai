package main

import (
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"testing"
)

func TestSituationsOnSteamReplays(t *testing.T) {
	for _, fixture := range []struct {
		env, playerID, hero      string
		matchID                  uint64
		damage, deaths, revivals int
	}{
		{"DOTA_COACH_TEST_REPLAY", "0", "npc_dota_hero_skeleton_king", 8957316516, 37608, 8, 8},
		{"DOTA_COACH_TEST_REPLAY_SECOND", "5", "npc_dota_hero_pudge", 8883481260, 31430, 9, 0},
		{"DOTA_COACH_TEST_REPLAY_NEW", "0", "npc_dota_hero_storm_spirit", 9138984779, 38577, 7, 0},
	} {
		t.Run(fixture.env, func(t *testing.T) {
			replay := os.Getenv(fixture.env)
			if replay == "" {
				t.Skipf("set %s to replay %d", fixture.env, fixture.matchID)
			}
			output := filepath.Join(t.TempDir(), "replay.json")
			if err := run([]string{"-player-id", fixture.playerID, "-output", output, replay}, io.Discard, io.Discard); err != nil {
				t.Fatal(err)
			}
			file, err := os.Open(output)
			if err != nil {
				t.Fatal(err)
			}
			defer file.Close()
			var match matchData
			if err := json.NewDecoder(file).Decode(&match); err != nil {
				t.Fatal(err)
			}
			assertContextExport(t, &match)
			if match.MatchID != fixture.matchID || match.SchemaVersion != 2 || len(match.Players) != 10 ||
				match.TargetPlayer == nil || match.TargetPlayer.Hero != fixture.hero || match.TargetPlayer.HeroID == nil ||
				match.TargetPlayer.SteamID64 == nil || match.TickIntervalSeconds == nil {
				t.Fatalf("unexpected replay identity or target: match %d, target %#v", match.MatchID, match.TargetPlayer)
			}
			kinds := make(map[string]int)
			for _, event := range match.CombatEvents {
				kinds[event.Kind]++
			}
			if kinds["damage"] != fixture.damage || kinds["ability_cast"] == 0 || kinds["item_use"] == 0 || kinds["item_purchase"] == 0 {
				t.Fatalf("unexpected combat event counts: %v", kinds)
			}
			cooldowns := make(map[string]bool)
			for _, change := range match.ActionStateChanges {
				if change.State != nil && change.State.CooldownSeconds != nil && *change.State.CooldownSeconds > 0 {
					cooldowns[change.Kind] = true
				}
			}
			if !cooldowns["ability"] || !cooldowns["item"] {
				t.Fatalf("expected ability and item cooldowns, found %v", cooldowns)
			}
			var deaths, revivals int
			for _, episode := range match.Situations {
				switch episode.Kind {
				case "death":
					deaths++
				case "reincarnation":
					revivals++
				}
				assertEpisodePhases(t, episode)
			}
			if deaths != fixture.deaths || revivals != fixture.revivals || len(match.Situations) != fixture.deaths+fixture.revivals {
				t.Fatalf("unexpected episode counts: deaths %d, reincarnations %d, total %d", deaths, revivals, len(match.Situations))
			}
		})
	}
}

func assertEpisodePhases(t *testing.T, episode gameSituation) {
	t.Helper()
	anchor := episode.Death.Tick
	if episode.StartTick == nil || episode.EndTick == nil || len(episode.At.Frames) != 1 || episode.At.Frames[0].Target == nil {
		t.Fatalf("expected bounds and live telemetry on the death tick %d", anchor)
	}
	for _, v := range []struct {
		phase    situationSegment
		min, max uint32
	}{
		{episode.Before, *episode.StartTick, anchor - 1}, {episode.At, anchor, anchor}, {episode.After, anchor + 1, *episode.EndTick},
	} {
		for _, frame := range v.phase.Frames {
			if frame.Tick < v.min || frame.Tick > v.max {
				t.Errorf("frame at tick %d escaped phase %d..%d", frame.Tick, v.min, v.max)
			}
		}
		for _, event := range v.phase.Events {
			if event.Tick < v.min || event.Tick > v.max {
				t.Errorf("event at tick %d escaped phase %d..%d", event.Tick, v.min, v.max)
			}
		}
	}
}
