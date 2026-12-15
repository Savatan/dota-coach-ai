package main

import (
	"cmp"
	"fmt"
	"slices"
	"strconv"
	"strings"

	"github.com/dotabuff/manta"
	"github.com/dotabuff/manta/dota"
)

type matchData struct {
	SchemaVersion       int                 `json:"schema_version"`
	ContextVersion      int                 `json:"context_version"`
	GameMode            *int32              `json:"game_mode"`
	EndTime             *uint32             `json:"end_time_unix"`
	MatchID             uint64              `json:"match_id,string,omitempty"`
	GameBuild           uint32              `json:"game_build"`
	LastTick            uint32              `json:"last_tick"`
	Players             []player            `json:"players"`
	PlayerOrders        []playerOrder       `json:"player_orders"`
	HeroKills           []heroKill          `json:"hero_kills"`
	HeroDeaths          []heroDeath         `json:"hero_deaths"`
	HeroStates          []heroStateFrame    `json:"hero_states"`
	PatchVersion        *int32              `json:"patch_version"`
	TickIntervalSeconds *float64            `json:"tick_interval_seconds"`
	TargetPlayer        *targetPlayer       `json:"target_player"`
	CombatEvents        []combatEvent       `json:"combat_events"`
	ActionStateChanges  []actionStateChange `json:"action_state_changes"`
	ControlChanges      []controlChange     `json:"control_changes"`
	Modifiers           []modifierInterval  `json:"modifier_intervals"`
	Situations          []gameSituation     `json:"situations"`

	roster         []*dota.CGameInfo_CDotaGameInfo_CPlayerInfo
	playerResource *manta.Entity
	gameRules      *manta.Entity
	gameStart      *float32
	deathFrames    map[uint32]heroStateFrame
}

type player struct {
	ID        *int32  `json:"player_id,omitempty"`
	Name      string  `json:"name"`
	Hero      string  `json:"hero"`
	Team      int32   `json:"team"`
	SteamID64 *string `json:"steam_id64"`
	HeroID    *int32  `json:"hero_id"`
}

type heroKill struct {
	Tick           uint32   `json:"tick"`
	TimeSeconds    *float32 `json:"time_seconds,omitempty"`
	VictimPlayerID int32    `json:"victim_player_id"`
	KillerPlayerID int32    `json:"killer_player_id"`
}

type heroDeath struct {
	Tick               uint32   `json:"tick"`
	TimeSeconds        *float32 `json:"time_seconds,omitempty"`
	VictimHero         string   `json:"victim_hero"`
	VictimTeam         uint32   `json:"victim_team,omitempty"`
	AttackerUnit       string   `json:"attacker_unit,omitempty"`
	AttackerTeam       uint32   `json:"attacker_team,omitempty"`
	AttackerIsIllusion bool     `json:"attacker_is_illusion,omitempty"`
	Reincarnating      *bool    `json:"reincarnating,omitempty"`

	combatLogTime *float32
}

func collectMatchData(parser *manta.Parser) *matchData {
	match := &matchData{
		SchemaVersion:  2,
		ContextVersion: 3,
		PlayerOrders:   []playerOrder{},
		ControlChanges: []controlChange{},
		Modifiers:      []modifierInterval{},
		Players:        []player{},
		HeroKills:      []heroKill{},
		HeroDeaths:     []heroDeath{},
	}
	parser.Callbacks.OnCDemoFileHeader(func(message *dota.CDemoFileHeader) error {
		match.PatchVersion = known(message.GetPatchVersion(), message.GetPatchVersion() > 0)
		return nil
	})
	parser.Callbacks.OnCDemoFileInfo(func(message *dota.CDemoFileInfo) error {
		if info := message.GetGameInfo().GetDota(); info != nil {
			match.MatchID = info.GetMatchId()
			match.GameMode, match.EndTime = info.GameMode, info.EndTime
			match.roster = info.GetPlayerInfo()
		}
		return nil
	})
	parser.OnEntity(func(entity *manta.Entity, op manta.EntityOp) error {
		switch entity.GetClassName() {
		case "CDOTA_PlayerResource":
			match.playerResource = entity
		case "CDOTAGamerulesProxy":
			match.gameRules = entity
		}
		return nil
	})
	parser.Callbacks.OnCDOTAUserMsg_ChatEvent(func(message *dota.CDOTAUserMsg_ChatEvent) error {
		if message.GetType() == dota.DOTA_CHAT_MESSAGE_CHAT_MESSAGE_HERO_KILL &&
			message.Playerid_1 != nil && message.GetPlayerid_1() >= 0 &&
			message.Playerid_2 != nil && message.GetPlayerid_2() >= 0 {
			match.HeroKills = append(match.HeroKills, heroKill{
				Tick:           parser.Tick,
				TimeSeconds:    message.Time,
				VictimPlayerID: message.GetPlayerid_1(),
				KillerPlayerID: message.GetPlayerid_2(),
			})
		}
		return nil
	})
	parser.Callbacks.OnCMsgDOTACombatLogEntry(func(entry *dota.CMsgDOTACombatLogEntry) error {
		switch entry.GetType() {
		case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_GAME_STATE:
			if match.gameStart == nil && entry.GetValue() == uint32(dota.DOTA_GameState_DOTA_GAMERULES_STATE_GAME_IN_PROGRESS) {
				match.gameStart = entry.Timestamp
			}
		case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_DEATH:
			if !entry.GetIsTargetHero() || entry.GetIsTargetIllusion() {
				return nil
			}
			victim, _ := parser.LookupStringByIndex("CombatLogNames", int32(entry.GetTargetName()))
			attacker, _ := parser.LookupStringByIndex("CombatLogNames", int32(entry.GetAttackerName()))
			match.HeroDeaths = append(match.HeroDeaths, heroDeath{
				Tick:               parser.Tick,
				VictimHero:         victim,
				VictimTeam:         entry.GetTargetTeam(),
				AttackerUnit:       attacker,
				AttackerTeam:       entry.GetAttackerTeam(),
				AttackerIsIllusion: entry.GetIsAttackerIllusion(),
				combatLogTime:      entry.Timestamp,
			})
		}
		return nil
	})
	return match
}

