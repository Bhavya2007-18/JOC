import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { tweakApi } from '../api/client';
import { Story } from '../components/Story';
import { buildStory, shareBlocks } from '../lib/story';
import useSystemStore from '../store/useSystemStore';

vi.mock('../three/blocks', () => ({ createScene: () => { throw new Error('no WebGL here'); } }));

const reading = (summary) => ({
  diagnostic_report: {
    timestamp: 1,
    snapshot_summary: {
      cpu_percent: 20, memory_percent: 50, disk_percent: 50, memory_total_mb: 16000, disk_total_mb: 500000,
      top_memory_apps: [{ name: 'chrome.exe', processes: 30, memory_percent: 25 }, { name: 'Code.exe', processes: 8, memory_percent: 10 }],
      top_cpu_apps: [{ name: 'chrome.exe', processes: 30, cpu_percent: 40 }],
      ...summary,
    },
  },
});
const preview = (raw) => ({ simulated: true, effects: { raw } });
const ids = (story) => story.chapters.map((chapter) => chapter.id);
const chapter = (story, id) => story.chapters.find((item) => item.id === id);

describe('shareBlocks', () => {
  it('uses one block for each tenth of a percent, and puts the remainder last', () => {
    expect(shareBlocks(50, [{ id: 'a', share: 25 }, { id: 'b', share: 10 }])).toEqual([{ id: 'a', count: 250 }, { id: 'b', count: 100 }, { id: 'rest', count: 150 }]);
  });
  it('never uses more blocks than are in use', () => {
    const counts = shareBlocks(20, [{ id: 'a', share: 15 }, { id: 'b', share: 15 }]);
    expect(counts.reduce((sum, item) => sum + item.count, 0)).toBe(200);
  });
});

describe('buildStory', () => {
  it('goes from the problem to the fix, and shows a result only after applying', () => {
    const now = reading({ memory_percent: 92 });
    expect(ids(buildStory('memory', now))).toEqual(['now', 'problem', 'cause', 'solution']);
    const done = buildStory('memory', now, { outcome: { result: { status: 'success', effects: { raw: { freed_mb: 1600, memory_before_percent: 92, memory_after_percent: 82 } } } } });
    expect(ids(done).at(-1)).toBe('result');
    expect(chapter(done, 'result').scene.used).toBe(82);
  });
  it('lifts exactly as many blocks as the preview says can come back', () => {
    const story = buildStory('memory', reading({ memory_percent: 92 }), { preview: preview({ freed_mb: 1600 }) });
    expect(chapter(story, 'solution').scene.marked).toBe(100); // 1,600 of 16,000 MB
    expect(chapter(story, 'solution').title).toBe('Win back about 1.6 GB');
  });
  it('says so when there is nothing to win back', () => {
    expect(chapter(buildStory('memory', reading({ memory_percent: 92 }), { preview: preview({ freed_mb: 0 }) }), 'solution').empty).toBe(true);
    expect(chapter(buildStory('cpu', reading({ cpu_percent: 95 }), { preview: preview({ processes_lowered: [] }) }), 'solution').empty).toBe(true);
  });
  it('does not invent a cause it cannot measure', () => {
    expect(ids(buildStory('disk', reading({ disk_percent: 95 })))).toEqual(['now', 'problem', 'solution']);
    expect(ids(buildStory('memory', reading({ memory_percent: 92, top_memory_apps: [] })))).not.toContain('cause');
  });
  it('has no problem to tell when all is well', () => {
    expect(ids(buildStory('clear', reading()))).toEqual(['now', 'cause', 'solution']);
    expect(ids(buildStory('loading', null))).toEqual(['now']);
  });
});

describe('Story', () => {
  let show;
  beforeEach(() => {
    vi.stubGlobal('IntersectionObserver', class {
      constructor(callback) { show = (index) => act(() => callback([{ isIntersecting: true, target: { dataset: { index } } }])); }
      observe() {}
      disconnect() {}
    });
    Element.prototype.scrollIntoView = vi.fn();
    useSystemStore.setState({ intelligence: reading({ memory_percent: 92 }) });
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('checks the fix only once the story is under way, and changes nothing until asked', async () => {
    const run = vi.spyOn(tweakApi, 'run').mockImplementation(async (id, { dryRun }) => ({ data: { action_id: 'a1', result: { status: 'success', ...preview({ freed_mb: 1600, memory_before_percent: 92, memory_after_percent: 82 }), simulated: dryRun } } }));
    render(<MemoryRouter><Story onDetails={() => {}} /></MemoryRouter>);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Memory is almost full');
    expect(run).not.toHaveBeenCalled();

    show(1);
    const apply = await screen.findByRole('button', { name: 'Free up memory' });
    expect(run.mock.calls).toEqual([['clean_ram', { dryRun: true }]]);

    fireEvent.click(apply);
    expect(await screen.findByText('1.6 GB back')).toBeTruthy();
    expect(run).toHaveBeenLastCalledWith('clean_ram', { dryRun: false });
  });

  it('keeps its subject while the user is in the middle of it', () => {
    vi.spyOn(tweakApi, 'run').mockReturnValue(new Promise(() => {}));
    render(<MemoryRouter><Story onDetails={() => {}} /></MemoryRouter>);
    show(2);
    act(() => useSystemStore.setState({ intelligence: reading({ memory_percent: 60 }) }));
    expect(screen.getByRole('heading', { name: 'Chrome takes the most' })).toBeTruthy();
    show(0);
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Your PC has room to work');
  });
});
