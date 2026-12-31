import { beforeEach, describe, expect, it } from 'vitest';
import { formatDuration, formatRate, listNames } from '../lib/format';
import { timeTicks, toSegments } from '../lib/series';
import { describeSystem, realTemperatures } from '../lib/status';
import { describeEffects } from '../lib/tweaks';
import { handleMessage } from '../lib/websocket';
import useSystemStore, { addSample, DIAL_SLOTS } from '../store/useSystemStore';
import { fromTimeline, mergeEvents } from '../utils/events';

const report = (summary, extra = {}) => ({ diagnostic_report: { timestamp: 1, snapshot_summary: summary, issues: [], ...extra } });

describe('format', () => {
  it.each([
    [undefined, '0 B/s'],
    [512, '512 B/s'],
    [1536, '1.5 KB/s'],
    [5 * 1024 * 1024, '5.0 MB/s'],
  ])('rate %s -> %s', (input, expected) => expect(formatRate(input)).toBe(expected));

  it('shortens lists and durations', () => {
    expect(listNames(['a', 'b', 'c', 'd'])).toBe('a, b and 2 more');
    expect(listNames(['a', 'a', 'b'])).toBe('a and b');
    expect(formatDuration(3725)).toBe('1 h 2 min');
  });
});

describe('mergeEvents', () => {
  it('keeps local events and orders everything newest first', () => {
    const stored = fromTimeline({ timestamp: 100, message: 'stored', severity: 'warning' });
    const merged = mergeEvents([{ id: 'l-1', at: 200_000, message: 'local' }], [stored]);
    expect(merged.map((event) => event.message)).toEqual(['local', 'stored']);
    expect(merged[1]).toMatchObject({ type: 'warning', at: 100_000 });
  });
});

describe('fromTimeline', () => {
  it.each([
    ['system tweak: clean_ram', { action: 'system_tweak', target: 'clean_ram' }, 'Free up memory'],
    ['system tweak: gaming_boost', { action: 'system_tweak', target: 'gaming_boost', undo: true }, 'Undid Gaming boost'],
    ['system tweak: 42', { action: 'system_tweak', target: '42', name: 'msedge.exe', operation: 'suspend' }, 'Paused Microsoft Edge'],
    ['kill process: chrome.exe failed', { action: 'kill_process', target: 'chrome.exe' }, 'Closed Chrome: did not work'],
    ['Simulated system tweak: clean_ram', {}, 'Free up memory (practice run)'],
    ['Unusual load: suspicious', {}, 'The PC is busier than usual'],
    ['Load is back to normal', { cpu: 3 }, 'Load is back to normal'],
  ])('%s', (message, metadata, expected) => expect(fromTimeline({ timestamp: 1, message, metadata }).message).toBe(expected));
});

describe('dial samples', () => {
  it('adds each reading once and wraps around the dial', () => {
    let samples = [];
    for (let at = 1000; at < 1000 + 5 * (DIAL_SLOTS + 3); at += 5) {
      samples = addSample(samples, { at, cpu: 10, memory: 20 });
      samples = addSample(samples, { at: at + 0.4, cpu: 10, memory: 20 }); // the same reading, seen twice
    }
    expect(samples).toHaveLength(DIAL_SLOTS);
    expect(new Set(samples.map((sample) => sample.slot)).size).toBe(DIAL_SLOTS);
  });
});

describe('describeSystem', () => {
  it('names the app behind full memory and offers the matching tweak', () => {
    const top_memory_apps = [{ name: 'chrome.exe', processes: 30, memory_percent: 31.4 }];
    const status = describeSystem(report({ cpu_percent: 10, memory_percent: 93, disk_percent: 50, top_memory_apps }));
    expect(status).toMatchObject({ tone: 'bad', tweakId: 'clean_ram' });
    expect(status.detail).toContain('Chrome uses 31% of your memory');
  });

  it('is calm when there is room', () => {
    expect(describeSystem(report({ cpu_percent: 10, memory_percent: 50, disk_percent: 50 })).tone).toBe('good');
  });

  it('never shows an estimated temperature as a reading', () => {
    expect(realTemperatures({ temperature: 60, confidence: 'low', gpu_temperature: null })).toEqual({ cpu: null, gpu: null });
  });
});

describe('charts', () => {
  const at = (time) => ({ at: time, cpu: 10, memory: 20 });
  it('does not draw a line across the time JOC was closed', () => {
    expect(toSegments([at(0), at(60), at(120), at(9000), at(9060)]).map((run) => run.length)).toEqual([3, 2]);
    // Minutes apart in the past and seconds apart just now is still one line.
    expect(toSegments([at(0), at(60), at(120), at(125), at(130), at(135)])).toHaveLength(1);
  });
  it('keeps a small number of points and labels', () => {
    const points = Array.from({ length: 5000 }, (_, index) => at(index * 10));
    expect(toSegments(points).flat().length).toBeLessThanOrEqual(240);
    expect(timeTicks(0, 86400, 6).length).toBeLessThanOrEqual(6);
  });
});

describe('describeEffects', () => {
  it('says what a preview would do and what a run did', () => {
    const effects = { raw: { processes_killed: [{ name: 'Discord.exe' }], freed_mb: 2048 } };
    expect(describeEffects({ simulated: true, effects }).map((fact) => fact.label)).toEqual(['Will be closed', 'Can be freed']);
    expect(describeEffects({ simulated: false, effects }).map((fact) => fact.value)).toEqual(['1 app', '2.0 GB']);
  });
});

describe('live updates', () => {
  beforeEach(() => useSystemStore.setState({ mode: 'smart', modePending: false, autopilot: null }));

  it('follows the mode, except while the user is changing it', () => {
    handleMessage({ type: 'state_update', data: { mode: 'BEAST' } });
    expect(useSystemStore.getState().mode).toBe('beast');
    useSystemStore.setState({ mode: 'chill', modePending: true });
    handleMessage({ type: 'state_update', data: { mode: 'BEAST' } });
    expect(useSystemStore.getState().mode).toBe('chill');
  });

  it('follows Autopilot', () => {
    handleMessage({ type: 'autonomy_update', data: { enabled: true } });
    expect(useSystemStore.getState().autopilot).toBe(true);
  });
});
