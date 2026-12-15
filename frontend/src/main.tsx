import { memo, StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  actionName, clock, displayName, episodeName, frameAt, healthUpdate, numbers, observedCount,
  type ActionState, type CombatEvent, type Episode, type EpisodeSummary, type Frame, type Match, type MatchDetail, type Player, type SelectablePlayer,
} from './replay';
import { useLesson } from './useLesson';
import { BrainPanel, type Analysis } from './BrainPanel';
import { RenderControls } from './RenderControls';
import '@fontsource-variable/inter';
import './styles.css';
import './inspector.css';
import { roles, SiteFooter, SiteHeader } from './site';
import { Icon } from './InspectorIcon';
import { heroAccent } from './heroAccent';
import { apiJson, apiUrl } from './api';
import { eventArt, heroArt, heroCover, slotArt, SteamArt } from './steam-art';
function useApi<T>(url: string | null, refresh = 0): { data?: T; error?: string; loading: boolean } {
  const [result, setResult] = useState<{ url: string; refresh: number; data?: T; error?: string }>();
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    apiJson<T>(url, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setResult({ url, refresh, data });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setResult({ url, refresh, error: error instanceof Error && error.message !== 'Failed to fetch' ? error.message : 'Backend недоступен. Проверьте запуск приложения.' });
      }
    });
    return () => controller.abort();
  }, [url, refresh]);
  return result?.url === url && result.refresh === refresh ? { ...result, loading: false } : { loading: Boolean(url) };
}

function HeroArtwork({ hero }: { hero: string | null }) {
  const name = heroArt(hero);
  const cover = heroCover(name);
  if (!cover) return name ? <SteamArt group="heroes" name={name} /> : null;
  return <picture>
    <source media="(max-width: 680px)" srcSet={`/art/${cover}-mobile.avif`} />
    <img src={`/art/${cover}.avif`} alt="" />
  </picture>;
}

