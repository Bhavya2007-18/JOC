import { autonomyApi, errorMessage, processApi, systemApi } from '../api/client';
import useSystemStore from '../store/useSystemStore';
import { appName } from './format';
import { realTemperatures } from './status';

const store = () => useSystemStore.getState();

export const MODES = [
  { id: 'chill', name: 'Chill', detail: 'Quiet, cool and easy on the battery' },
  { id: 'smart', name: 'Smart', detail: 'Balanced for everyday use' },
  { id: 'beast', name: 'Beast', detail: 'Full speed, more heat and power' },
];

export async function changeMode(mode) {
  const { mode: previous, intelligence, confirm, notify, setState } = store();
  if (mode === previous || store().modePending) return;

  const thermal = intelligence?.thermal;
  const risky = thermal?.is_critical || String(intelligence?.thermal_prediction?.risk).toUpperCase() === 'CRITICAL';
  if (mode === 'beast' && risky && realTemperatures(thermal).cpu !== null) {
    const approved = await confirm({
      title: 'Your PC is already running hot',
      body: `The processor is at ${Math.round(thermal.temperature)} °C. Beast mode adds more heat, and JOC may switch it off again to protect the PC.`,
      action: 'Use Beast anyway',
      danger: true,
    });
    if (!approved) return;
  }

  setState({ mode, modePending: true });
  try {
    const { data } = await systemApi.setMode(mode);
    const active = data.mode || mode;
    const name = MODES.find((item) => item.id === active)?.name || active;
    if (data.previous_mode === undefined) throw new Error('JOC could not change the mode safely right now. Try again in a moment.');
    setState({ mode: active });
    if (data.success) notify('good', `${name} mode is on`);
    else notify('warn', `${name} mode is on, but Windows did not change the power plan. This PC may not have it.`);
  } catch (error) {
    setState({ mode: previous });
    notify('bad', errorMessage(error, error.message || 'Could not change the mode.'));
  } finally {
    setState({ modePending: false });
  }
}

export async function setAutopilot(enabled) {
  const { autopilotPractice: practice, confirm, notify, setState } = store();
  if (enabled && !practice) {
    const approved = await confirm({
      title: 'Turn on Autopilot?',
      body: 'When JOC is confident about a problem it acts without asking: it can lower the priority of an app, pause it, clear temporary files or close it. Unsaved work in a closed app is lost. Everything it does is listed in History.',
      action: 'Turn on Autopilot',
    });
    if (!approved) return;
  }
  try {
    const { data } = await autonomyApi.toggle(enabled);
    const active = data?.enabled ?? enabled;
    setState({ autopilot: active });
    notify('good', active ? `Autopilot is on${practice ? ', practice only' : ''}` : 'Autopilot is off');
  } catch (error) {
    notify('bad', errorMessage(error, 'Could not change Autopilot.'));
  }
}

/** Close an app after checking it can be closed and asking. Resolves to true when it closed. */
export async function closeApp(name, pid) {
  const { confirm, notify } = store();
  const app = appName(name);
  try {
    const { data: check } = await processApi.kill(pid, true);
    if (!check.success) {
      notify('warn', check.message || `${app} cannot be closed.`);
      return false;
    }
    const approved = await confirm({
      title: `Close ${app}?`,
      body: `JOC ends ${name} (process ${pid}) right away. Unsaved work in it is lost.`,
      action: `Close ${app}`,
      danger: true,
    });
    if (!approved) return false;
    const { data } = await processApi.kill(pid, false);
    notify(data.success ? 'good' : 'bad', data.success ? `${app} closed` : data.message || `${app} could not be closed.`);
    return Boolean(data.success);
  } catch (error) {
    notify('bad', errorMessage(error, `Could not close ${app}.`));
    return false;
  }
}

export async function undoAction(actionId) {
  const { notify } = store();
  try {
    const { data } = await systemApi.revertAction(actionId);
    notify('good', data.message || 'Undone');
    return true;
  } catch (error) {
    notify('bad', errorMessage(error, 'Could not undo this.'));
    return false;
  }
}

/** Save the session report: a native dialog in the app, a download in a browser. */
export async function saveReport(report) {
  const { notify } = store();
  const bridge = window.pywebview?.api?.save_report;
  if (bridge) {
    try {
      if (await bridge(report)) notify('good', 'Report saved');
    } catch {
      notify('bad', 'The report could not be saved there. Try another folder.');
    }
    return;
  }
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'joc-report.json';
  link.click();
  URL.revokeObjectURL(url);
}
