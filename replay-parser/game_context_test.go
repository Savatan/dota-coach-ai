package main

import (
	"strings"
	"testing"

	"github.com/dotabuff/manta/dota"
)

func TestStateTransitionsRetainZeroAndLoss(t *testing.T) {
	match := new(matchData)
	c := &contextCollector{match: match, last: map[int32]*uint8{}}
	c.record(10, 0, 0, true)
	c.record(11, 0, 0, true)
	c.record(12, 0, 40, true)
	c.record(13, 0, 0, false)
	c.record(14, 0, 0, true)
	a := match.ControlChanges
	if len(a) != 4 || *a[0].Mask != 0 || a[1].Tick != 12 || *a[1].Mask != 40 || a[2].Mask != nil || *a[3].Mask != 0 {
		t.Fatalf("unexpected control timeline %#v", a)
	}
}

func TestModifierIdentityAndOpenEnd(t *testing.T) {
	match := new(matchData)
	c := &contextCollector{match: match, selected: map[uint32]int32{123: 0}, open: make(map[modifierKey]int)}
	lookup := func(index int32) (string, bool) { return "modifier_stunned", index == 1 }
	active := dota.DOTA_MODIFIER_ENTRY_TYPE_DOTA_MODIFIER_ENTRY_TYPE_ACTIVE
	removed := dota.DOTA_MODIFIER_ENTRY_TYPE_DOTA_MODIFIER_ENTRY_TYPE_REMOVED
	add := func(tick, parent uint32, serial, idx int32, kind dota.DOTA_MODIFIER_ENTRY_TYPE) {
		c.modifier(tick, &dota.CDOTAModifierBuffTableEntry{Parent: &parent, Index: known(int32(2), true),
			SerialNum: &serial, ModifierClass: known(idx, kind == active), EntryType: &kind, Duration: known(float32(1), true)}, lookup)
	}
	add(5, 999, 1, 1, active)
	add(7, 123, 1, 1, active)
	add(8, 123, 1, 1, active)
	add(9, 123, 2, 1, active)
	add(10, 123, 3, 7, active)
	add(11, 999, 1, 1, removed)
	add(12, 123, 2, 0, removed)
	add(13, 123, 1, 0, removed)
	add(14, 123, 1, 0, removed)
	m := match.Modifiers
	if len(m) != 3 || m[0].Start != 7 || *m[0].End != 13 || *m[1].End != 12 || m[2].Name != nil || m[2].End != nil {
		t.Fatalf("modifier identity, refresh or unknown end lost: %#v", m)
	}
}

func assertContextExport(t *testing.T, m *matchData) {
	t.Helper()
	if m.ContextVersion != 3 || len(m.Modifiers) == 0 || len(m.ControlChanges) == 0 || len(m.PlayerOrders) == 0 {
		t.Fatal("missing extended context")
	}
	mana, cost, closed, visible := false, false, false, false
	var movement, attack, spell, item bool
	if m.GameMode == nil || m.EndTime == nil {
		t.Fatal("missing demo metadata")
	}
	for _, o := range m.PlayerOrders {
		if o.Tick > m.LastTick || o.PlayerID < 0 || strings.Contains(o.Action, "Courier") {
			t.Fatalf("unexpected owner or tick: %+v", o)
		}
		movement = movement || o.Order == "MOVE_TO_POSITION" && o.X != nil && o.Y != nil
		attack = attack || o.Order == "ATTACK_TARGET" && o.Target != nil
		spell = spell || strings.HasPrefix(o.Action, "CDOTA_Ability_")
		item = item || strings.HasPrefix(o.Action, "CDOTA_Item_")
	}
	if !movement || !attack || !spell || !item {
		t.Fatalf("missing order type: movement=%v attack=%v spell=%v item=%v", movement, attack, spell, item)
	}
	for _, f := range m.HeroStates {
		for _, h := range f.Heroes {
			if h.MaxMana != nil && *h.MaxMana > 0 {
				mana = true
			}
		}
	}
	for _, change := range m.ActionStateChanges {
		if a := change.State; change.Kind == "ability" && a != nil && a.ManaCost != nil && *a.ManaCost > 0 {
			cost = true
		}
	}
	for _, e := range m.CombatEvents {
		if e.VisibleDire != nil || e.VisibleRadiant != nil {
			visible = true
		}
	}
	for _, v := range m.Modifiers {
		if v.End != nil && *v.End < v.Start {
			t.Fatal("negative duration")
		}
		if v.Name != nil && *v.Name == "modifier_stunned" && v.End != nil && *v.End > v.Start {
			closed = true
		}
	}
	if !(mana && cost && closed && visible) {
		t.Fatalf("missing mana=%v cost=%v paired stun=%v visibility=%v", mana, cost, closed, visible)
	}
}
