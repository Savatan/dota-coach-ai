package main

import (
	"fmt"
	"reflect"
	"strings"

	"github.com/dotabuff/manta"
)

type actionStateChange struct {
	Tick     uint32       `json:"tick"`
	PlayerID int32        `json:"player_id"`
	Kind     string       `json:"kind"`
	Slot     int          `json:"slot"`
	State    *actionState `json:"state"`
}

type actionState struct {
	EntityIndex        int32    `json:"entity_index"`
	EntitySerial       int32    `json:"entity_serial"`
	EntityClass        string   `json:"entity_class"`
	Level              *int32   `json:"level"`
	ManaCost           *int32   `json:"mana_cost"`
	Hidden             *bool    `json:"hidden"`
	CooldownSeconds    *float32 `json:"cooldown_seconds"`
	CooldownLength     *float32 `json:"cooldown_length_seconds"`
	Charges            *int32   `json:"charges"`
	ChargeRestore      *float32 `json:"charge_restore_seconds"`
	Activated          *bool    `json:"activated"`
	InAbilityPhase     *bool    `json:"in_ability_phase"`
	FrozenCooldown     *bool    `json:"frozen_cooldown"`
	IndefiniteCooldown *bool    `json:"indefinite_cooldown"`
}

type actionSlot struct {
	kind  string
	index int
	field string
}

// Both lists exposed slots 0 through 24 in the observed Source 2 replays.
var actionSlots = func() []actionSlot {
	var slots []actionSlot
	for _, list := range []struct{ kind, field string }{{"ability", "m_vecAbilities"}, {"item", "m_hItems"}} {
		for i := range 25 {
			slots = append(slots, actionSlot{list.kind, i, fmt.Sprintf("%s.%04d", list.field, i)})
		}
	}
	return slots
}()

type playerActionSlot struct {
	playerID int32
	slot     actionSlot
}

type actionStateCollector struct {
	active   map[*manta.Entity]bool
	previous map[playerActionSlot]*actionState
	changes  []actionStateChange
}

func newActionStateCollector() *actionStateCollector {
	return &actionStateCollector{
		active: make(map[*manta.Entity]bool), previous: make(map[playerActionSlot]*actionState), changes: []actionStateChange{},
	}
}

func (actions *actionStateCollector) observe(entity *manta.Entity, op manta.EntityOp) {
	class := entity.GetClassName()
	if !strings.HasPrefix(class, "CDOTA_Ability") && !strings.HasPrefix(class, "CDOTA_Item") && class != "CDOTABaseAbility" {
		return
	}
	if op.Flag(manta.EntityOpLeft) || op.Flag(manta.EntityOpDeleted) {
		delete(actions.active, entity)
	} else if op.Flag(manta.EntityOpEntered) || op.Flag(manta.EntityOpUpdated) {
		actions.active[entity] = true
	}
}

func (actions *actionStateCollector) sample(parser *manta.Parser, playerID int32, hero *manta.Entity) {
	for _, slot := range actionSlots {
		var current *actionState
		if hero != nil {
			if handle, ok := hero.GetUint32(slot.field); ok {
				if entity := parser.FindEntityByHandle(uint64(handle)); actions.active[entity] {
					current = readActionState(entity, slot.kind)
				}
			}
		}
		actions.record(parser.Tick, playerID, slot, current)
	}
}

func (actions *actionStateCollector) record(tick uint32, playerID int32, slot actionSlot, current *actionState) {
	key := playerActionSlot{playerID, slot}
	if reflect.DeepEqual(actions.previous[key], current) {
		return
	}
	actions.changes = append(actions.changes, actionStateChange{tick, playerID, slot.kind, slot.index, current})
	if current == nil {
		delete(actions.previous, key)
	} else {
		actions.previous[key] = current
	}
}

func readActionState(entity *manta.Entity, kind string) *actionState {
	chargeField := "m_nAbilityCurrentCharges"
	if kind == "item" {
		chargeField = "m_iCurrentCharges"
	}
	charges, hasCharges := entity.GetInt32(chargeField)
	cost, hasCost := entity.GetInt32("m_iManaCost")
	return &actionState{
		EntityIndex: entity.GetIndex(), EntitySerial: entity.GetSerial(), EntityClass: entity.GetClassName(),
		Level:              known(entity.GetInt32("m_iLevel")),
		ManaCost:           known(cost, hasCost && cost >= 0),
		Hidden:             known(entity.GetBool("m_bHidden")),
		CooldownSeconds:    nonnegativeFloat(entity.GetFloat32("m_fCooldown")),
		CooldownLength:     nonnegativeFloat(entity.GetFloat32("m_flCooldownLength")),
		Charges:            known(charges, hasCharges && charges >= 0),
		ChargeRestore:      nonnegativeFloat(entity.GetFloat32("m_fAbilityChargeRestoreTimeRemaining")),
		Activated:          known(entity.GetBool("m_bActivated")),
		InAbilityPhase:     known(entity.GetBool("m_bInAbilityPhase")),
		FrozenCooldown:     known(entity.GetBool("m_bFrozenCooldown")),
		IndefiniteCooldown: known(entity.GetBool("m_bInIndefiniteCooldown")),
	}
}

func nonnegativeFloat(value float32, ok bool) *float32 {
	return finiteFloat(value, ok && value >= 0)
}