function ReplayInspector() {
  const [entry] = useState(() => new URLSearchParams(window.location.search));
  const [saved] = useState(() => history.state?.inspector);
  const [selectedMatch, setMatch] = useState<string>(entry.get('match') ?? saved?.match ?? '');
  const [playerChoice, setPlayer] = useState<{ match: string; id: number } | undefined>(saved?.player);
  const [selection, setSelection] = useState<{ scope: string; id: string } | undefined>(saved?.selection);
  const [roleChoice, setRole] = useState<Record<string, string>>(saved?.roles ?? {});
  const [retry, setRetry] = useState(0);
  const matches = useApi<Match[]>('/api/matches', retry);
  const matchId = matches.data?.some(item => item.match_id === selectedMatch) ? selectedMatch : matches.data?.[0]?.match_id ?? '';
  const matchPath = matchId ? `/api/matches/${matchId}` : null;
  const match = useApi<MatchDetail>(matchPath, retry);
  const players = useApi<Player[]>(matchPath && `${matchPath}/players`, retry);
  const selectablePlayers = players.data?.filter((candidate): candidate is SelectablePlayer => candidate.player_id != null);
  const preferred = selectablePlayers?.find(candidate => candidate.player_id === match.data?.preferred_player_id);
  const chosenPlayer = playerChoice?.match === matchId
    ? selectablePlayers?.find(candidate => candidate.player_id === playerChoice.id)
    : undefined;
  const player = chosenPlayer ?? preferred ?? selectablePlayers?.[0];
  const empty = matches.data?.length === 0;
  const coverHero = empty ? 'storm_spirit' : player?.hero ?? null;
  const build = matches.data?.find(item => item.match_id === matchId)?.game_build;
  const scope = player && `${matchId}/${player.player_id}`;
  const playerPath = player && `${matchPath}/players/${player.player_id}`;
  const episodes = useApi<EpisodeSummary[]>(playerPath ? `${playerPath}/episodes` : null, retry);
  const selectedEpisode = selection?.scope === scope && episodes.data?.find(entry => entry.id === selection?.id)
    || episodes.data?.[0];
  const [detailRefresh, setDetailRefresh] = useState(0);
  const detail = useApi<Episode>(selectedEpisode && playerPath ? `${playerPath}/episodes/${selectedEpisode.id}` : null, retry + detailRefresh);
  const entryRole = entry.get('role') ?? '';
  const role = scope ? roleChoice[scope] ?? (/^[1-5]$/.test(entryRole) ? entryRole : '') : '';
  const error = matches.error ?? match.error ?? players.error ?? episodes.error ?? detail.error;
  // A new fragment creates its own history entry. Carry the player's choices
  // across it so Back also works when the browser discards the document.
  const playerId = player?.player_id;
  useEffect(() => {
    if (!matchId || playerId == null) return;
    const inspector = { match: matchId, player: { match: matchId, id: playerId }, selection, roles: roleChoice };
    function remember() {
      history.replaceState({ ...history.state, inspector }, '');
    }
    remember();
    window.addEventListener('hashchange', remember);
    return () => window.removeEventListener('hashchange', remember);
  }, [matchId, playerId, selection, roleChoice]);

  const initialSection = useRef(location.hash.slice(1));
  const loadingMatch = matches.loading || match.loading || players.loading || episodes.loading || detail.loading;
  useEffect(() => {
    const id = initialSection.current;
    if (loadingMatch || !id || location.hash !== '#' + id) return;
    initialSection.current = '';
    if (id !== 'top') document.getElementById(id)?.scrollIntoView({ behavior: 'instant' });
  }, [loadingMatch]);
  const [delayed, setDelayed] = useState(false);
  useEffect(() => {
    if (!matches.loading) return;
    const timer = window.setTimeout(() => setDelayed(true), 4000);
    return () => { window.clearTimeout(timer); setDelayed(false); };
  }, [matches.loading]);

  function chooseMatch(id: string) {
    setMatch(id);
    setSelection(undefined);
    const url = new URL(location.href);
    url.searchParams.set('match', id);
    history.replaceState({ ...history.state, inspector: undefined }, '', url);
  }

  return <>
    <SiteHeader page="inspector" />
    <main className="inspector-shell" style={{ '--hero-accent': heroAccent(coverHero) } as React.CSSProperties}>
      <header className="inspector-intro">
        <div className="inspector-cover" key={coverHero} aria-hidden="true">
          <HeroArtwork hero={coverHero} />
          <div className="sparks"><i /><i /><i /><i /><i /><i /></div>
        </div>
        <div className="shell inspector-heading">
          <div>
            <div className="eyebrow"><i />Анализ матча</div>
            <h1>Replay Inspector<span>.</span></h1>
            <nav className="inspector-subnav" aria-label="Разделы инспектора">
              {!empty && <a href="#inspector"><Icon name="film" size={16} />Эпизоды</a>}
              {!empty && <a href="#telemetry" aria-disabled={!detail.data} onClick={event => { if (!detail.data) event.preventDefault(); }}><Icon name="pulse" size={16} />Телеметрия</a>}
              <a href="#video-setup" onClick={() => document.getElementById('video-setup')?.setAttribute('open', '')}><Icon name="camera" size={16} />Подключить видео</a>
            </nav>
          </div>
          {player?.hero && <div className="selected-hero" key={scope}>
            <strong>{displayName(player.hero)}</strong>
            <span>{player.team === 2 ? 'Radiant' : player.team === 3 ? 'Dire' : player.name}</span>
          </div>}
        </div>
      </header>
      <div className="shell inspector-body">
        {empty ? <section className="empty-archive-note" id="archive">
          <div>
            <h2 id="inspector">Первый разбор</h2>
            <p>В архиве пока нет матчей. Загрузи файл .dem из Dota 2, чтобы выбрать героя и открыть его эпизоды.</p>
          </div>
          <a className="primary-action" href="/upload">Загрузить реплей <span aria-hidden="true">↗</span></a>
        </section> :
        <section className="inspector" id="inspector" aria-label="Матч и эпизоды">
          <div className="filters">
            <label><Icon name="match" size={22} /><span>Матч{build ? <span aria-hidden="true"> · Билд {build}</span> : null}</span><select value={matchId} onChange={event => chooseMatch(event.target.value)} disabled={!matches.data?.length}>
              {!matches.data?.length && <option value="">{matches.loading ? 'Загрузка…' : 'Нет выгрузок'}</option>}
              {matches.data?.map(item => <option key={item.match_id} value={item.match_id}>#{item.match_id}</option>)}
            </select></label>
            <label className="player-control"><span>Игрок</span>
              {player?.hero && <SteamArt group="heroes" name={heroArt(player.hero)} />}
              <select value={player?.player_id ?? ''} disabled={!selectablePlayers?.length} onChange={event => { setPlayer({ match: matchId, id: Number(event.target.value) }); setSelection(undefined); }}>
                {!selectablePlayers?.length && <option value="">{players.loading ? 'Загрузка…' : players.data?.length ? 'ID игроков неизвестны' : 'Нет игроков'}</option>}
                {playerTeams.map(([team, label]) => {
                  const teamPlayers = players.data?.filter(item => team === 0 ? item.team !== 2 && item.team !== 3 : item.team === team);
                  return teamPlayers?.length ? <optgroup key={team} label={label}>{teamPlayers.map((item, index) => <option key={item.player_id ?? `unknown-${index}`} disabled={item.player_id == null} value={item.player_id ?? `unknown-${index}`}>{displayName(item.hero)}{item.name ? ` · ${item.name}` : ''}{item.player_id == null ? ' · ID неизвестен' : ''}</option>)}</optgroup> : null;
                })}
              </select>
            </label>
            <label className="role-control"><Icon name="role" size={22} /><span>Позиция</span><select value={role} disabled={!scope} onChange={event => scope && setRole({ ...roleChoice, [scope]: event.target.value })}>
              <option value="">Не указана</option>{roles.map((name, index) => <option key={name} value={index + 1}>{index + 1} · {name}</option>)}
            </select></label>
            <a className="primary-action" href="/upload" aria-label="Загрузить реплей"><Icon name="upload" /><span>Загрузить реплей</span></a>
          </div>
          {error && <div className="notice" role="alert">{error} <button type="button" onClick={() => { setMatch(''); setPlayer(undefined); setSelection(undefined); setRetry(retry + 1); }}>Повторить</button></div>}
          {matches.loading && delayed && <p className="notice" role="status">Сервер отвечает дольше обычного. Если сервис Render был неактивен, каталогу может понадобиться время для загрузки.</p>}
          <div className="workspace-grid" aria-busy={loadingMatch}>
            <aside className="episode-list" aria-label="Эпизоды игрока">
              <div className="panel-heading"><h3><Icon name="series" />Эпизоды</h3><span className="count">{episodes.data?.length ?? '—'}</span></div>
              <div className="episode-scroll" key={scope}>
                {episodes.data?.map((episode, index) => <button key={episode.id} type="button" style={{ animationDelay: `${Math.min(index, 7) * 40}ms` }} className={`episode-row ${episode.kind === 'reincarnation' ? 'revival' : ''}`} aria-pressed={episode.id === selectedEpisode?.id} onClick={() => scope && setSelection({ scope, id: episode.id })}>
                  <span className="event-symbol" aria-hidden="true">
                    {episode.kind === 'reincarnation' ? '↻' : episode.attacker_unit?.startsWith('npc_dota_hero_')
                      ? <SteamArt group="heroes" name={heroArt(episode.attacker_unit)} /> : '✦'}
                  </span>
                  <span className="episode-label"><strong><Icon name={episode.kind === 'reincarnation' ? 'replay' : 'skull'} size={15} />{episodeName(episode.kind)}</strong><small>{episode.attacker_unit ? displayName(episode.attacker_unit) : `Тик ${numbers.format(episode.tick)}`}</small></span>
                  <span className="episode-clock" aria-label={`Игровое время ${clock(episode.game_time_seconds)}`}>{clock(episode.game_time_seconds)}</span>
                </button>)}
                {episodes.loading && <p className="helper">Загрузка эпизодов…</p>}
                {episodes.data?.length === 0 && <p className="helper">Для этого игрока нет подтверждённых эпизодов в выгрузке.</p>}
                {!player && !episodes.loading && <p className="helper">Выберите матч и игрока.</p>}
              </div>
              {match.data?.last_tick && match.data.tick_interval_seconds ? <div className="episode-duration">
                <span><Icon name="time" size={15} />Длина реплея</span>
                <time>{clock(match.data.last_tick * match.data.tick_interval_seconds)}</time>
              </div> : null}
            </aside>
            {detail.data && player && playerPath ? <EpisodeView key={`${scope}/${detail.data.id}`} role={role} episode={detail.data} player={player} playerPath={playerPath} tickInterval={match.data?.tick_interval_seconds} refreshVideo={() => setDetailRefresh(value => value + 1)} markers={episodes.data ?? []} selectEpisode={id => scope && setSelection({ scope, id })} />
              : <section className="video-panel empty-detail">
                  <div className="panel-heading"><h3>Оригинальное видео</h3></div>
                  <div className="video-placeholder" role="status">
                    <strong>{loadingMatch ? 'Загрузка эпизода…' : 'Эпизод не выбран'}</strong>
                  </div>
                </section>}
          </div>
        </section>}
        <div className="inspector-library">
          {!empty && <section className="match-archive" id="archive" aria-labelledby="archive-title">
            <div className="section-heading"><h2 id="archive-title">Архив матчей</h2><span className="secondary">{matches.data?.length ? `${matches.data.length} в архиве` : ''}</span></div>
            {matches.data?.length ? <div className="archive-grid">
              {matches.data.map((item, index) => <a className="archive-card" key={item.match_id}
                href="#inspector" aria-current={item.match_id === matchId ? 'true' : undefined} onClick={() => chooseMatch(item.match_id)}>
                <div className="archive-art" aria-hidden="true"><span> {String(index + 1).padStart(2, '0')} </span></div>
                <div className="archive-caption"><strong>#{item.match_id}</strong><span>{item.game_build ? `Обработан · билд ${item.game_build}` : 'Обработан'}</span><b aria-hidden="true">↗</b></div>
              </a>)}
            </div> : <p className="helper">{matches.loading ? 'Загрузка архива…' : 'В архиве пока нет матчей.'}</p>}
          </section>}
          <details className="setup" id="video-setup" open={location.hash === '#video-setup' || undefined}><summary>Как подключить оригинальное видео</summary><p>В OBS запишите реплей Dota 2 на скорости 1× без пауз. Оставьте больше 15 секунд до события и 5 секунд после. Сохраните MP4 или WebM в <code>storage/videos</code>. Измерьте длительность файла и секунду события в нём. Создайте манифест командой <code>python -m backend.sync_video</code> по инструкции в README и нажмите «Проверить видео».</p></details>
        </div>
      </div>
    </main>
    <SiteFooter />
  </>;
}

const playerTeams = [[2, 'Radiant'], [3, 'Dire'], [0, 'Команда неизвестна']] as const;

function EpisodeView({ episode, player, playerPath, role, tickInterval, refreshVideo, markers, selectEpisode }: {
  role: string;
  episode: Episode; player: SelectablePlayer; playerPath: string; tickInterval?: number | null; refreshVideo: () => void;
  markers: EpisodeSummary[]; selectEpisode: (id: string) => void;
}) {
  const { element, clip, lesson, playing, looping, toggleLoop, videoError, blocked, seek, toggle, tick: currentTick, seconds } = useLesson(episode);
  const start = episode.start_tick ?? episode.tick;
  const end = episode.end_tick ?? episode.tick;
  const tick = currentTick ?? start;
  const outside = tick < start || tick > end;
  const uncalibrated = currentTick == null;
  const frameRequest = useApi<{ frame: Frame | null }>(outside && !uncalibrated && !playing ? `${playerPath}/state?tick=${tick}` : null);
  const frame = uncalibrated ? null : outside ? frameRequest.data?.frame ?? null : frameAt(episode, tick, tickInterval);
  const timelineMarks = markers.filter(marker => marker.tick >= start && marker.tick <= end);
  const replaySeconds = uncalibrated ? null : tickInterval != null ? tick * tickInterval : episode.tick === tick ? episode.replay_time_seconds : frame?.replay_time_seconds;
  const observed = uncalibrated || outside ? null : observedCount(episode.events, tick);
  const latestHP = healthUpdate(episode.events, observed, frame, player.player_id, player.hero);
  const reached = observed != null && tick >= episode.tick;
  const analysis = useApi<Analysis>(reached ? `${playerPath}/episodes/${episode.id}/analysis${role ? '?role=' + role : ''}` : null);
  const finished = lesson && seconds != null && Math.abs(seconds - lesson.end) < 0.00001;
  const atStart = lesson && seconds != null && seconds <= lesson.start + 0.00001;
  const playLabel = playing ? 'Пауза' : finished ? 'Сначала' : outside || atStart || seconds == null ? 'Смотреть эпизод' : 'Продолжить';

  return <div className="episode-detail">
    <section className="video-panel episode-content-reveal" aria-labelledby="video-title">
      <div className="panel-heading"><h3 id="video-title"><Icon name="camera" size={20} />Оригинальное видео</h3><span className={`status-pill ${episode.video && !videoError ? 'available' : ''}`}><i />{episode.video && !videoError ? 'Видео подключено' : 'Нет видео'}</span></div>
      {clip ? <div className="video-stage">
        <video ref={element} src={apiUrl(clip.url)} preload="metadata" controls playsInline />
        {atStart && !playing && <button type="button" className="play-overlay" onClick={() => toggle()} aria-label="Воспроизвести видео"><Icon name="play" size={28} /></button>}
      </div>
        : <div className="video-placeholder">
          <div className="video-backdrop" aria-hidden="true"><HeroArtwork hero={player.hero} /></div>
          <div className="film-mark" aria-hidden="true">
            <svg width="32" height="32" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.5">
              <path d="M4 6h24v20H4zM4 11h24M9 6l3 5m5-5 3 5M14 15v7l6-3.5z" />
            </svg>
          </div><strong>{videoError ? 'Видео не удалось воспроизвести' : 'Видео не привязано'}</strong><p>{videoError ? 'Проверьте файл и его кодек.' : 'Эпизод доступен по данным реплея.'}</p><div className="video-options"><a href="#video-setup" onClick={() => document.querySelector<HTMLDetailsElement>('#video-setup')?.setAttribute('open', '')}>Как подключить видео ↗</a><button type="button" className="jump-button" onClick={refreshVideo}>Проверить видео</button></div></div>}
      {episode.render_enabled && !clip && <RenderControls path={`${playerPath}/episodes/${episode.id}`} refresh={refreshVideo} />}
      <div className="timeline">
        <div className="clock-line"><div><span>Игровое время события</span><strong>{clock(episode.game_time_seconds, true)}</strong></div><div><span>Время реплея</span><strong>{clock(replaySeconds, true)}</strong></div><div><span>Время видео</span><strong>{clock(seconds, true)}</strong></div></div>
        <div className="scrubber">
          <label htmlFor="replay-tick">Тик <b>{uncalibrated ? '—' : numbers.format(tick)}</b></label>
          <div className="tick-track">
            <div className="tick-markers" aria-label="События на шкале тиков">{timelineMarks.map(marker => <button key={marker.id} className={marker.kind === 'reincarnation' ? 'revival' : ''} style={{ left: `${end === start ? 50 : 100 * (marker.tick - start) / (end - start)}%` }} type="button" aria-label={`${episodeName(marker.kind)} · ${clock(marker.game_time_seconds, true)}`} title={`${episodeName(marker.kind)} · ${clock(marker.game_time_seconds, true)}`} onClick={() => marker.id === episode.id ? seek(marker.tick) : selectEpisode(marker.id)} />)}</div>
            <input id="replay-tick" aria-label="Тик реплея" type="range" min={start} max={end} value={Math.min(end, Math.max(start, tick))} disabled={start === end} onChange={event => seek(Number(event.target.value))} />
          </div>
          <button type="button" className="jump-button" onClick={() => seek(episode.tick)}><Icon name="target" size={15} />К событию</button>
        </div>
        {clip && lesson && <div className="lesson-controls">
          <button type="button" className="jump-button" onClick={() => toggle()}><Icon name={playing ? 'pause' : 'play'} size={14} />{playLabel}</button>
          <button type="button" className="jump-button" onClick={() => toggle(true)}><Icon name="replay" size={15} />Повтор</button>
          <button type="button" className="jump-button" aria-pressed={looping} onClick={toggleLoop}><Icon name="loop" size={15} />По кругу</button>
          <span role="status">{looping ? 'Без автопаузы' : finished ? 'Конец эпизода' : reached && !playing && tick === episode.tick
            ? 'Контрольная точка · разбор ниже' : lesson.partial ? 'Запись покрывает часть эпизода' : !tickInterval ? 'Пауза на событии'
            : `−${Math.round((episode.tick - start) * tickInterval)} с · пауза · +${Math.round((end - episode.tick) * tickInterval)} с`}</span>
        </div>}
        {blocked && <p className="helper" role="alert">Браузер не запустил видео. Нажмите кнопку воспроизведения в плеере.</p>}
        {clip && !lesson && (seconds != null || !uncalibrated) && <p className="helper">Не удалось сопоставить окно с файлом. Проверьте длительность и точки синхронизации.</p>}
        {outside && playing && <p className="helper">За границами эпизода поставьте видео на паузу, чтобы загрузить снимок.</p>}
        {uncalibrated && seconds != null && <p className="helper">Текущая позиция видео за пределами отмеченных точек синхронизации.</p>}
        {clip && lesson && seconds == null && !uncalibrated && <p className="helper">Выбранный тик вне привязанного видео. Отображается телеметрия реплея.</p>}
        {episode.kind === 'death_reincarnation_unknown' && <p className="helper">В этой записи тип воскрешения не подтверждён.</p>}
      </div>
    </section>
    <section className="telemetry episode-content-reveal" id="telemetry">
      <div className="section-heading compact"><div><div className="eyebrow"><i /> ТЕЛЕМЕТРИЯ</div><h2>{displayName(player.hero)}</h2></div><span className="secondary">{frame ? `Снимок · тик ${numbers.format(frame.tick)}${latestHP ? ` · HP по журналу · тик ${numbers.format(latestHP.tick)}` : ''}` : 'Снимок недоступен'}</span></div>
      <div className="stat-grid">
        <Stat label="Здоровье" className="health" value={latestHP?.health ?? frame?.hero?.health} max={frame?.hero?.max_health} />
        <Stat label="Мана" className="mana" value={frame?.hero?.mana} max={frame?.hero?.max_mana} />
        <Stat label="Уровень" className="level" value={frame?.hero?.level} />
      </div>
      {!frame?.hero && <p className="helper">На выбранном тике состояние героя не записано.</p>}
      {reached && <Checkpoint episode={episode} hero={player.hero} />}
      {reached && (analysis.data ? <BrainPanel report={analysis.data} start={start} end={end} jump={point => {
        seek(point);
        document.getElementById('video-title')?.scrollIntoView({ block: 'center' });
      }} /> : <p className="helper" role="status">{analysis.error ?? 'DotaBrain проверяет эпизод…'}</p>)}
      <div className="detail-grid">
        <div className="telemetry-art" aria-hidden="true"><HeroArtwork hero={player.hero} /></div>
        <CombatLog episode={episode} observed={observed} />
        <div className="context-panels">
          <Distances frame={frame} />
          <ActionReadout playerPath={playerPath} frame={frame} hero={player.hero} />
        </div>
      </div>
    </section>
  </div>;
}

const decimals = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 });
const ActionReadout = memo(function ActionReadout({ playerPath, frame, hero }: { playerPath: string; frame: Frame | null; hero: string | null }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<ActionState['kind']>('ability');
  const actions = useApi<{ actions: ActionState[] }>(open && frame?.hero ? `${playerPath}/actions?tick=${frame.tick}` : null);
  const visible = actions.data?.actions.filter(action => action.kind === kind && action.entity_class !== 'CDOTA_Ability_Generic_Hidden' && action.entity_class !== 'CDOTA_Ability_Special_Bonus_Base');
  return <details className="detail-panel action-readout" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
    <summary className="panel-heading">Перезарядки способностей и предметов</summary>
    {open && <div className="tab-bar" aria-label="Тип перезарядки"><button type="button" aria-pressed={kind === 'ability'} onClick={() => setKind('ability')}>Способности</button><button type="button" aria-pressed={kind === 'item'} onClick={() => setKind('item')}>Предметы</button></div>}
    {open && (actions.loading ? <p className="helper">Загрузка состояний…</p> : actions.error ? <p className="helper" role="alert">{actions.error}</p> : !visible?.length ? <p className="helper">На выбранном тике состояния этого типа недоступны.</p> : <div className="action-rows">
      <p className="helper">Значения из снимков реплея. При наведении показан тик последнего изменения.</p>
      {visible.map(action => <div className="action-row" key={`${action.kind}-${action.slot}`} title={`Тик изменения ${numbers.format(action.observed_tick)}`}>
        <div className="action-description"><SteamArt group={kind === 'item' ? 'items' : 'abilities'} name={slotArt(kind, action.entity_class)} /><div><strong>{actionName(action.entity_class, hero)}</strong>{action.charges != null && <small>Зарядов: {numbers.format(action.charges)}</small>}{action.mana_cost != null && <small>Стоимость · {numbers.format(action.mana_cost)} MP</small>}</div></div>
        <b>{action.indefinite_cooldown ? 'Без срока' : action.cooldown_seconds == null ? '—' : `${decimals.format(action.cooldown_seconds)} с`}{action.frozen_cooldown && <small>Заморожена</small>}</b>
      </div>)}
    </div>)}
  </details>;
});

