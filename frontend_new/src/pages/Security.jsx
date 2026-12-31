import React, { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { errorMessage, securityApi } from '../api/client';
import { SceneHero } from '../components/SceneHero';
import { Button, Empty, LoadError, Loading, Section, Slider, Status, Switch, ToneIcon } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { closeApp } from '../lib/actions';
import { appName, formatDuration, formatWhen, plural } from '../lib/format';
import useSystemStore from '../store/useSystemStore';

const loadLinks = () => import('../three/links');

const RISK = {
  low: { tone: 'good', name: 'Low risk' },
  medium: { tone: 'warn', name: 'Medium risk' },
  high: { tone: 'bad', name: 'High risk' },
  critical: { tone: 'bad', name: 'High risk' },
};
const riskOf = (level) => RISK[String(level).toLowerCase()] || RISK.low;

const REASON = {
  unknown_process: 'not on the list of apps JOC knows',
  unknown_network_activity: 'using the network',
};

/** One row per app, with every reason it was flagged. */
function groupThreats(threats = []) {
  const groups = new Map();
  threats.forEach((threat) => {
    const key = threat.pid ?? threat.id;
    const group = groups.get(key) || { key, pid: threat.pid, name: threat.process_name || threat.title, serious: false, reasons: new Set() };
    group.reasons.add(REASON[threat.category] || threat.description);
    if (['high', 'critical'].includes(threat.severity)) group.serious = true;
    groups.set(key, group);
  });
  return [...groups.values()].sort((a, b) => b.serious - a.serious);
}

function Monitor() {
  const { data: health, refresh } = useFetch(() => securityApi.getHealth(), { interval: 5000 });
  const notify = useSystemStore((state) => state.notify);
  const [draft, setDraft] = useState(null);
  const interval = draft ?? health?.interval ?? 10;

  const update = async (request, failed) => {
    try {
      await request;
    } catch (failure) {
      notify('bad', errorMessage(failure, failed));
    }
    await refresh();
    setDraft(null);
  };

  return (
    <Section
      title="Background checks"
      actions={<Switch label="Background checks" checked={Boolean(health?.running)} disabled={!health} onChange={(on) => update(on ? securityApi.startMonitor() : securityApi.stopMonitor(), 'Could not change background checks.')} />}
    >
      <p className="text-muted">
        {!health ? 'Reading status' : health.running
          ? `${plural(health.scan_count || 0, 'check')} in ${formatDuration(health.uptime_seconds)}.${health.last_scan_time ? ` Last one at ${formatWhen(health.last_scan_time)}.` : ''}`
          : 'Off. JOC only checks when you ask it to.'}
      </p>
      <div className="mt-5">
        <Slider
          label="Check every"
          value={interval}
          min={5}
          max={120}
          step={5}
          display={formatDuration(interval)}
          disabled={!health}
          onChange={setDraft}
          onCommit={() => draft !== null && draft !== health.interval && update(securityApi.setInterval(draft), 'Could not change how often JOC checks.')}
        />
      </div>
    </Section>
  );
}

export function Security() {
  const { data, error, loading, refresh } = useFetch(() => securityApi.analyze(), { interval: 30000 });
  const { data: alertData } = useFetch(() => securityApi.getAlerts(30), { interval: 15000 });
  const [checking, setChecking] = useState(false);

  const connections = data?.network?.total_connections ?? 0;
  const [checks, setChecks] = useState(1);
  const risk = riskOf(data?.risk_level);
  const apps = groupThreats(data?.threats);
  const alerts = [...(Array.isArray(alertData) ? alertData : alertData?.alerts || [])].sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp)).slice(0, 12);

  const check = async () => {
    setChecking(true);
    setChecks((count) => count + 1); // sends a wave over the scene
    await refresh();
    setChecking(false);
  };

  return (
    <>
      <SceneHero
        load={loadLinks}
        state={{ count: connections, flagged: apps.slice(0, 5).map((app) => ({ id: String(app.key) })), checks }}
        hot={apps.length > 0}
        title={!data ? 'Checking this PC' : apps.length ? `${plural(apps.length, 'app')} JOC does not know` : 'Nothing unfamiliar'}
        detail={!data ? 'The first check takes about 10 seconds.' : apps.length ? 'Unfamiliar does not mean harmful. Look through the list and close what you do not recognize.' : 'Every running app is one JOC knows. JOC does not replace your antivirus.'}
        note={data && `One thread for each of the ${connections.toLocaleString()} open network connections.`}
        labels={apps.slice(0, 5).map((app) => (
          <span key={app.key} data-label={String(app.key)} aria-hidden className="scene-label max-w-[140px] truncate rounded-md border border-line-strong bg-raised px-2 py-0.5 text-xs font-medium">{appName(app.name)}</span>
        ))}
      >
        <Button variant="primary" size="lg" icon={RefreshCw} loading={checking} onClick={check}>{checking ? 'Checking' : 'Check now'}</Button>
      </SceneHero>
      <div className="page">

      <div className="grid grid-cols-1 gap-x-14 gap-y-10 min-[1100px]:grid-cols-[minmax(0,1fr)_320px]">
        <div className="space-y-11">
          {error && !data && <LoadError onRetry={check}>{errorMessage(error, 'The security check did not finish.')}</LoadError>}
          {loading && !data && <Loading>First check, about 10 seconds</Loading>}
          {data && (
            <>
              <dl className="grid grid-cols-3 gap-6 border-y border-line py-5">
                <div>
                  <dt className="text-[13px] text-muted">Overall</dt>
                  <dd className="mt-1 text-xl"><Status tone={risk.tone}>{risk.name}</Status></dd>
                </div>
                <div>
                  <dt className="text-[13px] text-muted">Risk score</dt>
                  <dd className="numeral mt-1 text-xl">{data.risk_score}<span className="text-sm font-normal text-muted"> of 100</span></dd>
                </div>
                <div>
                  <dt className="text-[13px] text-muted">Network connections</dt>
                  <dd className="numeral mt-1 text-xl">{(data.network?.total_connections ?? 0).toLocaleString()}</dd>
                </div>
              </dl>
              <Section title="Unfamiliar apps">
                {!apps.length ? (
                  <Empty title="Nothing unfamiliar">Every running app is one JOC knows.</Empty>
                ) : (
                  <ul className="divide-y divide-line rounded-xl border border-line">
                    {apps.map((app) => (
                      <li key={app.key} className="flex items-center gap-4 px-4 py-3">
                        <ToneIcon tone={app.serious ? 'bad' : 'warn'} />
                        <div className="min-w-0 flex-1">
                          <h3 className="truncate">{appName(app.name)} {app.pid && <span className="text-[13px] font-normal text-faint">{app.pid}</span>}</h3>
                          <p className="text-[13px] break-words text-muted">{[...app.reasons].join(', ').replace(/^./, (letter) => letter.toUpperCase())}</p>
                        </div>
                        {app.pid && <Button size="sm" onClick={async () => (await closeApp(app.name, app.pid)) && refresh()}>Close app</Button>}
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </>
          )}
          <Section title="Recent alerts">
            {!alerts.length ? <Empty title="No alerts">JOC records one when the risk rises.</Empty> : (
              <ul className="divide-y divide-line">
                {alerts.map((alert, index) => (
                  <li key={`${alert.timestamp}-${index}`} className="flex items-start gap-3 py-2.5">
                    <ToneIcon tone={riskOf(alert.severity).tone} className="mt-0.5 size-4" />
                    <span className="min-w-0 flex-1 break-words">{alert.message.replace(/^Process (\S+)/, (_, name) => appName(name))}</span>
                    <time className="shrink-0 text-[13px] text-faint">{formatWhen(alert.timestamp)}</time>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
        <Monitor />
      </div>
      </div>
    </>
  );
}
