package main

import "testing"

func TestSelectPlayer(t *testing.T) {
	steamID := "76561198000000421"
	zero := int32(0)
	players := []player{{ID: &zero, SteamID64: &steamID, Hero: "npc_dota_hero_skeleton_king"}, {ID: known(int32(1), true)}}
	for _, test := range []struct{ steam, id *string }{{steam: &steamID}, {id: known("0", true)}} {
		selection, err := parseSelection(test.steam, test.id, known("3", true))
		if err != nil {
			t.Fatal(err)
		}
		target, err := selection.resolve(players)
		if err != nil || target == nil || !sameKnown(target.ID, &zero) || !sameKnown(target.SteamID64, &steamID) ||
			target.Role == nil || *target.Role != 3 || len(players) != 2 {
			t.Fatalf("unexpected target %#v: %v", target, err)
		}
	}
	selection, err := parseSelection(nil, known("0", true), nil)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := selection.resolve(players[1:]); err == nil {
		t.Fatal("accepted an unknown player")
	}
	if _, err := selection.resolve([]player{players[0], players[0]}); err == nil {
		t.Fatal("accepted an ambiguous player")
	}
	if target, err := (playerSelection{}).resolve(players); target != nil || err != nil {
		t.Fatalf("unexpected implicit selection: %v, %v", target, err)
	}
}

func TestInvalidPlayerSelection(t *testing.T) {
	for _, test := range []struct{ steam, id, role *string }{
		{steam: known("", true)}, {steam: known("0", true)}, {steam: known("18446744073709551616", true)},
		{id: known("-1", true)}, {id: known("2147483648", true)},
		{steam: known("76561198000000421", true), id: known("0", true)},
		{role: known("3", true)}, {id: known("0", true), role: known("0", true)}, {id: known("0", true), role: known("6", true)},
	} {
		if _, err := parseSelection(test.steam, test.id, test.role); err == nil {
			t.Errorf("accepted invalid selection: %#v", test)
		}
	}
}
