import React from 'react';
import { Download } from 'lucide-react';
import { intelligenceApi, reportApi } from '../api/client';
import { Button, Empty, Loading, PageHeader, Section } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { saveReport } from '../lib/actions';
import { appName, formatWhen, humanize } from '../lib/format';
import { describeSystem, realTemperatures } from '../lib/status';
import useSystemStore from '../store/useSystemStore';

const TREND = { rising_fast: 'Rising quickly', rising: 'Rising', stable: 'Steady', falling: 'Falling', falling_fast: 'Falling quickly', declining: 'Falling' };
const PATTERN = { stable: 'Steady use', spike: 'A sudden jump', leak: 'Slow, constant growth', memory_leak: 'Slow, constant growth', sustained: 'High use for a while', oscillation: 'Use going up and down', oscillating: 'Use going up and down' };
const percent = (value) => (Number.isFinite(value) ? `${Math.round(value)}%` : '–');

function Forecast({ intelligence }) {
  const now = intelligence.diagnostic_report?.snapshot_summary || {};
  const { predicted_cpu: cpu = {}, predicted_ram: memory = {} } = intelligence.prediction || {};
  const usual = intelligence.baseline || {};
  const rows = [
    ['Processor', 'var(--cpu)', now.cpu_percent, usual.cpu_baseline, cpu],
    ['Memory', 'var(--mem)', now.memory_percent, usual.ram_baseline, memory],
  ];
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr className="border-b border-line text-right text-[13px] text-muted [&>th]:py-2 [&>th]:font-medium">
          <th scope="col" className="text-left"><span className="sr-only">Reading</span></th>
          <th scope="col">Usual</th><th scope="col">Now</th><th scope="col">In 1 minute</th><th scope="col">Direction</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([name, color, current, normal, next]) => (
          <tr key={name} className="border-b border-line text-right [&>td]:py-3">
            <th scope="row" className="py-3 text-left font-medium"><span className="flex items-center gap-2"><span className="h-3 w-1 rounded-full" style={{ background: color }} />{name}</span></th>
            <td className="text-muted">{percent(normal)}</td>
            <td className="font-semibold">{percent(current)}</td>
            <td>{percent(next['1m'])}</td>
            <td>{TREND[next.trend] || 'Not known yet'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** How much each app is linked to recent load, as compared bars. */
function Causes({ graph }) {
  const weights = new Map();
  (graph?.edges || []).forEach(({ from, weight }) => weights.set(from, Math.max(weights.get(from) || 0, weight)));
  const rows = [...weights].sort((a, b) => b[1] - a[1]).slice(0, 6);
  if (!rows.length) return <Empty title="No clear cause">Nothing stands out behind the current load.</Empty>;
  return (
    <ul className="space-y-3">
      {rows.map(([name, weight]) => (
        <li key={name} className="grid grid-cols-[minmax(0,150px)_1fr_44px] items-center gap-4">
          <span className="truncate font-medium" title={name}>{appName(name)}</span>
          <span className="h-2 rounded-r bg-accent" style={{ width: `${Math.max(2, Math.min(100, weight * 100))}%` }} aria-hidden />
          <span className="text-right text-muted">{Math.round(weight * 100)}%</span>
        </li>
      ))}
    </ul>
  );
}

export function Insights() {
  const intelligence = useSystemStore((state) => state.intelligence);
  const { data: report } = useFetch(() => reportApi.getSessionReport(), { interval: 15000 });
  const { data: learning } = useFetch(() => intelligenceApi.getLearning(), { interval: 30000 });

  if (!intelligence) {
    return (
      <div>
        <PageHeader title="Insights" />
        <Loading>Taking the first reading</Loading>
      </div>
    );
  }

  const status = describeSystem(intelligence);
  const { cpu, gpu } = realTemperatures(intelligence.thermal);
  const lessons = report?.intelligence_memory?.recent_lessons || [];
  const scores = Object.entries(learning?.scores || learning?.action_scores || {}).filter(([, score]) => Number.isFinite(score));
  const events = [...(intelligence.etw_events || [])].filter((event) => event.name && event.name !== 'unknown').reverse().slice(0, 8);

  return (
    <div className="page">
      <PageHeader title="Insights" actions={<Button icon={Download} disabled={!report} onClick={() => saveReport(report)}>Save report</Button>}>
        What JOC sees in the numbers, where they are heading and what is behind them.
      </PageHeader>

      <div className="mt-9 grid grid-cols-1 gap-x-14 gap-y-11 min-[1100px]:grid-cols-2">
        <Section title="Where things are heading" detail="If the current trend continues. Short spikes make this jump around.">
          <Forecast intelligence={intelligence} />
        </Section>
        <Section title="Linked to recent load" detail="How often each app was busy at the same moment as the PC.">
          <Causes graph={intelligence.causal_graph} />
        </Section>
        <Section title="Right now">
          <dl className="divide-y divide-line border-y border-line [&>div]:flex [&>div]:justify-between [&>div]:gap-6 [&>div]:py-2.5 [&_dt]:text-muted [&_dd]:text-right [&_dd]:font-medium">
            <div><dt>State</dt><dd>{status.title}</dd></div>
            <div><dt>Pattern</dt><dd>{PATTERN[intelligence.pattern?.pattern_type] || humanize(intelligence.pattern?.pattern_type) || 'Not known yet'}</dd></div>
            <div><dt>Unusual activity</dt><dd>{Math.round(intelligence.threat?.threat_score ?? 0)} of 100</dd></div>
            <div><dt>Processor temperature</dt><dd>{cpu !== null ? `${Math.round(cpu)} °C` : 'No sensor found'}</dd></div>
            {gpu !== null && <div><dt>Graphics temperature</dt><dd>{Math.round(gpu)} °C</dd></div>}
          </dl>
          {cpu === null && <p className="mt-2 text-[13px] text-faint">Windows does not share this reading. Run LibreHardwareMonitor and JOC picks it up.</p>}
        </Section>
        <Section title="Apps starting and stopping">
          {!events.length ? <Empty title="Quiet at the moment" /> : (
            <ul className="divide-y divide-line border-y border-line">
              {events.map((event, index) => (
                <li key={`${event.pid}-${event.type}-${index}`} className="flex justify-between gap-4 py-2">
                  <span className="min-w-0 truncate"><span className="font-medium">{appName(event.name)}</span> <span className="text-muted">{event.type === 'process_stop' ? 'stopped' : 'started'}</span></span>
                  <time className="shrink-0 text-[13px] text-faint">{new Date(event.timestamp * 1000).toLocaleTimeString()}</time>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="What JOC has learned" className="min-[1100px]:col-span-2" detail="From the result of actions Autopilot took on this PC.">
          {!lessons.length && !scores.length ? (
            <Empty title="Nothing yet">Autopilot has not taken an action here. When it does, JOC remembers what helped.</Empty>
          ) : (
            <ul className="divide-y divide-line border-y border-line">
              {lessons.map((lesson, index) => (
                <li key={index} className="flex justify-between gap-6 py-2.5">
                  <span><span className="font-medium">{humanize(lesson.action)}</span> <span className="text-muted">for {humanize(lesson.scenario).toLowerCase()}</span></span>
                  <span className="text-muted">{lesson.impact_score > 0 ? 'Helped' : lesson.impact_score < 0 ? 'Made it worse' : 'No difference'}</span>
                </li>
              ))}
              {!lessons.length && scores.map(([action, score]) => (
                <li key={action} className="flex justify-between gap-6 py-2.5"><span className="font-medium">{humanize(action)}</span><span className="text-muted">{score.toFixed(2)}</span></li>
              ))}
            </ul>
          )}
          {report?.timestamp && <p className="mt-2 text-[13px] text-faint">Updated {formatWhen(report.timestamp)}</p>}
        </Section>
      </div>
    </div>
  );
}
