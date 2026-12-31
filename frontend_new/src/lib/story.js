import { appName, formatMb as exactMb, listNames, plural } from './format';
import { describeSystem, realTemperatures } from './status';
import { getTweak } from './tweaks';

/** The scene is made of this many blocks, so one block is 0.1% of whatever it shows. */
export const BLOCKS = 1000;

/** Whole megabytes: a decimal is noise at this size. */
const formatMb = (value) => exactMb(value).replace(/\.\d+ MB/, ' MB');
const clamp = (value) => Math.max(0, Math.min(100, Number(value) || 0));

/** Split the blocks in use between apps, largest first, with everything else last. */
export function shareBlocks(used, groups) {
  const total = Math.round((clamp(used) / 100) * BLOCKS);
  let left = total;
  const counts = groups.map((group) => {
    const count = Math.min(left, Math.round((clamp(group.share) / 100) * BLOCKS));
    left -= count;
    return { id: group.id, count };
  });
  return [...counts, { id: 'rest', count: left }].filter((item) => item.count > 0);
}

const toGroups = (apps = [], field) =>
  apps.filter((app) => app[field] >= 0.5).map((app) => ({ id: app.name, name: appName(app.name), share: app[field], processes: app.processes }));

const percent = (value) => `${Math.round(value)}%`;
const share = (value) => (value < 1 ? 'less than 1%' : percent(value));

/** Blocks a finished preview says can be won back. */
function marked(kind, preview, summary, groups) {
  const effects = preview?.effects?.raw || {};
  if (kind === 'cpu') {
    const lowered = new Set((effects.processes_lowered || []).map((item) => item.name));
    return Math.round(groups.filter((group) => lowered.has(group.id)).reduce((sum, group) => sum + group.share, 0) * 10);
  }
  const total = kind === 'disk' ? summary.disk_total_mb : summary.memory_total_mb;
  return total ? Math.round(((effects.freed_mb || 0) / total) * BLOCKS) : 0;
}

/** The tweak each story leads to. Heat is answered with Chill mode instead. */
export const STORY_TWEAK = { memory: 'clean_ram', clear: 'clean_ram', cpu: 'performance_boost', disk: 'disk_cleanup' };

const COPY = {
  memory: {
    of: 'memory',
    problem: (s) => ({
      title: s.memory_total_mb ? `${formatMb(s.memory_total_mb * (1 - s.memory_percent / 100))} left` : `${percent(100 - s.memory_percent)} left`,
      body: 'When memory runs out, Windows moves data to the drive, which is far slower. That is when apps freeze and switching between them takes seconds.',
    }),
    cause: ([top]) => ({
      title: `${top.name} takes the most`,
      body: `${top.processes > 1 ? `${plural(top.processes, 'process', 'processes')} use` : 'It uses'} ${share(top.share)} of your memory together. Windows and smaller apps make up the rest.`,
    }),
  },
  cpu: {
    of: 'processor',
    problem: (s) => ({
      title: `${percent(100 - s.cpu_percent)} to spare`,
      body: 'Every app takes turns on the processor. With this little to spare they wait for each other, and typing, video and games start to stutter.',
    }),
    cause: ([top]) => ({
      title: `${top.name} keeps it busy`,
      body: `It uses ${share(top.share)} of the whole processor. If that is what you are working with, there is nothing wrong.`,
    }),
  },
  disk: {
    of: 'Windows drive',
    problem: (s) => ({
      title: s.disk_total_mb ? `${formatMb(s.disk_total_mb * (1 - s.disk_percent / 100))} left` : `${percent(100 - s.disk_percent)} left`,
      body: 'Windows needs free space for updates and for data that does not fit in memory. When the drive is full, updates fail and apps can crash.',
    }),
  },
  heat: {
    of: 'processor',
    problem: () => ({
      title: 'Heat makes it slower',
      body: 'A processor this hot slows itself down to stay safe. The fans get loud, and everything takes longer.',
    }),
    cause: ([top]) => ({
      title: `${top.name} works it hardest`,
      body: `It uses ${share(top.share)} of the whole processor. More work means more heat.`,
    }),
  },
  clear: {
    of: 'memory',
    cause: ([top]) => ({
      title: `${top.name} uses the most memory`,
      body: `It takes ${share(top.share)}. That is fine while there is this much room.`,
    }),
  },
};

function solution(kind, tweak, preview, count) {
  if (kind === 'heat') {
    return { title: 'Let it cool down', body: 'Chill mode lowers the load and the power the processor may use. You can switch back at any time.' };
  }
  const effects = preview?.effects?.raw || {};
  if (kind === 'cpu') {
    const names = listNames((effects.processes_lowered || []).map((item) => appName(item.name)));
    if (preview && !names) return { title: 'Nothing to push back', body: 'The busy app is the one you are using, or part of Windows. JOC leaves both alone.', empty: true };
    return { title: 'Put your app first', body: `JOC can move ${names || 'background apps'} to the back of the line. They keep running, and your app no longer waits for them.` };
  }
  if (preview && !(effects.freed_mb >= 1)) {
    return { title: 'Nothing to win back', body: kind === 'disk' ? 'There are no old temporary files to clear. Storage can look for larger things to remove.' : 'Apps are using what they hold right now. Closing one is the way to free more.', empty: true };
  }
  const amount = preview ? formatMb(effects.freed_mb) : null;
  if (kind === 'disk') {
    return { title: amount ? `Win back ${amount}` : 'Win back some room', body: 'Apps and installers leave temporary files behind. JOC clears the ones not touched for at least a day.' };
  }
  return {
    title: amount ? `Win back about ${amount}` : 'Win back some memory',
    body: `Apps hold on to memory after they stop using it. JOC asks them to give it back, and leaves them open.${count ? ' The amount is JOC\'s estimate.' : ''}`,
  };
}

