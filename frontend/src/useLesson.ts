import { useEffect, useRef, useState } from 'react';
import { interpolate, lessonWindow, playbackStop, type Episode, type Lesson } from './replay';

type Position = { tick: number | null; seconds: number | null };

export function useLesson(episode: Episode) {
  const element = useRef<HTMLVideoElement>(null);
  const [position, setPosition] = useState<Position>({ tick: episode.video ? null : episode.tick, seconds: null });
  const [lesson, setLesson] = useState<Lesson | null>(null);
  const [playing, setPlaying] = useState(false);
  const [videoError, setVideoError] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const previous = useRef(0);
  const loop = useRef(false);
  const [looping, setLooping] = useState(false);
  const detached = useRef(false);
  const clip = videoError ? null : episode.video;

  useEffect(() => {
    if (!element.current || !clip) return;
    const media = element.current;
    const points = clip.sync_points;
    let raf = 0;
    let bounds: Lesson | null = null;
    function publish(seconds: number) {
      const mapped = interpolate(points, seconds, 'video_seconds', 'tick');
      const tick = mapped == null ? null : Math.floor(mapped + 0.0001);
      setPosition(old => old.tick === tick && old.seconds != null &&
        Math.floor(old.seconds * 10) === Math.floor(seconds * 10) ? old : { tick, seconds });
    }
    function ready() {
      bounds = lessonWindow(episode, media.duration);
      setLesson(bounds);
      const time = bounds?.start ?? interpolate(points, episode.tick, 'tick', 'video_seconds');
      if (time != null && time <= media.duration) {
        previous.current = time;
        media.currentTime = time;
        publish(time);
      } else {
        setPosition({ tick: episode.tick, seconds: null });
      }
    }
    function seeked() {
      if (detached.current) return;
      const seconds = media.currentTime;
      const anchor = bounds && [bounds.start, bounds.checkpoint, bounds.end].find(t => Math.abs(t - seconds) < 0.00001);
      previous.current = anchor ?? seconds;
      publish(previous.current);
    }
    function update() {
      if (media.seeking || detached.current) return;
      // Snap rounded decoder positions back to our exact programmatic stop.
      const seconds = Math.abs(media.currentTime - previous.current) < 0.00001
        ? previous.current : media.currentTime;
      if (loop.current && bounds && seconds >= bounds.end) {
        previous.current = bounds.start;
        media.currentTime = bounds.start;
        publish(bounds.start);
        if (media.paused) void media.play().catch(() => setBlocked(true));
        return;
      }
      const stop = !loop.current && bounds ? playbackStop(bounds, previous.current, seconds) : null;
      previous.current = stop ?? seconds;
      if (stop != null) {
        media.pause();
        if (Math.abs(seconds - stop) > 0.000001) media.currentTime = stop;
      }
      publish(previous.current);
    }
    function draw() {
      update();
      if (!media.paused) raf = requestAnimationFrame(draw);
    }
    function play() {
      detached.current = false;
      setBlocked(false);
      setPlaying(true);
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(draw);
    }
    function pause() {
      cancelAnimationFrame(raf);
      setPlaying(false);
      update();
    }
    function fail() {
      cancelAnimationFrame(raf);
      setPlaying(false);
      setVideoError(true);
      setPosition({ tick: episode.tick, seconds: null });
    }
    function seeking() {
      detached.current = false;
      previous.current = media.currentTime;
    }
    const handlers = { loadedmetadata: ready, seeking, play, pause, ended: pause, seeked, timeupdate: update, error: fail };
    for (const [name, handler] of Object.entries(handlers)) media.addEventListener(name, handler);
    if (media.error) fail();
    else if (media.readyState >= 1) ready();
    return () => {
      cancelAnimationFrame(raf);
      for (const [name, handler] of Object.entries(handlers)) media.removeEventListener(name, handler);
      media.pause();
    };
  }, [clip, episode]);

  function seek(tick: number) {
    const video = element.current;
    loop.current = false;
    setLooping(false);
    video?.pause();
    const seconds = clip && interpolate(clip.sync_points, tick, 'tick', 'video_seconds');
    if (video && seconds != null && seconds <= video.duration) {
      detached.current = false;
      previous.current = seconds;
      video.currentTime = seconds;
      setPosition({ tick, seconds });
    } else {
      detached.current = true;
      setPosition({ tick, seconds: null });
    }
  }

  function toggle(restart = false, cycle = false) {
    const video = element.current;
    if (!video || !lesson) return;
    if (restart) {
      loop.current = cycle;
      setLooping(cycle);
    }
    if (!restart && !video.paused) { video.pause(); return; }
    const time = video.currentTime;
    if (restart || position.seconds == null || time < lesson.start || time >= lesson.end - 0.00001) {
      previous.current = lesson.start;
      video.currentTime = lesson.start;
    }
    void video.play().catch(error => {
      if (error.name !== 'AbortError') setBlocked(true);
    });
  }

  function toggleLoop() {
    if (!loop.current) toggle(true, true);
    else {
      loop.current = false;
      setLooping(false);
    }
  }

  return { element, clip, lesson, playing, looping, toggleLoop, videoError, blocked, seek, toggle, ...position };
}