function Stat({ label, value, max, className }: { label: string; value?: number | null; max?: number | null; className: 'health' | 'mana' | 'level' }) {
  const percent = value != null && max != null && max > 0 ? Math.max(0, Math.min(100, 100 * value / max)) : null;
  return <div className={`stat ${className}`}>
    <span><Icon name={className === 'health' ? 'heart' : className} size={16} />{label}</span>
    <strong>{value == null ? '—' : numbers.format(value)}{max != null && <small> / {numbers.format(max)}</small>}</strong>
    {percent != null && <div className="stat-track"><i style={{ transform: `scaleX(${percent / 100})` }} /></div>}
  </div>;
}

const Checkpoint = memo(function Checkpoint({ episode, hero }: { episode: Episode; hero: string | null }) {
  const events = episode.events.slice(0, observedCount(episode.events, episode.tick));
  const actions = new Set(events.filter(e => (e.kind === 'item_use' || e.kind === 'ability_cast') &&
    e.source?.player_id === episode.player_id && e.name).map(e => actionName(e.name, hero)));
  const incoming = events.filter(e => e.kind === 'damage' && e.target?.player_id === episode.player_id &&
    e.damage_amount != null).slice(-3);
  return <section className="detail-panel checkpoint" aria-label="Разбор эпизода">
    <div className="panel-heading"><h3>Разбор эпизода</h3><span>До {clock(episode.game_time_seconds, true)} включительно · тик {episode.tick}</span></div>
    <div className="checkpoint-notes">
      <p><strong>{episode.kind === 'death_reincarnation_unknown' ? 'Смерть · воскрешение не подтверждено' : episodeName(episode.kind)}</strong>
        {episode.attacker_unit && <> · Атакующий — {displayName(episode.attacker_unit)}</>}
      </p>
      {incoming.length > 0 && <div className="checkpoint-hits"><span>Последний входящий урон</span>
        {incoming.map((e, index) => <div key={index} title={`Тик ${e.tick}`}>
          <time>{clock(e.time_seconds, true)}</time> {displayName(e.source?.unit ?? e.damage_source)}
          {e.name && <> · {actionName(e.name, e.source?.unit ?? null)}</>} <b className="incoming">{e.damage_amount} урона</b>
        </div>)}
      </div>}
      {episode.observations?.length ? <ul>{episode.observations.map(note => <li key={note.text}
        title={`Тики реплея · ${note.evidence_ticks.join(', ')}`}>{note.text}</li>)}</ul>
        : <p>Недостаточно данных для подробного разбора.</p>}
      {actions.size > 0 && <p>Герой использовал {Array.from(actions).join(', ')}.</p>}
    </div>
  </section>;
});

