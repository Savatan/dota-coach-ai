package main

import (
	"bytes"
	"encoding/binary"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"testing"
	"unicode/utf8"

	"github.com/dotabuff/manta/dota"
	"google.golang.org/protobuf/proto"
)

func TestReplayJSON(t *testing.T) {
	replay := writeTestReplay(t)
	var stdout, stderr bytes.Buffer
	if err := run([]string{"-json", replay}, &stdout, &stderr); err != nil {
		t.Fatal(err)
	}
	var match matchData
	if err := json.Unmarshal(stdout.Bytes(), &match); err != nil {
		t.Fatal(err)
	}
	if match.MatchID != 123 || match.LastTick != 150 || len(match.Players) != 1 ||
		match.Players[0].Name != "Игрок" || match.Players[0].Hero != "npc_dota_hero_skeleton_king" {
		t.Fatalf("unexpected metadata: %#v", match)
	}
	if len(match.HeroKills) != 1 || match.HeroKills[0].KillerPlayerID != 0 ||
		match.HeroKills[0].VictimPlayerID != 1 || match.HeroKills[0].Tick != 25 ||
		match.HeroKills[0].TimeSeconds == nil || *match.HeroKills[0].TimeSeconds != -2.5 {
		t.Fatalf("unexpected credited kills: %#v", match.HeroKills)
	}
	if len(match.HeroDeaths) != 2 || match.HeroDeaths[0].Tick != 25 ||
		match.HeroDeaths[0].TimeSeconds == nil || *match.HeroDeaths[0].TimeSeconds != -2.5 ||
		match.HeroDeaths[1].Tick != 100 || match.HeroDeaths[1].TimeSeconds == nil ||
		*match.HeroDeaths[1].TimeSeconds != 0 || match.HeroDeaths[1].Reincarnating != nil {
		t.Fatalf("unexpected combat deaths: %#v", match.HeroDeaths)
	}
	if match.HeroStates == nil || len(match.HeroStates) != 0 || !bytes.Contains(stderr.Bytes(), []byte("Parsing completed successfully!")) {
		t.Fatalf("expected an empty state array and status output, got %v and %q", match.HeroStates, stderr.String())
	}
}

