import React, { useEffect, useState } from 'react';
import { Play, Square } from 'lucide-react';
import { AnimatedNumber } from '../components/AnimatedNumber';
import { SceneHero } from '../components/SceneHero';
import { Button, Empty, LoadError, Section, Segmented, Status, ToneIcon, Working } from '../components/ui';
import { systemApi } from '../api/client';
import { useFetch } from '../hooks/useFetch';
import { useSimulation } from '../hooks/useSimulation';
import { formatDuration, formatWhen } from '../lib/format';

const loadCores = () => import('../three/cores');

const STRENGTHS = [
  { id: 'easy', name: 'Short', title: '6 seconds' },
  { id: 'medium', name: 'Medium', title: '10 seconds' },
  { id: 'hard', name: 'Long', title: '15 seconds' },
];
const VERDICTS = {
  effective: { tone: 'good', title: 'JOC noticed and knew what to do' },
  partial: { tone: 'warn', title: 'JOC noticed, but its answer could be better' },
  failed: { tone: 'bad', title: 'JOC did not notice the load' },
};

function failureText(report) {
  const note = (report.timeline?.transitions || []).find((step) => step.state === 'FAILED')?.note || '';
  if (/cpu safety/i.test(note)) return 'The processor is already over 90% busy, so JOC did not add more load. Try again in a moment.';
  return 'The test could not finish. Try again when the PC is less busy.';
}

function Result({ report }) {
  if (report.status === 'failed' && report.timeline?.transitions?.some((step) => /kill switch/i.test(step.note))) return <p className="text-muted">You stopped the test, so there is no score.</p>;
  if (report.status === 'failed') return <LoadError>{failureText(report)}</LoadError>;
  const verdict = VERDICTS[report.verdict] || VERDICTS.failed;
  const load = report.observations?.find((item) => item.result)?.result || {};
  const wasBusy = report.verdict === 'failed' && load.before_cpu_percent >= 40;
  const facts = [
    ['Processor use before', Number.isFinite(load.before_cpu_percent) ? `${Math.round(load.before_cpu_percent)}%` : null],
    ['Highest processor use', Number.isFinite(load.peak_cpu_percent) ? `${Math.round(load.peak_cpu_percent)}%` : null],
    ['Load lasted', load.duration ? formatDuration(load.duration) : null],
    ['Noticed after', report.timeline?.anomaly_detected_at ? `${report.detection_delay.toFixed(1)} s` : 'Not noticed'],
    ['Advice', report.observations?.find((item) => item.decision)?.decision],
  ].filter(([, value]) => value);
  return (
    <div className="grid grid-cols-1 gap-8 rounded-xl border border-line px-6 py-6 min-[900px]:grid-cols-[180px_minmax(0,1fr)]">
      <div>
        <p className="numeral text-[84px] leading-[0.9]"><AnimatedNumber value={report.score} from={0} /></p>
        <p className="mt-1.5 text-muted">of 100 points</p>
      </div>
      <div>
        <h3 className="flex items-start gap-2 text-base"><ToneIcon tone={verdict.tone} className="mt-0.5" />{verdict.title}</h3>
        {wasBusy && <p className="mt-1 text-muted">The PC was already busy, so the extra load did not stand out. Try again when it is quieter.</p>}
        <dl className="mt-4 divide-y divide-line border-y border-line">
          {facts.map(([name, value]) => (
            <div key={name} className="flex justify-between gap-6 py-2"><dt className="text-muted">{name}</dt><dd className="text-right font-medium">{value}</dd></div>
          ))}
        </dl>
        <p className="mt-3 text-[13px] text-faint">Noticing {report.detection_score} of 40, advice {report.decision_score} of 40, speed {report.time_score} of 20.</p>
      </div>
    </div>
  );
}

export function StressTest() {
  const { isRunning, report, history, error, runSimulation, stopSimulation, fetchHistory } = useSimulation();
  const [strength, setStrength] = useState('medium');
  const { data: stats } = useFetch(() => systemApi.getStats(), { interval: 1000 });
  const loads = (stats?.cpu?.per_core_usage || []).map(Math.round);

  useEffect(() => {
    fetchHistory();
  }, [fetchHistory, report]);

  const past = [...history].reverse().slice(0, 10);
  return (
    <>
      <SceneHero
        load={loadCores}
        state={{ loads }}
        hot={isRunning}
        title={isRunning ? 'The processor is under load' : 'Would JOC notice a problem?'}
        detail="JOC puts a real load on your processor for a few seconds, then shows how quickly it noticed and what it advised. Your apps stay open but may feel slow."
        note={loads.length > 0 && `Your ${loads.length} processor threads, live. Now at ${Math.round(loads.reduce((sum, load) => sum + load, 0) / loads.length)}%.`}
      >
        <div className="flex flex-wrap items-center gap-3">
          <Segmented label="Length" options={STRENGTHS} value={strength} onChange={setStrength} />
          {isRunning
            ? <Button variant="danger" size="lg" icon={Square} onClick={() => stopSimulation()}>Stop test</Button>
            : <Button variant="primary" size="lg" icon={Play} onClick={() => runSimulation({ simulation_type: 'cpu_spike', difficulty: strength, observation_window_seconds: 2 })}>Start test</Button>}
        </div>
      </SceneHero>
      <div className="page">
      <div className="space-y-11">
        {error && <LoadError>{error}</LoadError>}
        {isRunning && <Working title="Loading the processor and watching JOC" />}
        {report && !isRunning && <Section title="Result"><Result report={report} /></Section>}
        <Section title="Tests since JOC started">
          {!past.length ? <Empty title="No tests yet">Results are kept until you close JOC.</Empty> : (
            <ul className="divide-y divide-line border-y border-line">
              {past.map((run) => (
                <li key={run.simulation_id} className="flex items-center justify-between gap-6 py-2.5">
                  <time>{formatWhen(run.timeline?.start)}</time>
                  {run.status === 'failed'
                    ? <span className="text-muted">Did not finish</span>
                    : <span className="flex items-center gap-6"><Status tone={(VERDICTS[run.verdict] || VERDICTS.failed).tone}>{run.verdict === 'failed' ? 'Not noticed' : 'Noticed'}</Status><span className="w-10 text-right font-semibold">{run.score}</span></span>}
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
      </div>
    </>
  );
}
