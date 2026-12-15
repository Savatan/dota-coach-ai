import { useState } from 'react';
import { actionName } from './replay';

type Sample = {
  tick: number; blocked: string[]; missing: string[];
  evidence: {
    hero_states: { mana: number | null };
    action_state_changes: { mana_cost: number | null; cooldown_seconds: number | null; level: number | null; observed_tick: number };
    control_changes: { observed_tick: number } | null;
    knowledge?: { cast_point: number; base_range: number | null };
    target: { kind: string };
    modifiers: string[];
  };
};
type Window = {
  key: string; name: string; status: 'available' | 'unavailable' | 'unknown';
  first_tick: number; last_tick: number; slot: number; samples: Sample[];
  hypothesis?: string; used_ticks?: number[]; lead_ticks?: number; confidence: 'limited' | 'direct' | null;
};
export type Alternatives = {
  patch: string | null; start_tick: number; stop_exclusive: number; excluded: boolean;
  windows: Window[];
  orders: { tick: number; order: string; entity_class?: string; target_index?: number; queued?: boolean }[];
  observed_uses: { tick: number; name: string | null }[];
};
const labels = { available: 'Доступно', unavailable: 'Заблокировано', unknown: 'Недостаточно данных' };
const targets: Record<string, string> = {
  self: 'На себя', none: 'Без цели', point: 'Точка', enemy: 'Противник', tree: 'Дерево', ally: 'Союзник',
};
const orders: Record<string, string> = {
  STOP: 'Стоп', HOLD_POSITION: 'Удержание позиции', CAST_TARGET: 'На цель',
  CAST_TARGET_TREE: 'На дерево', CAST_POSITION: 'В точку', CAST_NO_TARGET: 'Без цели', CAST_TOGGLE: 'Переключение',
};

type Controls = { hero: string | null; link: (tick: number) => React.ReactNode };

function EvidenceTimeline({ w, hero, link }: Controls & { w: Window }) {
  const [index, select] = useState(w.samples.length - 1);
  const { tick, blocked, missing, evidence } = w.samples[index];
  const { action_state_changes: slot, knowledge: rule, control_changes: control } = evidence;
  return <>
    {w.samples.length > 1 && <label className="brain-fact">
      Снимок {index + 1} из {w.samples.length}
      <input type="range" min={0} max={w.samples.length - 1} value={index}
        aria-label={'Снимок ' + w.name} aria-valuetext={'Тик ' + tick}
        onChange={event => select(event.target.valueAsNumber)} />
    </label>}
    <div className="brain-fact">
      {link(tick)}
      <div>
        {blocked.length > 0 && <div>{blocked.join(' · ')}</div>}
        {!blocked.length && missing.length > 0 && <div>{missing.join(' · ')}</div>}
        <div className="brain-muted">
          {targets[evidence.target.kind]} · Мана {evidence.hero_states.mana?.toFixed(1) ?? '—'}
          {slot.level !== 0 && ' · Стоимость ' + (slot.mana_cost ?? '—')}
          {' · Перезарядка '}{slot.cooldown_seconds?.toFixed(2) ?? '—'} с
          {w.key.startsWith('item_') ? null : ' · Уровень ' + (slot.level ?? '—')}
          {rule && ' · Базовое время применения ' + rule.cast_point + ' с'}
          {rule?.base_range != null && ' · Базовая дальность ' + rule.base_range}
          <br />Слот {w.slot} с тика {slot.observed_tick} · Контроль с тика {control?.observed_tick ?? '—'}
          {evidence.modifiers.map(m => ' · ' + actionName(m.replace(/^modifier_/, ''), hero))}
        </div>
      </div>
    </div>
  </>;
}

export function DecisionWindows({ data, hero, link }: Controls & { data: Alternatives }) {
  if (data.excluded) return <div className="brain-muted">Для этого события поиск альтернатив смерти исключён.</div>;
  const possible = data.windows.filter(w => w.status === 'available').length;
  return <div className="brain-rule">
    <strong>Альтернативные действия</strong> · {data.patch ? 'Патч ' + data.patch : 'Патч не подтверждён'}
    <div className="brain-muted">До тика {data.stop_exclusive} · окон доступности {possible}.
      Проверяется начало действия на отдельных снимках. Между ними состояние могло измениться.
      Время реакции и исход не моделируются.</div>
    {!data.windows.length && <div>Нет подходящих снимков или действий из справочника.</div>}
    {data.windows.map((w, index) => <details key={index}>
      <summary>{w.first_tick}{w.last_tick !== w.first_tick && ' – ' + w.last_tick} · {w.name} · {labels[w.status]}
        {!!w.used_ticks?.length && ' · Применено'}</summary>
      <div>{w.confidence === 'limited' ? 'Уверенность ограничена' : w.confidence === 'direct' ? 'Зафиксировано ограничение' : 'Вывод не подтверждён'}</div>
      {w.lead_ticks != null && <div>От последнего снимка до ориентира · {w.lead_ticks} тиков</div>}
      {w.hypothesis && <div><strong>Гипотеза.</strong> {w.hypothesis}</div>}
      {w.used_ticks?.map(t => <div key={t} className="brain-fact">{link(t)}<span>Применение в журнале. Действие учтено.</span></div>)}
      <EvidenceTimeline w={w} link={link} hero={hero} />
    </details>)}
    <details>
      <summary>Команды и применения до события</summary>
      <div className="brain-muted">Показаны приказы применения и остановки. Команда не подтверждает исполнение или отмену.</div>
      {!data.orders.length && <div>Соответствующих команд в данных нет.</div>}
      {data.orders.map((o, i) => <div key={i} className="brain-fact">
        {link(o.tick)}<span>Команда · {orders[o.order] ?? o.order}
          {o.entity_class && ' · ' + actionName(o.entity_class, hero)}
          {o.target_index != null && ' · Цель #' + o.target_index}{o.queued && ' · В очередь'}</span>
      </div>)}
      {data.observed_uses.map((o, i) => <div className="brain-fact" key={i}>
        {link(o.tick)}<span>Боевой журнал · {actionName(o.name, hero)}</span>
      </div>)}
    </details>
  </div>;
}
