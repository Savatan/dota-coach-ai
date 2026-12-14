import assert from 'node:assert/strict';
import { test } from 'node:test';
import { actionName, interpolate, repeatBounds } from '../src/replay.ts';
import { reverseTransition, transitionKind } from '../src/navigation.ts';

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
