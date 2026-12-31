import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Load something, and again every `interval` ms if given. Old data stays on
 * screen while new data loads. `key` restarts it when the request changes.
 */
export function useFetch(load, { interval = 0, key = '' } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const latest = useRef(load);
  useEffect(() => {
    latest.current = load;
  });

  const run = useCallback(async () => {
    try {
      const { data } = await latest.current();
      return { data, error: null, loading: false };
    } catch (error) {
      return { error, loading: false };
    }
  }, []);

  const refresh = useCallback(async () => {
    const next = await run();
    setState((previous) => ({ ...previous, ...next }));
  }, [run]);

  useEffect(() => {
    let active = true;
    let timer;
    const poll = async () => {
      const next = await run();
      if (!active) return;
      setState((previous) => ({ ...previous, ...next }));
      if (interval) timer = setTimeout(poll, interval);
    };
    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [run, interval, key]);

  return { ...state, refresh };
}
