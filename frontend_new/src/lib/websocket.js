import useSystemStore from '../store/useSystemStore';

let ws = null;
let retryTimer = null;
let retryDelay = 1000;
const MAX_RETRY_DELAY = 10000;

function toEvent(data) {
  const at = Number(data?.timestamp) > 0 ? Number(data.timestamp) * 1000 : Date.now();
  const kind = String(data?.event_type || data?.severity || 'info').toLowerCase();
  const tone = /warn|critical|red/.test(kind) ? 'warning' : /success|blue/.test(kind) ? 'success' : 'info';
  return {
    id: `w-${data?.id ?? at}`,
    at,
    message: data?.message || data?.action || data?.title || 'Update',
    type: tone,
  };
}

export function handleMessage(message) {
  const store = useSystemStore.getState();
  if (message.type === 'state_update') {
    const mode = String(message.data?.mode || '').toLowerCase();
    if (mode && mode !== store.mode && !store.modePending) store.setState({ mode });
  } else if (message.type === 'intelligence_update') {
    store.setIntelligence(message.data);
  } else if (message.type === 'autonomy_update') {
    const enabled = message.data?.enabled;
    if (typeof enabled === 'boolean' && enabled !== store.autopilot) store.setState({ autopilot: enabled });
  } else if (message.type === 'event') {
    store.addEvent(toEvent(message.data));
  }
}

export function connectWebSocket() {
  if (ws) return;
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  const host = import.meta.env.DEV ? 'localhost:8000' : window.location.host;
  const socket = new WebSocket(`${protocol}://${host}/api/ws/live`);
  ws = socket;

  socket.onopen = () => {
    retryDelay = 1000;
    useSystemStore.setState({ connected: true });
  };
  socket.onmessage = (event) => {
    try {
      handleMessage(JSON.parse(event.data));
    } catch (error) {
      console.error('Could not read a live update:', error);
    }
  };
  socket.onclose = () => {
    if (ws !== socket) return; // closed on purpose
    ws = null;
    useSystemStore.setState({ connected: false });
    retryTimer = setTimeout(connectWebSocket, retryDelay);
    retryDelay = Math.min(retryDelay * 2, MAX_RETRY_DELAY);
  };
}

export function disconnectWebSocket() {
  clearTimeout(retryTimer);
  const socket = ws;
  ws = null;
  socket?.close();
}
