import { AppWindow, BatteryCharging, Eraser, Gamepad2, Gauge, ListX, MemoryStick, Rocket, ServerCog, SlidersHorizontal, Volume1 } from 'lucide-react';
import { appName, formatMb, listNames, plural } from './format';

/** What each tweak does, in the words we show. Behaviour lives in backend/intelligence/tweaks. */
const CATALOG = {
  gaming_boost: {
    problem: 'A game stutters while other apps run behind it',
    title: 'Gaming boost', icon: Gamepad2, group: 'Speed',
    summary: 'Clears the way for one app or game.',
    does: ['Closes background apps such as Edge, Teams, Discord, Spotify and OneDrive', 'Gives your main app high priority and lowers the rest', 'Switches to the fastest power plan'],
    caution: 'Save your work first. Unsaved work in the apps it closes is lost, and undo does not reopen them.',
  },
  performance_boost: {
    problem: 'Background apps keep the processor busy',
    title: 'Quiet busy apps', icon: Volume1, group: 'Speed',
    summary: 'Stops background apps from hogging the processor.',
    does: ['Lowers the priority of background apps using more than 30% of the processor', 'Leaves the app you are using and Windows itself alone'],
  },
  optimize_services: {
    problem: 'The app you are using feels slow to respond',
    title: 'Lower heavy background apps', icon: ServerCog, group: 'Speed',
    summary: 'Lets your apps go first when the PC is busy.',
    does: ['Lowers the priority of up to 15 background apps using more than 80 MB of memory'],
  },
  high_performance_mode: {
    problem: 'The PC holds back to save power',
    title: 'High performance power plan', icon: Rocket, group: 'Power',
    summary: 'Keeps the processor ready to run at full speed.',
    does: ['Switches Windows to the High performance power plan'],
    caution: 'Uses more battery and makes more heat.',
  },
  battery_saver: {
    problem: 'The battery runs down too fast',
    title: 'Battery saver', icon: BatteryCharging, group: 'Power',
    summary: 'Makes a charge last longer.',
    does: ['Runs sync and chat apps at the lowest priority', 'Pauses Windows Update when JOC runs as administrator', 'Switches to the power saver plan'],
  },
  clean_ram: {
    problem: 'Memory is nearly full',
    title: 'Free up memory', icon: MemoryStick, group: 'Clean up', permanent: true,
    summary: 'Takes back memory that apps hold but do not use.',
    does: ['Asks apps to release memory they are not using', 'Clears the Windows standby cache when JOC runs as administrator'],
    caution: 'Apps may be slow for a moment as they load what they need again.',
  },
  disk_cleanup: {
    problem: 'The Windows drive is filling up',
    title: 'Clear temporary files', icon: Eraser, group: 'Clean up', permanent: true,
    summary: 'Deletes leftovers from apps and installers.',
    does: ['Deletes temporary files not touched for at least a day'],
    caution: 'These files are deleted for good. They do not go to the Recycle Bin.',
  },
  disable_startup_apps: {
    problem: 'Windows takes long to be ready after you sign in',
    title: 'Stop apps starting with Windows', icon: ListX, group: 'Windows',
    summary: 'A faster start and fewer apps in the background.',
    does: ['Removes the startup entries of your own apps, and keeps a copy of them for undo'],
  },
  reduce_visual_effects: {
    problem: 'Windows and menus feel sluggish',
    title: 'Reduce visual effects', icon: AppWindow, group: 'Windows',
    summary: 'Trades animations and shadows for speed.',
    does: ['Sets Windows visual effects to best performance'],
  },
  disable_service: {
    problem: 'Windows works in the background when you do not need it',
    title: 'Pause optional Windows services', icon: SlidersHorizontal, group: 'Windows',
    summary: 'Turns off services most people do not need.',
    does: ['Stops telemetry, offline maps, search indexing, SysMain and Xbox services if they are running'],
    caution: 'Needs JOC to run as administrator. Windows search gets slower until you undo it.',
  },
};

export const GROUPS = ['Speed', 'Power', 'Clean up', 'Windows', 'Other'];

/** Our wording for a tweak, falling back to what the server says about it. */
export function getTweak(id, remote) {
  return { id, title: remote?.name || id, icon: Gauge, group: 'Other', problem: 'Something else', summary: remote?.description || '', does: [], ...CATALOG[id] };
}

const names = (processes) => (Array.isArray(processes) ? processes : []).map((process) => appName(process?.name));

/** What a preview or a finished run did, as short label/value facts. */
export function describeEffects(result) {
  const effects = result?.effects?.raw || {};
  const done = !result?.simulated;
  const facts = [];
  const apps = (label, list) => {
    const found = names(list);
    if (found.length) facts.push({ label, value: plural(new Set(found).size, 'app'), detail: listNames(found, 8) });
  };

  if (effects.foreground_boosted) facts.push({ label: 'Gets priority', value: appName(effects.foreground_boosted.name) });
  apps(done ? 'Closed' : 'Will be closed', effects.processes_killed);
  apps(done ? 'Priority lowered' : 'Priority will be lowered', effects.processes_lowered);
  apps(done ? 'Released memory' : 'Asked to release memory', effects.processes_cleaned);
  if (effects.freed_mb > 0) facts.push({ label: done ? 'Freed' : 'Can be freed', value: formatMb(effects.freed_mb) });
  if (effects.power_plan) facts.push({ label: 'Power plan', value: String(effects.power_plan).replace(/^Preview: /, '') });
  const entries = Object.keys(effects.disabled_entries || {});
  if (entries.length) facts.push({ label: done ? 'No longer start with Windows' : 'Will stop starting with Windows', value: plural(entries.length, 'app'), detail: listNames(entries, 12) });
  if (effects.stopped_services?.length) facts.push({ label: done ? 'Stopped' : 'Will be stopped', value: plural(effects.stopped_services.length, 'service'), detail: effects.stopped_services.join(', ') });
  return facts;
}
