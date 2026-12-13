package main

import (
	"fmt"
	"strconv"
)

type playerSelection struct {
	steamID  *string
	playerID *int32
	role     *int
}

type targetPlayer struct {
	ID        *int32  `json:"player_id"`
	SteamID64 *string `json:"steam_id64"`
	Name      string  `json:"name"`
	Hero      string  `json:"hero"`
	HeroID    *int32  `json:"hero_id"`
	Team      int32   `json:"team"`
	Role      *int    `json:"role"`
}

func parseSelection(steam, replayID, role *string) (playerSelection, error) {
	var selection playerSelection
	if steam != nil && replayID != nil {
		return selection, fmt.Errorf("select a player with either -steam-id or -player-id")
	}
	if steam != nil {
		value, err := strconv.ParseUint(*steam, 10, 64)
		if err != nil || value == 0 {
			return selection, fmt.Errorf("invalid -steam-id %q: expected a positive decimal SteamID64", *steam)
		}
		selection.steamID = known(strconv.FormatUint(value, 10), true)
	}
	if replayID != nil {
		value, err := strconv.ParseInt(*replayID, 10, 32)
		if err != nil || value < 0 {
			return selection, fmt.Errorf("invalid -player-id %q: expected a nonnegative replay player ID", *replayID)
		}
		selection.playerID = known(int32(value), true)
	}
	if role != nil {
		value, err := strconv.Atoi(*role)
		if err != nil || value < 1 || value > 5 {
			return selection, fmt.Errorf("invalid -role %q: expected a role from 1 to 5", *role)
		}
		if !selection.requested() {
			return selection, fmt.Errorf("-role requires -steam-id or -player-id")
		}
		selection.role = &value
	}
	return selection, nil
}

func (selection playerSelection) requested() bool {
	return selection.steamID != nil || selection.playerID != nil
}

func (selection playerSelection) resolve(players []player) (*targetPlayer, error) {
	if !selection.requested() {
		return nil, nil
	}
	var target *targetPlayer
	for _, candidate := range players {
		if !sameKnown(selection.steamID, candidate.SteamID64) && !sameKnown(selection.playerID, candidate.ID) {
			continue
		}
		if target != nil {
			return nil, fmt.Errorf("player selection matches multiple replay participants")
		}
		target = &targetPlayer{ID: candidate.ID, SteamID64: candidate.SteamID64, Name: candidate.Name,
			Hero: candidate.Hero, HeroID: candidate.HeroID, Team: candidate.Team, Role: selection.role}
	}
	if target == nil {
		return nil, fmt.Errorf("selected player was not found in the replay roster")
	}
	return target, nil
}

func sameKnown[T comparable](first, second *T) bool {
	return first != nil && second != nil && *first == *second
}

func findRosterHero(players []player, hero string, team uint32) *player {
	if hero == "" {
		return nil
	}
	var found *player
	for i := range players {
		candidate := &players[i]
		if candidate.Hero != hero || (team != 0 && uint32(candidate.Team) != team) {
			continue
		}
		if found != nil {
			return nil
		}
		found = candidate
	}
	return found
}
