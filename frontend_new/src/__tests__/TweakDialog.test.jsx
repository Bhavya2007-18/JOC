import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { autonomyApi, systemApi, tweakApi } from '../api/client';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { TweakDialog } from '../components/TweakDialog';
import { setAutopilot } from '../lib/actions';
import useSystemStore from '../store/useSystemStore';

const answer = (result) => ({ data: { action_id: 'a1', result: { status: 'success', effects: { raw: { processes_killed: [{ name: 'Discord.exe' }] } }, ...result } } });
const button = (name) => screen.getByRole('button', { name });

beforeEach(() => useSystemStore.setState({ tweakId: 'gaming_boost', toasts: [] }));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('TweakDialog', () => {
  it('previews first, applies only when asked, then offers undo', async () => {
    const run = vi.spyOn(tweakApi, 'run').mockImplementation(async (id, { dryRun }) => answer({ simulated: dryRun, summary: 'Ready to play' }));
    const revert = vi.spyOn(systemApi, 'revertAction').mockResolvedValue({ data: { message: 'Restored' } });
    render(<TweakDialog />);
    expect(button('Apply').disabled).toBe(true);
    expect(await screen.findByText('Will be closed')).toBeTruthy();
    expect(run.mock.calls).toEqual([['gaming_boost', { dryRun: true }]]);

    fireEvent.click(button('Apply'));
    expect(await screen.findByText('Ready to play')).toBeTruthy();
    expect(run).toHaveBeenLastCalledWith('gaming_boost', { dryRun: false });

    await act(async () => fireEvent.click(button('Undo')));
    expect(revert).toHaveBeenCalledWith('a1');
    expect(useSystemStore.getState().tweakId).toBe(null);
  });

  it('keeps the dialog open and says why when nothing was changed', async () => {
    vi.spyOn(tweakApi, 'run').mockImplementation(async (id, { dryRun }) => answer(dryRun ? { simulated: true } : { status: 'failed', message: 'Windows refused' }));
    render(<TweakDialog />);
    await screen.findByText('Will be closed');
    fireEvent.click(button('Apply'));
    expect((await screen.findByRole('alert')).textContent).toContain('Windows refused');
  });

  it('does not offer undo for something permanent', async () => {
    useSystemStore.setState({ tweakId: 'clean_ram' });
    vi.spyOn(tweakApi, 'run').mockImplementation(async (id, { dryRun }) => answer({ simulated: dryRun, summary: 'Freed' }));
    render(<TweakDialog />);
    await screen.findByText('Will be closed');
    fireEvent.click(button('Apply'));
    await screen.findByText('Freed');
    expect(screen.queryByRole('button', { name: 'Undo' })).toBe(null);
  });
});

describe('ConfirmDialog', () => {
  it('resolves with the answer', async () => {
    render(<ConfirmDialog />);
    let result;
    act(() => { result = useSystemStore.getState().confirm({ title: 'Close it?', body: 'Really', action: 'Close it' }); });
    fireEvent.click(button('Cancel'));
    expect(await result).toBe(false);
  });
});

describe('Autopilot', () => {
  it('asks first only when it will really act', async () => {
    const toggle = vi.spyOn(autonomyApi, 'toggle').mockResolvedValue({ data: { enabled: true } });
    useSystemStore.setState({ autopilotPractice: true });
    await setAutopilot(true);
    expect(toggle).toHaveBeenCalledTimes(1);
    useSystemStore.setState({ autopilotPractice: false });
    const pending = setAutopilot(true);
    expect(useSystemStore.getState().confirmation.title).toBe('Turn on Autopilot?');
    useSystemStore.getState().confirmation.answer(false);
    await pending;
    expect(toggle).toHaveBeenCalledTimes(1);
  });
});
