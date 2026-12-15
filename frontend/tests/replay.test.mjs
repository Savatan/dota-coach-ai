import assert from 'node:assert/strict';
import { test } from 'node:test';
import { actionName, frameAt, healthUpdate, interpolate, lessonWindow, observedCount, playbackStop, repeatBounds } from '../src/replay.ts';
import { reverseTransition, transitionKind } from '../src/navigation.ts';
import { heroAccent } from '../src/heroAccent.ts';

test('hero accents follow the selected hero, including replay aliases', () => {
  const heroes = ['storm_spirit', 'axe', 'monkey_king', 'rubick', 'skeleton_king', 'spectre'];
  const colors = heroes.map(name => heroAccent('npc_dota_hero_' + name));
  assert.equal(new Set(colors).size, heroes.length);
  assert.equal(heroAccent('npc_dota_hero_nevermore'), heroAccent('shadow_fiend'));
  assert.equal(heroAccent('npc_dota_hero_skeleton_king'), heroAccent('wraith_king'));
  assert.equal(heroAccent('hero_new'), heroAccent('npc_dota_hero_hero_new'));
  for (const name of [null, '', 'new_hero', 'invalid; color: red']) {
    assert.match(heroAccent(name), /^#[a-f0-9]{6}$/);
  }
});

const clip = {
  start_tick: 100, end_tick: 400,
  sync_points: [{ tick: 100, video_seconds: 1 }, { tick: 200, video_seconds: 3 }, { tick: 400, video_seconds: 13 }],
};

test('only same-origin navigation between existing pages opts into page transitions', () => {
  const home = new URL('http://127.0.0.1:8000/');
  const upload = new URL('/upload', home);
  assert.equal(transitionKind(home, upload), 'ink');
  assert.equal(transitionKind(upload, new URL('/inspector?match=42#inspector', home)), 'quick');
  assert.equal(transitionKind(home, new URL('/inspector', home)), 'ink');
  assert.equal(transitionKind(new URL('/inspector', home), home), 'ink');
  assert.equal(transitionKind(new URL('/inspector', home), upload), 'quick');
  assert.equal(transitionKind(upload, home), 'ink');
  assert.equal(transitionKind(home, new URL('/#analysis', home)), null);
  assert.equal(transitionKind(home, new URL('https://elsewhere.test/upload')), null);
  assert.equal(transitionKind(home, new URL('/api/matches', home)), null);
});

test('return journeys use the opposite edge regardless of the replay URL', () => {
  const pages = ['/', '/upload/', '/inspector?match=42#inspector'].map(path => new URL(path, 'https://example.test'));
  for (const [from, source] of pages.entries()) {
    for (const [to, target] of pages.entries()) {
      assert.equal(reverseTransition(source, target), from > to);
    }
  }
  assert.equal(transitionKind(pages[2], new URL('#archive', pages[2])), null);
});

test('decision samples seek by demo tick and never extrapolate outside the original clip', () => {
  for (const tick of [100, 150, 200, 320, 400]) {
    const seconds = interpolate(clip.sync_points, tick, 'tick', 'video_seconds');
    assert.equal(interpolate(clip.sync_points, seconds, 'video_seconds', 'tick'), tick);
  }
  assert.equal(interpolate(clip.sync_points, 99, 'tick', 'video_seconds'), null);
  assert.equal(interpolate(clip.sync_points, 401, 'tick', 'video_seconds'), null);
});

test('repeat uses both anchors and the overlapping calibrated part of an episode', () => {
  assert.deepEqual(repeatBounds(clip, 80, 300, 20), { start: 1, end: 8 });
  assert.deepEqual(repeatBounds(clip, 250, 450, 12), { start: 5.5, end: 12 });
  assert.equal(interpolate(clip.sync_points, 8, 'video_seconds', 'tick'), 300);
});

test('repeat requires a playable interval confirmed by the video and the replay', () => {
  assert.equal(repeatBounds(clip, 240, 260, null), null);
  assert.equal(repeatBounds(clip, 240, 260, 2), null);
  assert.equal(repeatBounds(clip, 100, 100, 20), null);
  assert.equal(repeatBounds(clip, 401, 500, 20), null);
  assert.equal(interpolate(clip.sync_points, 14, 'video_seconds', 'tick'), null);
});

test('engine class names are readable without the repeated hero name', () => {
  assert.equal(actionName('CDOTA_Ability_SkeletonKing_HellfireBlast', 'npc_dota_hero_skeleton_king'), 'Hellfire Blast');
  assert.equal(actionName('CDOTA_Item_PhaseBoots', 'npc_dota_hero_skeleton_king'), 'Phase Boots');
  assert.equal(actionName(null, null), '—');
});

test('lesson maps both ways with unequal segment speeds and a nonzero video offset', () => {
  const episode = { video: clip, start_tick: 150, tick: 200, end_tick: 300, game_time_seconds: 900 };
  assert.deepEqual(lessonWindow(episode, 12), { start: 2, checkpoint: 3, end: 8, partial: false });
  assert.equal(interpolate(clip.sync_points, 2, 'video_seconds', 'tick'), 150);
  assert.equal(interpolate(clip.sync_points, 0, 'video_seconds', 'tick'), null);
  assert.equal(lessonWindow({ ...episode, video: null }, 12), null);
  assert.equal(lessonWindow({ ...episode, start_tick: null }, 12), null);
  assert.equal(lessonWindow(episode, 2.99), null);
  assert.deepEqual(lessonWindow({ ...episode, start_tick: 0 }, 7), { start: 1, checkpoint: 3, end: 7, partial: true });
});

test('pause once on crossing, resume through the aftermath, then stop or replay', () => {
  const lesson = { start: 1, checkpoint: 16, end: 21 };
  assert.equal(playbackStop(lesson, 1, 15.999), null);
  assert.equal(playbackStop(lesson, 15.99, 16), 16);
  assert.equal(playbackStop(lesson, 15.99, 21.3), 16);
  assert.equal(playbackStop(lesson, 16, 16.03), null);
  assert.equal(playbackStop(lesson, 16, 21.1), 21);
  assert.equal(playbackStop(lesson, 21, 1), null);
  assert.equal(playbackStop(lesson, 1, 16.25), 16);
});

test('scrubbing never exposes a future snapshot or event, including equal-tick events', () => {
  const episode = { initial_frame: { tick: 90 }, frames: [{ tick: 110 }, { tick: 200 }] };
  assert.equal(frameAt(episode, 89, 1 / 30), null);
  assert.equal(frameAt(episode, 100, 1 / 30).tick, 90);
  assert.equal(frameAt(episode, 110, null).tick, 110);
  assert.equal(frameAt(episode, 170, 1 / 30).tick, 110);
  assert.equal(frameAt(episode, 171, 1 / 30), null);
  const events = [110, 125, 125, 126].map(tick => ({ tick }));
  assert.deepEqual([109, 110, 125, 126, 124].map(t => observedCount(events, t)), [0, 1, 3, 4, 1]);
});

test('health uses the latest observed hit on the actual hero between snapshots', () => {
  const frame = { tick: 18272, hero: { health: 67 } };
  const target = { player_id: 9, unit: 'npc_dota_hero_monkey_king', is_illusion: false };
  const hit = { tick: 18288, kind: 'damage', target };
  const events = [{ ...hit, tick: 18286, target_health: 19 }, { ...hit, target_health: 6 },
    { ...hit, target_health: 0 }, { ...hit, target: { ...target, is_illusion: true }, target_health: 40 }];
  const at = tick => healthUpdate(events, observedCount(events, tick), frame, 9, target.unit);
  assert.equal(at(18285), null);
  assert.equal(at(18287).health, 19);
  assert.equal(at(18288).health, 0);
  assert.equal(healthUpdate(events, 4, { ...frame, tick: 18288 }, 9, target.unit), null);
  assert.equal(healthUpdate(events, null, frame, 9, target.unit), null);
});
