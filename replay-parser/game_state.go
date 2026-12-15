package main

import (
	"math"
	"strings"

	"github.com/dotabuff/manta"
	"github.com/dotabuff/manta/dota"
)

type heroStateFrame struct {
	Tick              uint32      `json:"tick"`
	ReplayTimeSeconds float64     `json:"replay_time_seconds"`
	Heroes            []heroState `json:"heroes"`
}

type heroState struct {
	PlayerID      int32         `json:"player_id"`
	EntityIndex   *int32        `json:"entity_index"`
	Position      worldPosition `json:"position"`
	Health        *int32        `json:"health"`
	MaxHealth     *int32        `json:"max_health"`
	Mana          *float32      `json:"mana"`
	MaxMana       *float32      `json:"max_mana,omitempty"`
	Level         *int32        `json:"level"`
	LifeState     *string       `json:"life_state"`
	Reincarnating *bool         `json:"reincarnating"`
}

type worldPosition struct {
	X *float32 `json:"x"`
	Y *float32 `json:"y"`
	Z *float32 `json:"z"`
}

type heroStateCollector struct {
	match          *matchData
	activeHeroes   map[*manta.Entity]bool
	tickInterval   float64
	sampleEvery    uint32
	lastSampleTick uint32
	hasSample      bool
	nextDeath      int
	deathFlags     map[int]map[int32]bool
	actions        *actionStateCollector
	context        *contextCollector
}

func collectHeroStates(parser *manta.Parser, match *matchData) *heroStateCollector {
	states := &heroStateCollector{
		match:        match,
		activeHeroes: make(map[*manta.Entity]bool),
		deathFlags:   make(map[int]map[int32]bool),
		actions:      newActionStateCollector(),
		context:      newContextCollector(parser, match),
	}
	match.HeroStates = []heroStateFrame{}
	match.deathFrames = make(map[uint32]heroStateFrame)
	parser.Callbacks.OnCSVCMsg_ServerInfo(func(message *dota.CSVCMsg_ServerInfo) error {
		interval := float64(message.GetTickInterval())
		step := math.Round(1 / interval)
		if step >= 1 && step <= math.MaxUint32 {
			states.tickInterval = interval
			states.sampleEvery = uint32(step)
			match.TickIntervalSeconds = &interval
		}
		return nil
	})
	parser.OnEntity(func(entity *manta.Entity, op manta.EntityOp) error {
		states.actions.observe(entity, op)
		if op.Flag(manta.EntityOpLeft) || op.Flag(manta.EntityOpDeleted) {
			delete(states.activeHeroes, entity)
		} else if (op.Flag(manta.EntityOpEntered) || op.Flag(manta.EntityOpUpdated)) &&
			strings.HasPrefix(entity.GetClassName(), "CDOTA_Unit_Hero_") {
			states.activeHeroes[entity] = true
		}
		return nil
	})
	// These callbacks run after Manta has applied the packet's entity updates.
	parser.Callbacks.OnCDemoPacket(func(_ *dota.CDemoPacket) error {
		states.observePacket(parser)
		return nil
	})
	parser.Callbacks.OnCDemoFullPacket(func(_ *dota.CDemoFullPacket) error {
		states.observePacket(parser)
		return nil
	})
	return states
}

func (states *heroStateCollector) shouldSample(tick uint32) bool {
	return states.sampleEvery != 0 && (!states.hasSample ||
		(tick >= states.lastSampleTick && tick-states.lastSampleTick >= states.sampleEvery))
}

