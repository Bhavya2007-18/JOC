import React, { useState } from 'react';
import { Undo2 } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { autonomyApi, systemApi } from '../api/client';
import { EventList } from '../components/EventList';
import { Button, Empty, LoadError, Loading, PageHeader, Segmented, Tag, ToneIcon } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { undoAction } from '../lib/actions';
import { appName, formatWhen, humanize } from '../lib/format';
import { describeChange } from '../lib/changes';
import useSystemStore from '../store/useSystemStore';
import { fromTimeline, mergeEvents } from '../utils/events';

const VIEWS = [
  { id: 'changes', name: 'Changes' },
  { id: 'autopilot', name: 'Autopilot' },
  { id: 'activity', name: 'Activity' },
];
function Changes() {
  const { data, error, refresh } = useFetch(() => systemApi.getActionHistory(), { interval: 10000 });
  const [undoing, setUndoing] = useState(null);
  if (error && !data) return <LoadError onRetry={refresh}>The history could not be loaded.</LoadError>;
  if (!data) return <Loading>Loading changes</Loading>;
  // Previews changed nothing, so they are not history.
  const changes = (data.actions || []).filter(({ result }) => !result?.simulated && !result?.dry_run).sort((a, b) => b.timestamp - a.timestamp);
  const undone = new Set(changes.map((change) => change.parameters?.reverted_action_id).filter(Boolean));
  if (!changes.length) return <Empty title="No changes yet">Every tweak, clean-up and closed app is listed here, with undo where Windows allows it.</Empty>;

  const undo = async (id) => {
    setUndoing(id);
    await undoAction(id);
    await refresh();
    setUndoing(null);
  };
  return (
    <ul className="divide-y divide-line rounded-xl border border-line">
      {changes.map((change) => {
        const failed = ['failed', 'error', 'blocked'].includes(change.status) || Boolean(change.result?.error);
        const reverted = undone.has(change.id);
        const isMode = /^system_mode_/.test(change.target); // changed back with the mode switch
        const title = describeChange({ ...change, name: change.result?.name, operation: change.parameters?.action, undo: Boolean(change.parameters?.reverted_action_id) });
        const text = /^system_mode_/.test(change.target) ? null : change.result?.error || change.result?.summary || change.result?.message;
        return (
          <li key={change.id} className="flex items-start gap-4 px-5 py-3.5">
            <ToneIcon tone={failed ? 'bad' : change.status === 'partial' ? 'warn' : 'good'} className="mt-0.5" />
            <div className="min-w-0 flex-1">
              <h2 className="text-sm">{title}{failed && ': did not work'}</h2>
              {text && <p className="text-[13px] break-words text-muted">{text}</p>}
              <time className="text-[13px] text-faint">{formatWhen(change.timestamp)}</time>
            </div>
            {reverted && <Tag>Undone</Tag>}
            {change.reversible && !failed && !reverted && !isMode && (
              <Button size="sm" icon={Undo2} loading={undoing === change.id} disabled={undoing !== null} onClick={() => undo(change.id)}>Undo</Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}

const DECISION = {
  throttle_process: 'Lowered the priority of', preemptive_throttle: 'Lowered the priority of', kill_process: 'Closed', suspend_process: 'Paused',
  clear_cache: 'Cleared temporary files', reduce_io: 'Reduced drive use of', rate_limit: 'Limited',
};

function Autopilot() {
  const enabled = useSystemStore((state) => state.autopilot);
  const practice = useSystemStore((state) => state.autopilotPractice);
  const { data, error, refresh } = useFetch(() => autonomyApi.getAuditHistory(200), { interval: 10000 });
  if (error && !data) return <LoadError onRetry={refresh}>Autopilot’s decisions could not be loaded.</LoadError>;
  if (!data) return <Loading>Loading decisions</Loading>;
  const audit = data.audit || [];
  const acted = audit.filter((entry) => entry.decision && entry.decision.action !== 'no_action').sort((a, b) => b.timestamp - a.timestamp);
  const last = audit.reduce((latest, entry) => Math.max(latest, entry.timestamp), 0);
  return (
    <>
      <p className="mb-4 text-muted">
        {audit.length ? `Checked ${audit.length === 200 ? 'at least 200' : audit.length} times since JOC started and acted ${acted.length === 1 ? 'once' : `${acted.length} times`}. Last check at ${formatWhen(last)}.` : enabled ? 'Autopilot is on and waiting for its first check.' : 'Autopilot is off.'}
        {practice && ' It only practises: it notes what it would do and changes nothing.'}
      </p>
      {!acted.length ? <Empty title="Autopilot has not changed anything">It acts only when it is confident that something is wrong.</Empty> : (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {acted.map((entry) => {
            const simulated = entry.action?.status === 'simulated';
            const failed = ['failed', 'error', 'blocked', 'skipped'].includes(entry.action?.status);
            return (
              <li key={entry.timestamp} className="flex items-start gap-4 px-5 py-3.5">
                <ToneIcon tone={failed ? 'warn' : 'good'} className="mt-0.5" />
                <div className="min-w-0 flex-1">
                  <h2 className="text-sm">{DECISION[entry.decision.action] || humanize(entry.decision.action)} {entry.decision.target && entry.decision.action !== 'clear_cache' ? appName(entry.decision.target) : ''}{simulated && ' (practice run)'}</h2>
                  <p className="text-[13px] text-muted">{entry.action?.message || (failed ? 'This was not carried out.' : `Processor ${Math.round(entry.state_snapshot.cpu)}%, memory ${Math.round(entry.state_snapshot.ram)}% at the time.`)}</p>
                </div>
                <time className="text-[13px] text-faint">{formatWhen(entry.timestamp)}</time>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}

function Activity() {
  const local = useSystemStore((state) => state.events);
  const { data, error, refresh } = useFetch(() => systemApi.getTimeline(100), { interval: 10000 });
  if (error && !data) return <LoadError onRetry={refresh}>Activity could not be loaded.</LoadError>;
  if (!data) return <Loading>Loading activity</Loading>;
  return <EventList events={mergeEvents(local, (data.events || []).map(fromTimeline))} />;
}

export function History() {
  const [params, setParams] = useSearchParams();
  const view = VIEWS.some((item) => item.id === params.get('view')) ? params.get('view') : 'changes';
  return (
    <div className="page">
      <PageHeader title="History">What changed on this PC, who decided it, and how to take it back.</PageHeader>
      <Segmented label="View" className="mt-7" options={VIEWS} value={view} onChange={(next) => setParams({ view: next }, { replace: true })} />
      <div className="mt-6">
        {view === 'changes' && <Changes />}
        {view === 'autopilot' && <Autopilot />}
        {view === 'activity' && <Activity />}
      </div>
    </div>
  );
}
