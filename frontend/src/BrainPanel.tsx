import { actionName, clock } from './replay';
import { DecisionWindows, type Alternatives } from './DecisionWindows';

type Evidence = { tick: number; source: string; detail: string };
type Rule = {
  category: string; title: string; status: 'observed' | 'expert_hypothesis' | 'insufficient_evidence' | 'excluded' | 'not_detected';
  reason: string; possible_mistake: string | null; evidence: Evidence[]; missing: string[];
  alternatives: string[]; confidence: 'limited' | 'direct' | null;
};
export type Analysis = {
  alternatives?: Alternatives;
  control_log?: { tick: number; labels: string[] | null }[];
  modifiers?: { name: string | null; category: 'buff' | 'debuff' | null; start_tick: number; end_tick: number | null }[];
  decision_tick: number | null; decision_time_seconds: number | null; decision_basis: string | null;
  hero: string | null; facts: Evidence[]; rules: Rule[]; priority: string | null;
};
const statuses = {
  observed: 'Наблюдение', expert_hypothesis: 'Гипотеза', insufficient_evidence: 'Недостаточно данных',
  excluded: 'Исключено', not_detected: 'Не выявлено',
};
const sources: Record<string, string> = {
  combat_events: 'Боевой журнал', hero_deaths: 'События героя', hero_states: 'Снимок', expert_rule: 'Повтор',
  action_state_changes: 'Слот',
  control_changes: 'Контроль',
};

export function BrainPanel({ report, start, end, jump }: {
  report: Analysis; start: number; end: number; jump: (tick: number) => void;
}) {
  const { decision_tick: point, rules, facts } = report;
  const signals = rules.filter(rule => rule.confidence);
  const rest = rules.filter(rule => !rule.confidence);
  const link = (tick: number) => tick >= start && tick <= end
    ? <button type="button" className="jump-button" title="Перейти к тику" onClick={() => jump(tick)}>{tick}</button>
    : <span>Тик {tick}</span>;
  const evidence = (items: Evidence[]) => items.map(({ tick, source, detail }, index) => {
    const text = detail.replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, name => actionName(name, report.hero));
    return <div key={index} className="brain-fact">
      {link(tick)}
      <span>{sources[source] ?? source} · {text}</span>
    </div>;
  });
  const assessment = (rule: Rule) => <div key={rule.category} className="brain-rule">
    <strong>{rule.title}</strong> · {statuses[rule.status]}
    {rule.confidence && (rule.confidence === 'limited' ? ' · Уверенность ограничена' : ' · Подтверждено данными')}
    {rule.status !== 'insufficient_evidence' && <div>{rule.reason}</div>}
    {evidence(rule.evidence)}
    {rule.possible_mistake && <div><strong>Возможная ошибка. </strong>{rule.possible_mistake}</div>}
    {rule.missing.length > 0 && <div className="brain-muted">Что неизвестно — {rule.missing.join('. ')}.</div>}
    {rule.alternatives.map(text => <div key={text}>Альтернатива — {text}</div>)}
  </div>;
  return <section className="detail-panel checkpoint brain" aria-label="Анализ DotaBrain">
    <div className="panel-heading"><h3>DotaBrain · Анализ решений</h3>
      <span>Экспертные правила{report.priority === 'high' && ' · Высокий приоритет'}</span>
    </div>
    <div className="checkpoint-notes">
      {point != null && <button type="button" className="jump-button brain-go" onClick={() => jump(point)}>
        {report.decision_basis === 'action' ? 'К действию' : 'К получению урона'} · {clock(report.decision_time_seconds, true)} · тик {point}
      </button>}
      {evidence(facts)}
      {report.alternatives && <DecisionWindows data={report.alternatives} hero={report.hero} link={link} />}
      {!!report.control_log?.length && <details>
        <summary>Контроль и эффекты перед событием</summary>
        <div className="brain-muted">Состояние на начало окна и изменения до события. Контроль может быть частью собственной способности.</div>
        {evidence(report.control_log.map(c => ({ tick: c.tick, source: 'control_changes',
          detail: c.labels == null ? 'Нет данных' : c.labels.join(', ') || 'Нет отмеченных ограничений' })))}
        {!!report.modifiers?.length && <div className="brain-muted">Наблюдения за эффектами. Если снятие не записано к событию, окончание неизвестно.</div>}
        {report.modifiers?.map((m, i) => <div key={i} className="brain-fact">
          <span>{m.start_tick} – {m.end_tick ?? '?'}</span>
          <span>{m.category === 'buff' ? 'Усиление' : m.category === 'debuff' ? 'Ослабление' : 'Эффект'} · {actionName(m.name?.replace(/^modifier_/, '') ?? null, report.hero)}</span>
        </div>)}
      </details>}
      {signals.map(assessment)}
      {!signals.some(rule => rule.possible_mistake) && <div className="brain-rule">Оснований считать решение ошибкой нет.</div>}
      {!report.alternatives && !signals.some(rule => rule.alternatives.length) && <div className="brain-muted">Доступные альтернативы не подтверждены.</div>}
      {rest.length > 0 && <details><summary>Остальные проверки и ограничения ({rest.length})</summary>
        {rest.map(assessment)}
      </details>}
    </div>
  </section>;
}