func (states *heroStateCollector) observePacket(parser *manta.Parser) {
	tick := parser.Tick
	sample := states.shouldSample(tick)
	states.context.observePacket(parser, states.activeHeroes, sample)
	deathEnd := len(states.match.HeroDeaths)
	deathAtTick := deathEnd > states.nextDeath && states.match.HeroDeaths[deathEnd-1].Tick == tick
	if !sample && deathEnd == states.nextDeath {
		return
	}

	resource := states.match.playerResource
	var heroes []heroState
	flags := make(map[int32]bool)
	for _, slot := range readPlayerSlots(resource) {
		if slot.team != 2 && slot.team != 3 {
			continue
		}
		handle, ok := resource.GetUint64("m_vecPlayerTeamData." + slot.index + ".m_hSelectedHero")
		var entity *manta.Entity
		if ok {
			entity = parser.FindEntityByHandle(handle)
			if !states.activeHeroes[entity] {
				entity = nil
			}
		}
		if sample || deathAtTick {
			heroes = append(heroes, readHeroState(slot.id, entity))
		}
		if sample {
			states.actions.sample(parser, slot.id, entity)
		}
		if deathEnd != states.nextDeath && entity != nil {
			if flag := readDeathFlag(entity); flag != nil {
				flags[slot.id] = *flag
			}
		}
	}
	seconds := math.Round(float64(tick)*states.tickInterval*1000) / 1000
	frame := heroStateFrame{tick, seconds, heroes}
	if sample && len(heroes) != 0 {
		states.match.HeroStates = append(states.match.HeroStates, frame)
		states.lastSampleTick, states.hasSample = tick, true
	}
	if deathAtTick && len(heroes) != 0 {
		states.match.deathFrames[tick] = frame
	}
	for i := states.nextDeath; i < deathEnd; i++ {
		if states.match.HeroDeaths[i].Tick == tick && len(flags) != 0 {
			states.deathFlags[i] = flags
		}
	}
	states.nextDeath = deathEnd
}

func (states *heroStateCollector) finish() {
	states.match.ActionStateChanges = states.actions.changes
	for i, flags := range states.deathFlags {
		death := &states.match.HeroDeaths[i]
		death.Reincarnating = matchDeathFlag(*death, states.match.Players, flags)
	}
}

func matchDeathFlag(death heroDeath, players []player, flags map[int32]bool) *bool {
	victim := findRosterHero(players, death.VictimHero, death.VictimTeam)
	if victim == nil || victim.ID == nil {
		return nil
	}
	flag, ok := flags[*victim.ID]
	return known(flag, ok)
}

func readDeathFlag(entity *manta.Entity) *bool {
	flag, knownFlag := entity.GetBool("m_bReincarnating")
	life, knownLife := entity.GetUint64("m_lifeState")
	// Only associate a false flag with an entity observed in a dying or dead state.
	return known(flag, knownFlag && (flag || (knownLife && (life == 1 || life == 2))))
}

func readHeroState(playerID int32, entity *manta.Entity) heroState {
	state := heroState{PlayerID: playerID}
	if entity == nil {
		return state
	}
	index := entity.GetIndex()
	state.EntityIndex = &index
	state.Position = worldPosition{
		X: readWorldAxis(entity, "X"),
		Y: readWorldAxis(entity, "Y"),
		Z: readWorldAxis(entity, "Z"),
	}
	state.Health = known(entity.GetInt32("m_iHealth"))
	state.MaxHealth = known(entity.GetInt32("m_iMaxHealth"))
	state.Mana = finiteFloat(entity.GetFloat32("m_flMana"))
	state.MaxMana = nonnegativeFloat(entity.GetFloat32("m_flMaxMana"))
	state.Level = known(entity.GetInt32("m_iCurrentLevel"))
	state.Reincarnating = known(entity.GetBool("m_bReincarnating"))
	state.LifeState = heroLifeState(known(entity.GetUint64("m_lifeState")), state.Reincarnating)
	return state
}

func readWorldAxis(entity *manta.Entity, axis string) *float32 {
	cell, hasCell := entity.GetUint64("CBodyComponent.m_cell" + axis)
	offset := finiteFloat(entity.GetFloat32("CBodyComponent.m_vec" + axis))
	if !hasCell || offset == nil {
		return nil
	}
	return known(worldCoordinate(cell, *offset), true)
}

func worldCoordinate(cell uint64, offset float32) float32 {
	// Source 2 cells are 128 world units wide and their origin is biased by 16384.
	return float32(cell)*128 + offset - 16384
}

func heroLifeState(raw *uint64, reincarnating *bool) *string {
	if reincarnating != nil && *reincarnating {
		return known("reincarnating", true)
	}
	if raw != nil {
		switch *raw {
		case 0:
			return known("alive", true)
		case 1:
			return known("dying", true)
		case 2:
			return known("dead", true)
		}
	}
	return nil
}

func known[T any](value T, ok bool) *T {
	if !ok {
		return nil
	}
	return &value
}

func finiteFloat(value float32, ok bool) *float32 {
	return known(value, ok && !math.IsNaN(float64(value)) && !math.IsInf(float64(value), 0))
}
