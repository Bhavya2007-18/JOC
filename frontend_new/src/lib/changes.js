import { appName, humanize } from './format';
import { getTweak } from './tweaks';

const OPERATIONS = { terminate: 'Closed', priority_change: 'Changed priority of', suspend: 'Paused', resume: 'Resumed' };
const TARGETS = { cleanup: 'Clean-up', boost: 'Quick boost', rollback: 'Settings restored', thermal_guard: 'Heat protection' };

/** What a stored change did, in plain words. `name` is the app, for changes to one app. */
export function describeChange({ action, target, name, operation, undo }) {
  if (OPERATIONS[operation]) return `${OPERATIONS[operation]} ${name ? appName(name) : `process ${target}`}`;
  if (action === 'kill_process') return `Closed ${appName(name || target)}`;
  const mode = /^system_mode_(\w+)$/.exec(target)?.[1];
  const tweak = getTweak(target);
  const title = mode ? `${humanize(mode)} mode` : tweak.does.length ? tweak.title : TARGETS[target] || humanize(target);
  return undo ? `Undid ${title}` : title;
}
