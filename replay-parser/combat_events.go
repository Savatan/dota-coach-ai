package main

import (
	"cmp"
	"slices"

	"github.com/dotabuff/manta"
	"github.com/dotabuff/manta/dota"
)

type combatEvent struct {
	Tick           uint32       `json:"tick"`
	TimeSeconds    *float32     `json:"time_seconds"`
	Kind           string       `json:"kind"`
	Source         *combatActor `json:"source"`
	Target         *combatActor `json:"target"`
	Name           *string      `json:"name"`
	DamageSource   *string      `json:"damage_source"`
	DamageAmount   *uint32      `json:"damage_amount"`
	TargetHealth   *int32       `json:"target_health"`
	AbilityLevel   *uint32      `json:"ability_level"`
	ToggleOn       *bool        `json:"toggle_on"`
	ToggleOff      *bool        `json:"toggle_off"`
	VisibleRadiant *bool        `json:"visible_radiant,omitempty"`
	VisibleDire    *bool        `json:"visible_dire,omitempty"`
	combatLogTime  *float32
}

type combatActor struct {
	Unit     *string `json:"unit"`
	Team     *uint32 `json:"team"`
	PlayerID *int32  `json:"player_id"`
	IsHero   *bool   `json:"is_hero"`
	Illusion *bool   `json:"is_illusion"`
}

func collectCombatEvents(parser *manta.Parser, match *matchData) {
	match.CombatEvents = []combatEvent{}
	lookup := func(index uint32) (string, bool) {
		return parser.LookupStringByIndex("CombatLogNames", int32(index))
	}
	parser.Callbacks.OnCMsgDOTACombatLogEntry(func(entry *dota.CMsgDOTACombatLogEntry) error {
		if event := decodeCombatEvent(parser.Tick, entry, lookup); event != nil {
			match.CombatEvents = append(match.CombatEvents, *event)
		}
		return nil
	})
	parser.Callbacks.OnCDOTAUserMsg_ChatEvent(func(message *dota.CDOTAUserMsg_ChatEvent) error {
		if message.GetType() == dota.DOTA_CHAT_MESSAGE_CHAT_MESSAGE_BUYBACK && message.Playerid_1 != nil && message.GetPlayerid_1() >= 0 {
			match.CombatEvents = append(match.CombatEvents, combatEvent{
				Tick: parser.Tick, TimeSeconds: message.Time, Kind: "buyback",
				Source: &combatActor{PlayerID: message.Playerid_1},
			})
		}
		return nil
	})
}

func decodeCombatEvent(tick uint32, entry *dota.CMsgDOTACombatLogEntry, lookup func(uint32) (string, bool)) *combatEvent {
	if entry.Type == nil {
		return nil
	}
	event := combatEvent{Tick: tick, combatLogTime: entry.Timestamp,
		VisibleRadiant: entry.IsVisibleRadiant, VisibleDire: entry.IsVisibleDire}
	switch entry.GetType() {
	case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_DAMAGE:
		event.Kind = "damage"
		event.DamageSource = logName(entry.DamageSourceName, lookup)
		event.DamageAmount, event.TargetHealth = entry.Value, entry.Health
	case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_ABILITY:
		event.Kind = "ability_cast"
		event.AbilityLevel, event.ToggleOn, event.ToggleOff = entry.AbilityLevel, entry.IsAbilityToggleOn, entry.IsAbilityToggleOff
	case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_ABILITY_TRIGGER:
		event.Kind = "ability_trigger"
	case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_ITEM:
		event.Kind = "item_use"
	case dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_PURCHASE:
		event.Kind = "item_purchase"
	default:
		return nil
	}
	event.Name = logName(entry.InflictorName, lookup)
	event.Source = newCombatActor(logName(entry.AttackerName, lookup), entry.AttackerTeam, entry.IsAttackerHero, entry.IsAttackerIllusion)
	event.Target = newCombatActor(logName(entry.TargetName, lookup), entry.TargetTeam, entry.IsTargetHero, entry.IsTargetIllusion)
	if event.Kind == "item_purchase" {
		// A purchase stores the CombatLogNames index in Value and the buyer in TargetName.
		event.Name = logName(entry.Value, lookup)
		event.Source, event.Target = event.Target, nil
	}
	return &event
}

func logName(index *uint32, lookup func(uint32) (string, bool)) *string {
	if index == nil {
		return nil
	}
	name, ok := lookup(*index)
	return known(name, ok && name != "" && name != "dota_unknown")
}

func newCombatActor(unit *string, team *uint32, hero, illusion *bool) *combatActor {
	if unit == nil && team == nil && hero == nil && illusion == nil {
		return nil
	}
	return &combatActor{Unit: unit, Team: team, IsHero: hero, Illusion: illusion}
}

func (match *matchData) finishCombatEvents() {
	for i := range match.CombatEvents {
		event := &match.CombatEvents[i]
		if event.combatLogTime != nil && match.gameStart != nil {
			event.TimeSeconds = finiteFloat(*event.combatLogTime-*match.gameStart, true)
		}
		resolveCombatActor(event.Source, match.Players)
		resolveCombatActor(event.Target, match.Players)
	}
	slices.SortStableFunc(match.CombatEvents, func(a, b combatEvent) int { return cmp.Compare(a.Tick, b.Tick) })
}

func resolveCombatActor(actor *combatActor, players []player) {
	if actor == nil || actor.Unit == nil || actor.PlayerID != nil ||
		(actor.Illusion != nil && *actor.Illusion) || (actor.IsHero != nil && !*actor.IsHero) {
		return
	}
	team := uint32(0)
	if actor.Team != nil {
		team = *actor.Team
	}
	if matched := findRosterHero(players, *actor.Unit, team); matched != nil {
		actor.PlayerID = matched.ID
	}
}