function resultOf(kind, tweak, outcome) {
  const { result } = outcome;
  const effects = result.effects?.raw || {};
  const before = effects.memory_before_percent;
  const after = effects.memory_after_percent;
  const freed = effects.freed_mb;
  if (result.status === 'partial') return { title: 'Partly done', body: result.message || result.summary, before, after };
  if (freed >= 1) return { title: `${formatMb(freed)} back`, body: kind === 'disk' ? 'The temporary files are gone.' : 'Your apps are still open, with more room to work in.', before, after };
  if (freed !== undefined) return { title: 'Already tidy', body: 'There was nothing left to win back this time.', before, after };
  return { title: 'Done', body: result.summary || result.message || `${tweak?.title} is applied.` };
}

/**
 * What is happening on this PC, told in chapters: now, the problem, its cause, the
 * way out and, once something was applied, the result. Each chapter also says how
 * the scene shows it. Every number comes from the live reading or a finished preview.
 */
export function buildStory(kind, intelligence, { preview = null, outcome = null } = {}) {
  const status = describeSystem(intelligence);
  const summary = intelligence?.diagnostic_report?.snapshot_summary;
  if (kind === 'loading' || !summary) {
    return { kind: 'loading', tweak: null, chapters: [{ id: 'now', nav: 'Now', title: status.title, body: status.detail, tone: 'idle', scene: { view: 'tank', paint: 'plain', used: 0, groups: [], hot: false, marked: 0 } }] };
  }

  const copy = COPY[kind];
  const byProcessor = kind === 'cpu' || kind === 'heat';
  const groups = kind === 'disk' ? [] : byProcessor ? toGroups(summary.top_cpu_apps, 'cpu_percent') : toGroups(summary.top_memory_apps, 'memory_percent');
  const used = clamp(kind === 'disk' ? summary.disk_percent : byProcessor ? summary.cpu_percent : summary.memory_percent);
  const trouble = kind !== 'clear';
  const tweak = STORY_TWEAK[kind];
  const count = marked(kind, preview, summary, groups);
  const base = { groups, used, hot: trouble, marked: 0 };
  // The first chapter always describes this moment, also when the story was held on to.
  const opening = status.kind === kind ? status : { title: { memory: 'Memory is getting tight', cpu: 'The processor is working hard', disk: 'Your Windows drive is almost full', heat: 'Your PC is running hot', clear: 'Your PC has room to work' }[kind], detail: `${percent(used)} of your ${copy.of} is in use.`, tone: trouble ? 'warn' : 'good' };

  const chapters = [{ id: 'now', nav: 'Now', title: opening.title, body: opening.detail, tone: opening.tone, scene: { ...base, view: 'tank', paint: 'level' } }];
  if (copy.problem) {
    const temperature = kind === 'heat' ? realTemperatures(intelligence.thermal).cpu : null;
    chapters.push({
      id: 'problem', nav: 'Problem', ...copy.problem(summary), tone: 'bad',
      figure: temperature !== null ? { value: Math.round(temperature), unit: '°C', label: 'processor temperature' } : { value: Math.round(used), unit: '%', label: `of your ${copy.of} in use` },
      scene: { ...base, view: 'close', paint: 'level' },
    });
  }
  if (copy.cause && groups.length) {
    chapters.push({ id: 'cause', nav: trouble ? 'Cause' : 'Where it goes', ...copy.cause(groups), apps: groups, scene: { ...base, view: 'towers', paint: 'groups' } });
  }
  chapters.push({
    id: 'solution', nav: trouble ? 'Fix' : 'More room', tone: 'good', ...solution(kind, tweak, preview, count),
    scene: { ...base, hot: false, view: 'lift', paint: 'plain', marked: Math.min(count, Math.round(used * 10)) },
  });
  if (outcome) {
    const result = resultOf(kind, tweak, outcome);
    chapters.push({ id: 'result', nav: 'Result', tone: 'good', ...result, scene: { ...base, hot: false, used: result.after ?? used, view: 'tank', paint: 'level' } });
  }
  return { kind, tweak: tweak ? getTweak(tweak) : null, chapters };
}

/** "Each block is 16 MB of your memory." */
export function describeBlock(kind, summary) {
  if (!summary || kind === 'loading') return '';
  if (kind === 'cpu' || kind === 'heat') return 'Each block is 0.1% of your processor.';
  const total = kind === 'disk' ? summary.disk_total_mb : summary.memory_total_mb;
  const amount = total ? formatMb(total / BLOCKS) : '0.1%';
  return `Each block is ${amount} of your ${COPY[kind].of}.`;
}
