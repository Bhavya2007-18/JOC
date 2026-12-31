import axios from 'axios';

const API_BASE = import.meta.env.DEV
  ? 'http://localhost:8000'
  : window.location.origin;

const api = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

async function wrapRequest(fn) {
  try {
    const res = await fn();
    return {
      status: 'success',
      data: res.data,
      message: '',
    };
  } catch (err) {
    const message =
      err.response?.data?.message ||
      err.response?.data?.detail ||
      err.message ||
      'Request failed';
    return {
      status: 'error',
      data: null,
      message,
    };
  }
}

export const systemApi = {
  getStats: () => api.get('/system/stats'),
  getProcesses: (limit = 10) => api.get(`/system/processes?limit=${limit}`),
  analyze: () => api.get('/analyze'),
  fix: (action, target, pid, dryRun = false) => {
    const payload = { action, dry_run: dryRun };

    if (action === 'kill_process') {
      if (pid !== undefined && pid !== null) payload.pid = pid;
      if (target) payload.target = target;
    } else {
      payload.target = target;
      if (pid !== undefined && pid !== null) {
        payload.pid = pid;
      }
    }

    return api.post('/fix', payload);
  },
  safeAnalyze: () => wrapRequest(() => api.get('/analyze')),
  getActionHistory: () => api.get('/action/history'),
  revertAction: (actionId) =>
    api.post('/action/revert', { action_id: actionId }),
  getTimeline: (limit = 50) => api.get(`/system/timeline?limit=${limit}`),
  rollbackAction: (rollbackId) => api.post('/action/rollback_intercept', { rollback_id: rollbackId }),
  setMode: (mode) => api.post('/system/mode', { mode }),
  getMode: () => api.get('/system/mode'),
  getThermalState: async () => {
    try {
      return await api.get('/api/thermal/state');
    } catch (_) {
      const full = await api.get('/intelligence/full');
      return { data: full.data?.thermal || null };
    }
  },
  getThermalPrediction: async () => {
    try {
      return await api.get('/api/thermal/prediction');
    } catch (_) {
      const full = await api.get('/intelligence/full');
      return { data: full.data?.thermal_prediction || null };
    }
  },
};

export const intelligenceApi = {
  logState: () => api.post('/intelligence/log'),
  getPatterns: (windowMinutes = 60) => api.get(`/intelligence/patterns?window_minutes=${windowMinutes}`),
  getAnomalies: (windowMinutes = 60) => api.get(`/intelligence/anomalies?window_minutes=${windowMinutes}`),
  getDecisions: (windowMinutes = 60) => api.get(`/intelligence/decisions?window_minutes=${windowMinutes}`),
  safePatterns: (windowMinutes = 60) => wrapRequest(() => api.get(`/intelligence/patterns?window_minutes=${windowMinutes}`)),
  safeAnomalies: (windowMinutes = 60) => wrapRequest(() => api.get(`/intelligence/anomalies?window_minutes=${windowMinutes}`)),
  safeDecisions: (windowMinutes = 60) => wrapRequest(() => api.get(`/intelligence/decisions?window_minutes=${windowMinutes}`)),
  getForecast: () => api.get('/intelligence/prediction'),
  getCausalGraph: () => api.get('/intelligence/causal-graph'),
  getPattern: () => api.get('/intelligence/pattern'),
  getLearning: () => api.get('/intelligence/learning'),
  getETW: () => api.get('/intelligence/etw'),
};

export const optimizerApi = {
  boost: (payload) => api.post('/optimize/boost', payload),
  cleanup: (payload) => api.post('/optimize/cleanup', payload),
  getSuggestions: (cpuThreshold = 30, maxProcesses = 10) =>
    api.get(`/optimize/suggestions?cpu_threshold=${cpuThreshold}&max_processes=${maxProcesses}`),
  processAction: {
    kill: (pid, dryRun = false) => api.post('/process/kill', { pid, dry_run: dryRun }),
    priority: (pid, priority, dryRun = false) => api.post('/process/priority', { pid, priority, dry_run: dryRun }),
    suspend: (pid, dryRun = false) => api.post('/process/suspend', { pid, dry_run: dryRun }),
    resume: (pid, dryRun = false) => api.post('/process/resume', { pid, dry_run: dryRun }),
  },
  listTweaks: () => api.get('/tweak/list'),
  executeTweak: (tweakName, { dryRun = false, confirmHighRisk = false } = {}) =>
    api.post('/tweak/execute', { tweak_name: tweakName, dry_run: dryRun, confirm_high_risk: confirmHighRisk }),
  suggestTweak: () => api.get('/tweak/suggest'),
  revertAction: (actionId) => api.post('/action/revert', { action_id: actionId }),
  safeBoost: (payload) => wrapRequest(() => api.post('/optimize/boost', payload)),
  safeCleanup: (payload) => wrapRequest(() => api.post('/optimize/cleanup', payload)),
};

export const simulationApi = {
  run: (payload) => api.post('/simulate/run', payload, { timeout: 300000 }),
  getReport: (id) => api.get(`/simulation/${id}`),
  getHistory: () => api.get('/simulation/history'),
  stop: (reason) => api.post('/simulate/stop', { reason }),
};

export const storageApi = {
  scan: (params) => api.get('/scan', { params }),
  cleanup: (type, { confirm = true, dryRun = false } = {}) =>
    api.post('/cleanup', { type, confirm, dry_run: dryRun }),
  analysis: (params) => api.get('/storage/analysis', { params }),
};

export const autonomyApi = {
  getStatus: () => api.get('/autonomy/status'),
  getAuditHistory: (limit = 100) => api.get(`/autonomy/audit/history?limit=${limit}`),
  enable: () => api.post('/autonomy/enable'),
  disable: () => api.post('/autonomy/disable'),
  toggle: (enabled) => api.post('/autonomy/toggle', { enabled }),
};

export const securityApi = {
  analyze: () => api.get('/security/analyze'),
  startMonitor: () => api.post('/security/monitor/start'),
  stopMonitor: () => api.post('/security/monitor/stop'),
  setInterval: (interval) => api.post('/security/monitor/set-interval', { interval }),
  getStatus: () => api.get('/security/monitor/status'),
  getHealth: () => api.get('/security/monitor/health'),
  getAlerts: (limit = 20) => api.get(`/security/alerts?limit=${limit}`),
  getLogs: (limit = 20) => api.get(`/security/logs?limit=${limit}`),
};

export const reportApi = {
  getSessionReport: () => api.get('/report/'),
  exportReport: () => {
    window.open(`${API_BASE}/report/export`, '_blank');
  },
};

export default api;
