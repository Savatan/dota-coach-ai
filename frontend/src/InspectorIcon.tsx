const paths = {
  upload: 'M12 16V3m-5 5 5-5 5 5M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  film: 'M3 5h18v14H3zM7 5v14m10-14v14M3 10h4m-4 4h4m10-4h4m-4 4h4',
  series: 'M3 5h4v4H3zm0 10h4v4H3zm9-8h9m-9 10h9',
  pulse: 'M2 12h5l3-9 4 18 3-9h5',
  camera: 'M3 5h12v14H3zm12 5 6-4v12l-6-4',
  match: 'M3 3l4 1 11 11-3 3L4 7zM14 19l5-5m-2 3 4 4M15 10l5-5 1-2-4 1-5 5M3 21l6-6m-4-1 5 5',
  role: 'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
  skull: 'M8 21v-4l-4-2v-5a8 8 0 0 1 16 0v5l-4 2v4zM8 11h1v1H8zm7 0h1v1h-1zm-3 7v3',
  time: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  play: 'M7 4v16l13-8z',
  pause: 'M6 4h4v16H6zm8 0h4v16h-4z',
  replay: 'M3 5v6h6M3 11a9 9 0 1 1 2 7',
  loop: 'M4 10V8a2 2 0 0 1 2-2h14m-3-3 3 3-3 3M20 14v2a2 2 0 0 1-2 2H4m3-3-3 3 3 3',
  target: 'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 2v4m0 12v4M2 12h4m12 0h4m-10 0h.01',
  heart: 'M12 21 3.8 12.5C-1 6 7 0 12 6c5-6 13 0 8.2 6.5z',
  mana: 'M12 2C10 6 5 10 5 14a7 7 0 1 0 14 0c0-4-5-8-7-12z',
  level: 'M4 12l8-8 8 8M4 20l8-8 8 8',
};

export function Icon({ name, size = 18 }: { name: keyof typeof paths; size?: number }) {
  const solid = name === 'play' || name === 'pause';
  return <svg width={size} height={size} viewBox="0 0 24 24" fill={solid ? 'currentColor' : 'none'}
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}
