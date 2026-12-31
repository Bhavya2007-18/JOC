import React from 'react';
import { closeApp } from '../lib/actions';
import { appName } from '../lib/format';
import { bySeverity, describeIssue } from '../lib/status';
import { getTweak } from '../lib/tweaks';
import useSystemStore from '../store/useSystemStore';
import { Button, Empty, Loading, ToneIcon } from './ui';

function IssueAction({ issue }) {
  const setState = useSystemStore((state) => state.setState);
  // Closing one process of a browser frees a single tab. Freeing memory across apps does more.
  const best = issue.id === 'HIGH_MEMORY' ? { action_type: 'system_tweak', target: 'clean_ram' } : issue.best_action;
  if (best?.action_type === 'system_tweak') {
    return <Button size="sm" onClick={() => setState({ tweakId: best.target })}>{getTweak(best.target).title}</Button>;
  }
  const pid = best?.pid ?? best?.parameters?.pid;
  if (best?.action_type === 'kill_process' && pid) {
    return <Button size="sm" onClick={() => closeApp(best.target, pid)}>Close {appName(best.target)}</Button>;
  }
  return null;
}

export function IssueList({ report }) {
  const issues = report?.issues;
  if (!issues) return <Loading>Taking the first reading</Loading>;
  if (!issues.length) return <Empty title="Nothing needs your attention">JOC keeps checking in the background.</Empty>;
  return (
    <ul className="divide-y divide-line rounded-xl border border-line">
      {[...issues].sort(bySeverity).map((issue) => {
        const { title, detail } = describeIssue(issue, report);
        return (
          <li key={issue.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
            <ToneIcon tone={issue.severity === 'high' || issue.severity === 'critical' ? 'bad' : 'warn'} />
            <div className="min-w-[200px] flex-1">
              <h3>{title}</h3>
              <p className="text-[13px] break-words text-muted">{detail}</p>
            </div>
            <IssueAction issue={issue} />
          </li>
        );
      })}
    </ul>
  );
}
