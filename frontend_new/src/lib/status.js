import { appName, listNames } from './format';

/** The temperature worth trusting: a real sensor, never JOC's estimate from load. */
export function realTemperatures(thermal) {
  const cpu = thermal && thermal.confidence !== 'low' && Number.isFinite(thermal.temperature) ? thermal.temperature : null;
  const gpu = Number.isFinite(thermal?.gpu_temperature) ? thermal.gpu_temperature : null;
  return { cpu, gpu };
}

/** "chrome uses 31% of your memory, more than any other app." */
function describeMemory(report) {
  const [top] = report?.snapshot_summary?.top_memory_apps || [];
  return top ? `${appName(top.name)} uses ${Math.round(top.memory_percent)}% of your memory, more than any other app.` : '';
}

/** One sentence about the PC, and the tweak that helps most. */
export function describeSystem(intelligence) {
  const report = intelligence?.diagnostic_report;
  if (!report) {
    return { kind: 'loading', tone: 'idle', title: 'Taking the first reading', detail: 'JOC checks your PC every five seconds.', tweakId: null };
  }
  const { cpu_percent: cpu = 0, memory_percent: memory = 0, disk_percent: disk = 0 } = report.snapshot_summary || {};
  const thermal = intelligence.thermal;
  const busiest = () => {
    const issue = report.issues?.find((item) => item.id === 'HIGH_CPU');
    const busy = report.snapshot_summary?.top_cpu_apps?.slice(0, 1) || issue?.affected_processes || [];
    const names = [...new Set(busy.map((process) => appName(process.name)))];
    return names.length ? `${listNames(names)} ${names.length === 1 ? 'is' : 'are'} using the most.` : '';
  };

  if (thermal?.is_critical && realTemperatures(thermal).cpu !== null) {
    return { kind: 'heat', tone: 'bad', title: 'Your PC is running hot', detail: `The processor is at ${Math.round(thermal.temperature)} °C. Chill mode lowers the load.`, tweakId: null };
  }
  if (memory >= 90) {
    return { kind: 'memory', tone: 'bad', title: 'Memory is almost full', detail: `${describeMemory(report)} Apps can slow down until some is freed.`.trim(), tweakId: 'clean_ram' };
  }
  if (cpu >= 90) {
    return { kind: 'cpu', tone: 'bad', title: 'The processor is at its limit', detail: `${busiest()} Everything else has to wait.`.trim(), tweakId: 'performance_boost' };
  }
  if (disk >= 90) {
    return { kind: 'disk', tone: 'bad', title: 'Your Windows drive is almost full', detail: 'Windows needs free space to run well. Clearing temporary files is the quickest gain.', tweakId: 'disk_cleanup' };
  }
  if (memory >= 80) {
    return { kind: 'memory', tone: 'warn', title: 'Memory is getting tight', detail: describeMemory(report) || 'There is room, but not much.', tweakId: 'clean_ram' };
  }
  if (cpu >= 75) {
    return { kind: 'cpu', tone: 'warn', title: 'The processor is working hard', detail: busiest() || 'This is normal during heavy work.', tweakId: 'performance_boost' };
  }
  return { kind: 'clear', tone: 'good', title: 'Your PC has room to work', detail: 'Processor, memory and storage are all within comfortable limits.', tweakId: null };
}

const ISSUE_TEXT = {
  CPU_ANOMALY: ['Processor use jumped', 'It is well above what is usual for this PC.'],
  MEMORY_ANOMALY: ['Memory use jumped', 'It is well above what is usual for this PC.'],
  HIGH_CPU: ['Processor use is high'],
  CPU_SUSTAINED_HIGH: ['The processor has been busy for a while', 'This is more than a short spike.'],
  HIGH_MEMORY: ['Memory is filling up'],
  MEMORY_LEAK_PATTERN: ['Memory use keeps growing', 'An app may be holding on to memory it no longer needs.'],
  HIGH_DISK_USAGE: ['The Windows drive is filling up', 'Clearing temporary files is the quickest gain.'],
  DISK_IO_PRESSURE: ['The drive is very busy'],
  HIGH_GPU_USAGE: ['The graphics card is working hard'],
  NETWORK_ANOMALY: ['Unusual network traffic'],
  HIGH_PROCESS_COUNT: ['Many apps run in the background', 'Fewer startup apps means fewer of them.'],
  STARTUP_LOAD: ['Apps that start with Windows are slowing you down', 'You can stop them starting and bring them back any time.'],
  HIGH_SERVICE_COUNT: ['Many Windows services are running', 'Some of them are optional.'],
  HEAVY_SERVICES: ['Heavy background services', 'Lowering their priority leaves more for your apps.'],
};

/** Plain wording for a diagnostic issue. */
export function describeIssue(issue, report) {
  const [title, detail] = ISSUE_TEXT[issue.id] || [issue.title, issue.explanation];
  const names = listNames((issue.affected_processes || []).map((process) => appName(process.name)));
  if (issue.id === 'HIGH_MEMORY' && describeMemory(report)) return { title, detail: describeMemory(report) };
  return { title, detail: detail || (names ? `Using the most: ${names}.` : issue.cause) };
}

const SEVERITY = { high: 0, critical: 0, medium: 1, low: 2 };
export const bySeverity = (a, b) => (SEVERITY[a.severity] ?? 1) - (SEVERITY[b.severity] ?? 1);