const eventLabels: Record<string, string> = { damage: 'Урон', ability_cast: 'Способность', ability_trigger: 'Срабатывание', item_use: 'Предмет', item_purchase: 'Покупка', buyback: 'Выкуп' };
const CombatLog = memo(function CombatLog({ episode, observed }: { episode: Episode; observed: number | null }) {
  const events = episode.events.slice(0, observed ?? 0).reverse();
  const [category, setCategory] = useState('damage');
  const [direction, setDirection] = useState('all');
  const [limit, setLimit] = useState(12);
  const directionOf = (event: CombatEvent) => event.source?.player_id === episode.player_id && event.target?.player_id === episode.player_id
    ? 'self' : event.source?.player_id === episode.player_id ? 'out' : 'in';
  const relevant = events.filter(event => category === 'damage' ? event.kind === 'damage' : category === 'ability' ? event.kind.startsWith('ability_') : event.kind.startsWith('item_') || event.kind === 'buyback');
  const filtered = category !== 'damage' || direction === 'all' ? relevant : relevant.filter(event => directionOf(event) === direction || directionOf(event) === 'self');
  function sum(selectedDirection: string) {
    const amounts = events.filter(event => event.kind === 'damage' && (directionOf(event) === selectedDirection || directionOf(event) === 'self') && event.damage_amount != null);
    return amounts.length ? numbers.format(amounts.reduce((total, event) => total + (event.damage_amount ?? 0), 0)) : '—';
  }
  return <section className="detail-panel">
    <div className="panel-heading"><h3><Icon name="match" />Боевые события</h3><span>Сначала последние</span></div>
    <div className="tab-bar" aria-label="Тип боевого события">{[['damage', 'Урон'], ['ability', 'Способности'], ['items', 'Предметы']].map(([value, name]) => <button type="button" key={value} aria-pressed={category === value} onClick={() => { setCategory(value); setLimit(12); }}>{name}</button>)}</div>
    {category === 'damage' && <div className="damage-filter" aria-label="Направление урона">
      <button type="button" aria-pressed={direction === 'all'} onClick={() => { setDirection('all'); setLimit(12); }}>Весь</button>
      <button type="button" aria-pressed={direction === 'in'} onClick={() => { setDirection('in'); setLimit(12); }}>Получено {sum('in')}</button>
      <button type="button" aria-pressed={direction === 'out'} onClick={() => { setDirection('out'); setLimit(12); }}>Нанесено {sum('out')}</button>
    </div>}
    {observed == null ? <p className="helper">Журнал доступен в пределах окна эпизода.</p> : !episode.has_event_telemetry ? <p className="helper">В выгрузке нет боевых событий, связанных с этим игроком.</p> : filtered.length === 0 ? <p className="helper">До выбранного тика событий этого типа нет.</p> :
      <div className="combat-list" key={category + direction}>{filtered.slice(0, limit).map((event, index) => {
        const art = eventArt(event.kind, event.name);
        return <div className="combat-row" key={`${event.tick}-${filtered.length - index}`}>
        <time title={`Тик ${event.tick}`}>{clock(event.time_seconds, true)}</time><div className="combat-description">{art && <SteamArt {...art} />}<div><strong>{event.name ? displayName(event.name) : eventLabels[event.kind]}</strong><small>{displayName(event.source?.unit ?? event.damage_source)} → {displayName(event.target?.unit)}</small></div></div>
        {event.damage_amount != null && <b className={directionOf(event) === 'out' ? 'outgoing' : 'incoming'}>{numbers.format(event.damage_amount)}</b>}
      </div>})}{filtered.length > limit && <button className="more" type="button" onClick={() => setLimit(limit + 12)}>Показать ещё</button>}</div>}
  </section>;
});

const Distances = memo(function Distances({ frame }: { frame: Frame | null }) {
  return <section className="detail-panel distances"><div className="panel-heading"><h3><Icon name="target" />Расстояния</h3><span>ед. карты</span></div>
    {!frame?.others.length ? <p className="helper">Данные о ближайших героях недоступны.</p> : (['ally', 'enemy'] as const).map(relation => {
      const heroes = frame.others.filter(other => other.relation === relation).sort((a, b) => (a.distance ?? Infinity) - (b.distance ?? Infinity));
      return <div className="distance-group" key={relation}><h4 className={relation}>{relation === 'ally' ? 'Союзники' : 'Противники'}</h4>
        {heroes.length ? heroes.map(other => <div key={other.player_id}><span><SteamArt group="heroes" name={heroArt(other.hero)} />{displayName(other.hero)}</span><strong>{other.distance == null ? '—' : numbers.format(other.distance)}</strong></div>) : <p className="helper">Нет данных.</p>}
      </div>;
    })}
  </section>;
});

createRoot(document.getElementById('root')!).render(<StrictMode><ReplayInspector /></StrictMode>);
