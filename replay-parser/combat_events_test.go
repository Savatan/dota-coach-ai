package main

import (
	"testing"

	"github.com/dotabuff/manta/dota"
	"google.golang.org/protobuf/proto"
)

func TestCombatEventDecoding(t *testing.T) {
	names := map[uint32]string{0: "dota_unknown", 1: "npc_dota_hero_skeleton_king", 2: "npc_dota_hero_lion", 3: "item_magic_stick", 4: "npc_dota_creep"}
	lookup := func(index uint32) (string, bool) { name, ok := names[index]; return name, ok }
	damage := decodeCombatEvent(40, &dota.CMsgDOTACombatLogEntry{
		Type:         dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_DAMAGE.Enum(),
		AttackerName: proto.Uint32(1), DamageSourceName: proto.Uint32(4), TargetName: proto.Uint32(2),
		Value: proto.Uint32(0), TargetTeam: proto.Uint32(3), Health: proto.Int32(12), Timestamp: proto.Float32(8),
	}, lookup)
	purchase := decodeCombatEvent(42, &dota.CMsgDOTACombatLogEntry{
		Type: dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_PURCHASE.Enum(), TargetName: proto.Uint32(2), Value: proto.Uint32(3),
	}, lookup)
	if damage == nil || purchase == nil {
		t.Fatal("expected damage and purchase events")
	}
	match := matchData{gameStart: proto.Float32(10), CombatEvents: []combatEvent{*purchase, *damage}, Players: []player{
		{ID: proto.Int32(0), Hero: names[1], Team: 2}, {ID: proto.Int32(1), Hero: names[2], Team: 3},
	}}
	match.finishCombatEvents()
	got, bought := match.CombatEvents[0], match.CombatEvents[1]
	if got.Kind != "damage" || got.Tick != 40 || !sameKnown(got.TimeSeconds, proto.Float32(-2)) ||
		!sameKnown(got.DamageAmount, proto.Uint32(0)) || !sameKnown(got.DamageSource, proto.String(names[4])) ||
		!sameKnown(got.Source.PlayerID, proto.Int32(0)) || !sameKnown(got.Target.PlayerID, proto.Int32(1)) || got.Name != nil {
		t.Fatalf("unexpected damage: %#v", got)
	}
	if bought.Kind != "item_purchase" || !sameKnown(bought.Name, proto.String("item_magic_stick")) ||
		bought.Target != nil || !sameKnown(bought.Source.PlayerID, proto.Int32(1)) || bought.TimeSeconds != nil {
		t.Fatalf("unexpected purchase: %#v", bought)
	}
	if decodeCombatEvent(1, &dota.CMsgDOTACombatLogEntry{}, lookup) != nil || logName(proto.Uint32(0), lookup) != nil {
		t.Fatal("missing kinds and the unknown name sentinel must not become real events or names")
	}
	actor := &combatActor{Unit: proto.String(names[1]), Illusion: proto.Bool(true)}
	resolveCombatActor(actor, match.Players)
	if actor.PlayerID != nil {
		t.Fatal("assigned the real hero's player ID to an illusion")
	}
}

func TestActionChangesPreserveObservedZeroAndLoss(t *testing.T) {
	collector := newActionStateCollector()
	slot := actionSlot{kind: "ability", index: 1}
	collector.record(1, 0, slot, nil)
	collector.record(2, 0, slot, &actionState{CooldownSeconds: proto.Float32(0)})
	collector.record(3, 0, slot, &actionState{CooldownSeconds: proto.Float32(0)})
	collector.record(4, 0, slot, &actionState{CooldownSeconds: proto.Float32(5)})
	collector.record(5, 0, slot, nil)
	collector.record(6, 0, slot, nil)
	if len(collector.changes) != 3 || collector.changes[0].Tick != 2 || collector.changes[1].Tick != 4 ||
		collector.changes[2].Tick != 5 || collector.changes[2].State != nil {
		t.Fatalf("unexpected delta stream: %#v", collector.changes)
	}
}
