const RATE_UNITS = ['B/s', 'KB/s', 'MB/s', 'GB/s'];
const SIZE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB'];

function scale(value, units) {
  let amount = Math.max(0, Number(value) || 0);
  let unit = 0;
  while (amount >= 1024 && unit < units.length - 1) {
    amount /= 1024;
    unit += 1;
  }
  return [unit === 0 ? String(Math.round(amount)) : amount.toFixed(1), units[unit]];
}

/** 1536 -> ["1.5", "KB/s"] */
export const splitRate = (bytesPerSecond) => scale(bytesPerSecond, RATE_UNITS);
export const formatRate = (bytesPerSecond) => splitRate(bytesPerSecond).join(' ');
export const formatBytes = (bytes) => scale(bytes, SIZE_UNITS).join(' ');
export const formatMb = (megabytes) => formatBytes((Number(megabytes) || 0) * 1024 * 1024);

/** 3725 -> "1 h 2 min" */
export function formatDuration(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0));
  if (total < 60) return `${total} s`;
  const minutes = Math.floor(total / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? `${hours} h ${minutes % 60} min` : `${Math.floor(hours / 24)} days`;
}

/** Seconds, milliseconds or an ISO string -> Date, or null. */
export function toDate(value) {
  if (value === null || value === undefined || value === '') return null;
  const date = new Date(typeof value === 'number' && value < 1e11 ? value * 1000 : value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** Today as a time, other days with the date. */
export function formatWhen(value, now = new Date()) {
  const date = toDate(value);
  if (!date) return 'Unknown time';
  const time = date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  if (date.toDateString() === now.toDateString()) return time;
  return `${date.toLocaleDateString([], { day: 'numeric', month: 'short' })}, ${time}`;
}

/** kill_process -> "Kill process" */
export function humanize(name) {
  const text = String(name || '').replace(/_/g, ' ').trim().toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** ["a", "b", "c", "d"] -> "a, b and 2 more" */
export function listNames(names, limit = 3) {
  const unique = [...new Set(names.filter(Boolean))];
  if (unique.length > limit) return `${unique.slice(0, limit - 1).join(', ')} and ${unique.length - limit + 1} more`;
  if (unique.length < 2) return unique.join('');
  return `${unique.slice(0, -1).join(', ')} and ${unique.at(-1)}`;
}

const APP_NAMES = {
  brave: 'Brave', chrome: 'Chrome', code: 'VS Code', discord: 'Discord', explorer: 'Windows Explorer', firefox: 'Firefox',
  memcompression: 'Memory compression', msedge: 'Microsoft Edge', msedgewebview2: 'Edge WebView', msmpeng: 'Microsoft Defender',
  node: 'Node.js', onedrive: 'OneDrive', python: 'Python', pythonw: 'Python', searchhost: 'Windows Search',
  searchindexer: 'Windows Search indexer', spotify: 'Spotify', svchost: 'Windows service', dwm: 'Windows desktop', system: 'Windows', joc_sentinel: 'JOC',
};
/** "msedge.exe" -> "Microsoft Edge"; names we do not know keep their own spelling. */
export function appName(name) {
  const bare = String(name || 'Unknown app').replace(/\.exe$/i, '');
  return APP_NAMES[bare.toLowerCase()] || bare;
}
export const plural = (count, one, many = `${one}s`) => `${count.toLocaleString()} ${count === 1 ? one : many}`;
