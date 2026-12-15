package main

import (
	"slices"
	"strings"

	"github.com/dotabuff/manta"
	"github.com/dotabuff/manta/dota"
)

// Server-observed orders, not keystrokes or evidence that a cast succeeded.
type playerOrder struct {
	Tick     uint32   `json:"tick"`
	PlayerID int32    `json:"player_id"`
	Order    string   `json:"order"`
	Sequence *int32   `json:"sequence,omitempty"`
	Queued   *bool    `json:"queued,omitempty"`
	Target   *int32   `json:"target_index,omitempty"`
	Action   string   `json:"entity_class,omitempty"`
	X        *float32 `json:"x,omitempty"`
	Y        *float32 `json:"y,omitempty"`
}

func (c *contextCollector) recordOrder(p *manta.Parser, msg *dota.CDOTAUserMsg_SpectatorPlayerUnitOrders) {
	if msg.Entindex == nil || msg.OrderType == nil {
		return
	}
	ctrl := p.FindEntity(msg.GetEntindex())
	if ctrl == nil || ctrl.GetClassName() != "CDOTAPlayerController" {
		return
	}
	owner, ok := ctrl.GetUint32("m_nPlayerID")
	if !ok {
		return
	}
	for handle, pid := range c.selected {
		hero := p.FindEntityByHandle(uint64(handle))
		if hero == nil || !slices.Contains(msg.Units, hero.GetIndex()) {
			continue
		}
		// Compare both raw wire values. Use the independent selected handle for the normalized ID.
		id, ok := hero.GetUint32("m_iPlayerID")
		if !ok || id != owner {
			continue
		}
		order := playerOrder{
			Tick: p.Tick, PlayerID: pid,
			Order:    strings.TrimPrefix(dota.DotaunitorderT(msg.GetOrderType()).String(), "DOTA_UNIT_ORDER_"),
			Sequence: msg.SequenceNumber, Queued: msg.Queue, Target: msg.TargetIndex,
		}
		if msg.Position != nil {
			order.X, order.Y = msg.Position.X, msg.Position.Y
		}
		if msg.AbilityId != nil && msg.GetAbilityId() > 0 && strings.HasPrefix(order.Order, "CAST_") {
			if action := p.FindEntity(msg.GetAbilityId()); action != nil {
				order.Action = action.GetClassName()
			}
		}
		c.match.PlayerOrders = append(c.match.PlayerOrders, order)
		return
	}
}
