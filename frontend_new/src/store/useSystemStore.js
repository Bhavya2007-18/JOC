import { create } from 'zustand';

/** Five minutes of readings, one every five seconds: one full turn of the dial. */
export const DIAL_SLOTS = 60;

function savedTheme() {
  try {
    return localStorage.getItem('joc-theme') || 'system';
  } catch {
    return 'system';
  }
}

export const toSample = (row) => ({ at: row.timestamp, cpu: row.cpu_percent || 0, memory: row.memory_percent || 0 });

/** Add a reading if it is new. Each one gets the next slot around the dial. */
export function addSample(samples, sample) {
  const last = samples.at(-1);
  // Readings are five seconds apart: anything closer is one we already have.
  if (!sample?.at || (last && sample.at - last.at < 2)) return samples;
  const slot = last ? (last.slot + 1) % DIAL_SLOTS : Math.floor(sample.at / 5) % DIAL_SLOTS;
  return [...samples, { ...sample, slot }].slice(-DIAL_SLOTS);
}

let nextToastId = 1;

const useSystemStore = create((set, get) => ({
  connected: false,
  mode: 'smart',
  autopilot: null, // null until known
  autopilotPractice: true, // it only notes what it would do (JOC_DRY_RUN)
  theme: savedTheme(),
  intelligence: null,
  samples: [],
  events: [], // raised while the app is open; stored ones come from the timeline
  toasts: [],
  tweakId: null, // tweak open in the preview dialog
  confirmation: null,

  setState: (data) => set(data),

  setIntelligence: (payload) => {
    // The server repeats the same reading every second; a new one arrives every five.
    const report = payload?.diagnostic_report;
    if (report?.timestamp && report.timestamp === get().intelligence?.diagnostic_report?.timestamp) return;
    set((state) => ({ intelligence: payload, samples: addSample(state.samples, toSample({ timestamp: report?.timestamp, ...report?.snapshot_summary })) }));
  },

  /** Fill the dial with what JOC measured before this window opened. */
  setRecent: (rows) => set((state) => ({ samples: [...rows.map(toSample), ...state.samples].sort((a, b) => a.at - b.at).reduce(addSample, []) })),

  addEvent: (event) => set((state) => ({ events: [event, ...state.events].slice(0, 100) })),

  notify: (tone, message, action) => {
    const id = nextToastId++;
    set((state) => ({ toasts: [...state.toasts, { id, tone, message, action }].slice(-3) }));
    setTimeout(() => get().dismissToast(id), action || tone !== 'good' ? 9000 : 5000);
  },
  dismissToast: (id) => set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) })),

  /** Ask before something that cannot be taken back. Resolves to true or false. */
  confirm: (question) =>
    new Promise((resolve) => {
      get().confirmation?.answer(false);
      const answer = (value) => {
        set({ confirmation: null });
        resolve(value);
      };
      set({ confirmation: { ...question, answer } });
    }),

  setTheme: (theme) => {
    try {
      localStorage.setItem('joc-theme', theme);
    } catch {
      // Storage is off: the choice lasts until the window closes.
    }
    set({ theme });
  },
}));

export default useSystemStore;