func TestReplayOutputFile(t *testing.T) {
	replay := writeTestReplay(t)
	output := filepath.Join(t.TempDir(), "матч.json")
	if err := os.WriteFile(output, []byte("old content"), 0600); err != nil {
		t.Fatal(err)
	}
	var stdout bytes.Buffer
	if err := run([]string{"-output", output, replay}, &stdout, io.Discard); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(output)
	if err != nil {
		t.Fatal(err)
	}
	if stdout.Len() != 0 || !utf8.Valid(data) || !json.Valid(data) || !bytes.Contains(data, []byte("Игрок")) {
		t.Fatalf("expected a UTF-8 JSON file and empty standard output, got %q and %q", data, stdout.String())
	}
	if err := run([]string{"-output", replay, replay}, io.Discard, io.Discard); err == nil {
		t.Fatal("expected rejection when the output is the input replay")
	}
	bad := filepath.Join(t.TempDir(), "bad.dem")
	if err := os.WriteFile(bad, []byte("invalid file"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := run([]string{"-output", output, bad}, io.Discard, io.Discard); err == nil {
		t.Fatal("expected invalid replay to fail")
	}
	kept, err := os.ReadFile(output)
	if err != nil || !bytes.Equal(kept, data) {
		t.Fatalf("failed parse changed existing output: %v", err)
	}
}

func TestReplaySummary(t *testing.T) {
	var stdout, stderr bytes.Buffer
	if err := run([]string{writeTestReplay(t)}, &stdout, &stderr); err != nil {
		t.Fatal(err)
	}
	if stderr.Len() != 0 || !bytes.Contains(stdout.Bytes(), []byte("Last tick: 150")) {
		t.Fatalf("unexpected summary output: %q, %q", stdout.String(), stderr.String())
	}
}

func writeTestReplay(t *testing.T) string {
	t.Helper()
	data := append([]byte("PBDEMS2\x00"), make([]byte, 8)...)
	appendOuter := func(kind dota.EDemoCommands, tick uint64, message proto.Message) {
		body := marshalTestProto(t, message)
		data = binary.AppendUvarint(data, uint64(kind))
		data = binary.AppendUvarint(data, tick)
		data = binary.AppendUvarint(data, uint64(len(body)))
		data = append(data, body...)
	}
	chat := &dota.CDOTAUserMsg_ChatEvent{
		Type:       dota.DOTA_CHAT_MESSAGE_CHAT_MESSAGE_HERO_KILL.Enum(),
		Playerid_1: proto.Int32(1), Playerid_2: proto.Int32(0), Time: proto.Float32(-2.5),
	}
	death := &dota.CMsgDOTACombatLogEntry{
		Type:         dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_DEATH.Enum(),
		IsTargetHero: proto.Bool(true), Timestamp: proto.Float32(7.5),
	}
	appendOuter(dota.EDemoCommands_DEM_Packet, 25, &dota.CDemoPacket{
		Data: testPacket(t, dota.EDotaUserMessages_DOTA_UM_ChatEvent, chat),
	})
	appendOuter(dota.EDemoCommands_DEM_Packet, 25, &dota.CDemoPacket{
		Data: testPacket(t, dota.EDotaUserMessages_DOTA_UM_CombatLogDataHLTV, death),
	})
	death.IsTargetIllusion = proto.Bool(true)
	appendOuter(dota.EDemoCommands_DEM_Packet, 50, &dota.CDemoPacket{
		Data: testPacket(t, dota.EDotaUserMessages_DOTA_UM_CombatLogDataHLTV, death),
	})
	start := &dota.CMsgDOTACombatLogEntry{
		Type:  dota.DOTA_COMBATLOG_TYPES_DOTA_COMBATLOG_GAME_STATE.Enum(),
		Value: proto.Uint32(uint32(dota.DOTA_GameState_DOTA_GAMERULES_STATE_GAME_IN_PROGRESS)), Timestamp: proto.Float32(10),
	}
	appendOuter(dota.EDemoCommands_DEM_Packet, 100, &dota.CDemoPacket{
		Data: testPacket(t, dota.EDotaUserMessages_DOTA_UM_CombatLogDataHLTV, start),
	})
	death.IsTargetIllusion = proto.Bool(false)
	death.Timestamp = proto.Float32(10)
	appendOuter(dota.EDemoCommands_DEM_Packet, 100, &dota.CDemoPacket{
		Data: testPacket(t, dota.EDotaUserMessages_DOTA_UM_CombatLogDataHLTV, death),
	})
	appendOuter(dota.EDemoCommands_DEM_FileInfo, 150, &dota.CDemoFileInfo{
		GameInfo: &dota.CGameInfo{Dota: &dota.CGameInfo_CDotaGameInfo{
			MatchId: proto.Uint64(123),
			PlayerInfo: []*dota.CGameInfo_CDotaGameInfo_CPlayerInfo{{
				PlayerName: proto.String("Игрок"), HeroName: proto.String("npc_dota_hero_skeleton_king"), GameTeam: proto.Int32(2),
				Steamid: proto.Uint64(76561198000000421),
			}},
		}},
	})
	appendOuter(dota.EDemoCommands_DEM_Stop, 150, &dota.CDemoStop{})
	path := filepath.Join(t.TempDir(), "sample.dem")
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestReplaySteamSelection(t *testing.T) {
	var output bytes.Buffer
	if err := run([]string{"-steam-id", "76561198000000421", "-role", "3", writeTestReplay(t)}, &output, io.Discard); err != nil {
		t.Fatal(err)
	}
	var match matchData
	if err := json.Unmarshal(output.Bytes(), &match); err != nil {
		t.Fatal(err)
	}
	if match.SchemaVersion != 2 || match.TargetPlayer == nil || match.TargetPlayer.ID != nil ||
		!sameKnown(match.TargetPlayer.SteamID64, proto.String("76561198000000421")) ||
		match.TargetPlayer.Role == nil || *match.TargetPlayer.Role != 3 || len(match.Players) != 1 ||
		!bytes.Contains(output.Bytes(), []byte(`"player_id": null`)) {
		t.Fatalf("unexpected selected player: %#v", match.TargetPlayer)
	}
}

func marshalTestProto(t *testing.T, message proto.Message) []byte {
	t.Helper()
	body, err := proto.Marshal(message)
	if err != nil {
		t.Fatal(err)
	}
	return body
}

func testPacket(t *testing.T, kind dota.EDotaUserMessages, message proto.Message) []byte {
	t.Helper()
	if kind < 256 || kind >= 4096 {
		t.Fatalf("fixture expects a 14-bit UBitVar message ID, got %d", kind)
	}
	body := marshalTestProto(t, message)
	payload := append(binary.AppendUvarint(nil, uint64(len(body))), body...)
	// 14-bit type followed by the protobuf size and body, starting at bit 14.
	header := uint16(0x20 | (kind & 15) | ((kind >> 4) << 6))
	data := []byte{byte(header), byte(header >> 8)}
	for _, value := range payload {
		data[len(data)-1] |= value << 6
		data = append(data, value>>2)
	}
	return data
}
