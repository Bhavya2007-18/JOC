import axios from 'axios';

const API_BASE = import.meta.env.DEV ? 'http://localhost:8000' : window.location.origin;

const api = axios.create({ baseURL: API_BASE, timeout: 30000 });

/** The most useful sentence we can show for a failed request. */
export function errorMessage(error, fallback = 'Something went wrong. Try again.') {
  const data = error?.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (typeof data?.message === 'string') return data.message;
  if (error?.code === 'ECONNABORTED') return 'JOC took too long to answer. Try again.';
  if (error?.code === 'ERR_NETWORK') return 'JOC is not responding. Restart the app if this continues.';
  return fallback;
}

export const systemApi = {
  getStats: () => api.get('/system/stats'),
  getProcesses: (limit) => api.get('/system/processes', { params: { limit } }),
  fix: (action, target, pid) => api.post('/fix', { action, target, pid, dry_run: false }),
  getActionHistory: () => api.get('/action/history'),
  revertAction: (actionId) => api.post('/action/revert', { action_id: actionId }),
  getUsage: (minutes) => api.get('/system/usage', { params: { minutes } }),
  getTimeline: (limit = 100) => api.get('/system/timeline', { params: { limit } }),
  getMode: () => api.get('/system/mode'),
  setMode: (mode) => api.post('/system/mode', { mode }),
};

export const processApi = {
  kill: (pid, dryRun) => api.post('/process/kill', { pid, dry_run: dryRun }),
  priority: (pid, priority) => api.post('/process/priority', { pid, priority, dry_run: false }),
  suspend: (pid) => api.post('/process/suspend', { pid, dry_run: false }),
  resume: (pid) => api.post('/process/resume', { pid, dry_run: false }),
};

export const intelligenceApi = {
  getFull: () => api.get('/intelligence/full'),
  getLearning: () => api.get('/intelligence/learning'),
};

export const tweakApi = {
  list: () => api.get('/tweak/list'),
  suggest: () => api.get('/tweak/suggest'),
  // The user has already seen the preview, which is what the high-risk check asks for.
  run: (id, { dryRun }) =>
    api.post('/tweak/execute', { tweak_name: id, dry_run: dryRun, confirm_high_risk: !dryRun }, { timeout: 180000 }),
};

export const simulationApi = {
  run: (payload) => api.post('/simulate/run', payload, { timeout: 330000 }),
  getReport: (id) => api.get(`/simulation/${id}`),
  getHistory: () => api.get('/simulation/history'),
  stop: (reason) => api.post('/simulate/stop', { reason }),
};

export const storageApi = {
  // Scanning and hashing a whole profile can take close to a minute.
  scan: (path) => api.get('/scan', { params: { path }, timeout: 120000 }),
  // Moves exactly these files to the Recycle Bin. Ask the user before calling this.
  recycle: (type, paths) =>
    api.post('/cleanup', { type, paths, confirm: true, dry_run: false }, { timeout: 120000 }),
};

export const autonomyApi = {
  getStatus: () => api.get('/autonomy/status'),
  getAuditHistory: (limit = 100) => api.get('/autonomy/audit/history', { params: { limit } }),
  toggle: (enabled) => api.post('/autonomy/toggle', { enabled }),
};

export const securityApi = {
  analyze: () => api.get('/security/analyze', { timeout: 60000 }),
  startMonitor: () => api.post('/security/monitor/start'),
  stopMonitor: () => api.post('/security/monitor/stop'),
  setInterval: (interval) => api.post('/security/monitor/set-interval', { interval }),
  getHealth: () => api.get('/security/monitor/health'),
  getAlerts: (limit) => api.get('/security/alerts', { params: { limit } }),
  getLogs: (limit) => api.get('/security/logs', { params: { limit } }),
};

export const reportApi = {
  getSessionReport: () => api.get('/report/'),
};