func (match *matchData) finish(parser *manta.Parser) {
	match.GameBuild = parser.GameBuild
	match.LastTick = parser.Tick

	identities := readPlayerIdentities(match.playerResource)
	for _, entry := range match.roster {
		id := findPlayerID(identities, entry)
		var heroID *int32
		if id != nil && match.playerResource != nil {
			value, ok := match.playerResource.GetInt32(fmt.Sprintf("m_vecPlayerTeamData.%04d.m_nSelectedHeroID", *id))
			heroID = known(value, ok && value > 0)
		}
		match.Players = append(match.Players, player{
			ID:        id,
			Name:      entry.GetPlayerName(),
			Hero:      entry.GetHeroName(),
			Team:      entry.GetGameTeam(),
			SteamID64: known(strconv.FormatUint(entry.GetSteamid(), 10), entry.GetSteamid() != 0),
			HeroID:    heroID,
		})
	}

	if match.gameStart == nil && match.gameRules != nil {
		if start, ok := match.gameRules.GetFloat32("m_pGameRules.m_flGameStartTime"); ok && start > 0 {
			match.gameStart = &start
		}
	}
	if match.gameStart != nil {
		for i := range match.HeroDeaths {
			death := &match.HeroDeaths[i]
			if death.combatLogTime != nil {
				seconds := *death.combatLogTime - *match.gameStart
				death.TimeSeconds = &seconds
			}
		}
	}
}

type playerIdentity struct {
	id      int32
	team    int32
	name    string
	steamID uint64
}

func readPlayerIdentities(resource *manta.Entity) []playerIdentity {
	var identities []playerIdentity
	for _, slot := range readPlayerSlots(resource) {
		prefix := "m_vecPlayerData." + slot.index + "."
		name, _ := resource.GetString(prefix + "m_iszPlayerName")
		steamID, _ := resource.GetUint64(prefix + "m_iPlayerSteamID")
		identities = append(identities, playerIdentity{slot.id, slot.team, name, steamID})
	}
	return identities
}

type playerSlot struct {
	id    int32
	team  int32
	index string
}

func readPlayerSlots(resource *manta.Entity) []playerSlot {
	if resource == nil {
		return nil
	}
	const prefix = "m_vecPlayerData."
	const teamField = ".m_iPlayerTeam"
	var slots []playerSlot
	for field, value := range resource.Map() {
		index, hasPrefix := strings.CutPrefix(field, prefix)
		index, hasSuffix := strings.CutSuffix(index, teamField)
		team, hasTeam := value.(int32)
		if !hasPrefix || !hasSuffix || !hasTeam {
			continue
		}
		id, err := strconv.ParseInt(index, 10, 32)
		if err != nil {
			continue
		}
		slots = append(slots, playerSlot{id: int32(id), team: team, index: index})
	}
	slices.SortFunc(slots, func(a, b playerSlot) int { return cmp.Compare(a.id, b.id) })
	return slots
}

func findPlayerID(identities []playerIdentity, entry *dota.CGameInfo_CDotaGameInfo_CPlayerInfo) *int32 {
	var matchedID *int32
	ambiguousName := false
	for _, identity := range identities {
		if identity.team != entry.GetGameTeam() {
			continue
		}
		if identity.steamID != 0 && entry.GetSteamid() != 0 {
			if identity.steamID == entry.GetSteamid() {
				id := identity.id
				return &id
			}
			continue
		}
		if identity.name == "" || identity.name != entry.GetPlayerName() {
			continue
		}
		if matchedID != nil {
			ambiguousName = true
		}
		id := identity.id
		matchedID = &id
	}
	if ambiguousName {
		return nil
	}
	return matchedID
}
