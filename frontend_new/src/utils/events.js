import { describeChange } from '../lib/changes';

const MAX_EVENTS = 50;

/** Rows written before changes were stored with their details. */
function readOldRow(message) {
  const [, kind, target] = /^(?:Simulated )?(system tweak|kill process): (.+?)(?: failed)?$/i.exec(message) || [];
  if (!kind) return null;
  const isProcess = /^\d+$/.test(target);
  return { action: kind.toLowerCase().replace(' ', '_'), target, operation: isProcess ? 'priority_change' : undefined };
}

function describe({ message, change }) {
  if (/^(Unusual load|Threat level changed from SAFE)/.test(message)) return 'The PC is busier than usual';
  if (/^Threat level changed from \w+ to SAFE/.test(message)) return 'Load is back to normal';
  if (!change) return message;
  const text = describeChange(change);
  if (/^simulated/i.test(message)) return `${text} (practice run)`;
  return / failed$/.test(message) ? `${text}: did not work` : text;
}

/** Convert a stored timeline row to the shape the event components use. */
export function fromTimeline(row) {
  const change = row.metadata?.target ? row.metadata : readOldRow(row.message);
  return {
    id: `t-${row.timestamp}`,
    at: row.timestamp * 1000,
    timestamp: new Date(row.timestamp * 1000).toLocaleTimeString(),
    message: describe({ message: row.message, change }),
    type: row.severity || 'info',
    target: change?.target,
  };
}

/** Events raised in this window plus the stored timeline, newest first. */
export function mergeEvents(local, timeline) {
  // A mode change is recorded twice; keep the one that names both modes.
  const shown = timeline.filter((event) => !/^system_mode_/.test(event.target || ''));
  return [...local, ...shown].sort((a, b) => b.at - a.at).slice(0, MAX_EVENTS);
}
