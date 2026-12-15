package main

import (
	"github.com/dotabuff/manta"
	"github.com/dotabuff/manta/dota"
)

// Only the low seven bits are exported. No uint64 precision loss in JS.
// Interpret their meaning only on builds with a verified modifierstate layout.
type controlChange struct {
	Tick     uint32 `json:"tick"`
	PlayerID int32  `json:"player_id"`
	Mask     *uint8 `json:"mask"`
}

type modifierInterval struct {
	PlayerID int32   `json:"player_id"`
	Name     *string `json:"name"`
	Serial   int32   `json:"serial"`
	Start    uint32  `json:"start_tick"`
	End      *uint32 `json:"end_tick"`
}

type modifierKey struct {
	parent        uint32
	index, serial int32
}

type selectedField struct {
	pid  int32
	path string
}

type contextCollector struct {
	match    *matchData
	fields   []selectedField
	selected map[uint32]int32
	last     map[int32]*uint8
	pending  []*dota.CDOTAModifierBuffTableEntry
	orders   []*dota.CDOTAUserMsg_SpectatorPlayerUnitOrders
	open     map[modifierKey]int
}

func newContextCollector(p *manta.Parser, match *matchData) *contextCollector {
	c := &contextCollector{match: match, selected: make(map[uint32]int32),
		last: make(map[int32]*uint8), open: make(map[modifierKey]int)}
	p.OnModifierTableEntry(func(e *dota.CDOTAModifierBuffTableEntry) error {
		c.pending = append(c.pending, e)
		return nil
	})
	p.Callbacks.OnCDOTAUserMsg_SpectatorPlayerUnitOrders(func(e *dota.CDOTAUserMsg_SpectatorPlayerUnitOrders) error {
		c.orders = append(c.orders, e)
		return nil
	})
	return c
}

// Match full handles after packet entity updates. Never attach illusion modifiers
// by class name or by entity index alone. Read control every packet, not at 1 Hz.
func (c *contextCollector) observePacket(p *manta.Parser, active map[*manta.Entity]bool, refresh bool) {
	resource := c.match.playerResource
	if refresh && resource != nil {
		var fields []selectedField
		for _, s := range readPlayerSlots(resource) {
			if s.team == 2 || s.team == 3 {
				fields = append(fields, selectedField{s.id, "m_vecPlayerTeamData." + s.index + ".m_hSelectedHero"})
			}
		}
		for _, prev := range c.fields {
			found := false
			for _, f := range fields {
				if f.pid == prev.pid {
					found = true
					break
				}
			}
			if !found {
				c.record(p.Tick, prev.pid, 0, false)
			}
		}
		c.fields = fields
	}
	clear(c.selected)
	for _, field := range c.fields {
		pid := field.pid
		if resource == nil {
			c.record(p.Tick, pid, 0, false)
			continue
		}
		h, ok := resource.GetUint64(field.path)
		if !ok {
			c.record(p.Tick, pid, 0, false)
			continue
		}
		hero := p.FindEntityByHandle(h)
		if !active[hero] {
			c.record(p.Tick, pid, 0, false)
			continue
		}
		c.selected[uint32(h)] = pid
		raw, present := hero.GetUint64("m_nUnitState64")
		c.record(p.Tick, pid, uint8(raw&127), present)
	}
	for _, e := range c.pending {
		c.modifier(p.Tick, e, func(idx int32) (string, bool) { return p.LookupStringByIndex("ModifierNames", idx) })
	}
	clear(c.pending)
	for _, msg := range c.orders {
		c.recordOrder(p, msg)
	}
	clear(c.orders)
	c.orders = c.orders[:0]
	c.pending = c.pending[:0]
}

func (c *contextCollector) record(tick uint32, pid int32, mask uint8, ok bool) {
	prev := c.last[pid]
	if (!ok && prev == nil) || (ok && prev != nil && *prev == mask) {
		return
	}
	c.last[pid] = known(mask, ok)
	c.match.ControlChanges = append(c.match.ControlChanges, controlChange{tick, pid, c.last[pid]})
}

func (c *contextCollector) modifier(tick uint32, e *dota.CDOTAModifierBuffTableEntry, lookup func(int32) (string, bool)) {
	if e.EntryType == nil || e.Parent == nil || e.Index == nil || e.SerialNum == nil {
		return
	}
	key := modifierKey{*e.Parent, *e.Index, *e.SerialNum}
	at, exists := c.open[key]
	switch e.GetEntryType() {
	case dota.DOTA_MODIFIER_ENTRY_TYPE_DOTA_MODIFIER_ENTRY_TYPE_ACTIVE:
		pid, hero := c.selected[key.parent]
		if !hero || exists || e.ModifierClass == nil {
			return
		}
		name, ok := lookup(*e.ModifierClass)
		c.open[key] = len(c.match.Modifiers)
		c.match.Modifiers = append(c.match.Modifiers, modifierInterval{pid, known(name, ok && name != ""), key.serial, tick, nil})
	case dota.DOTA_MODIFIER_ENTRY_TYPE_DOTA_MODIFIER_ENTRY_TYPE_REMOVED:
		// Removal packets carry no class. Duration is not an authoritative end.
		if exists && tick >= c.match.Modifiers[at].Start {
			c.match.Modifiers[at].End = known(tick, true)
			delete(c.open, key)
		}
	}
}
