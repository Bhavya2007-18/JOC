import React, { useEffect, useRef, useState } from 'react';

const DURATION = 700;
const STEP = 40;

const whole = (value) => (Number.isFinite(value) ? Math.round(value) : 0);

/** Counts from the last whole number to the new one, so a change can be seen happening. */
export function AnimatedNumber({ value, from }) {
  const target = whole(value);
  const [shown, setShown] = useState(from === undefined ? target : whole(from));
  const current = useRef(shown);

  useEffect(() => {
    if (current.current === target) return undefined;
    const start = current.current;
    const began = performance.now();
    const quick = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    // A timer, not a frame loop: 25 steps a second are plenty for a number.
    const timer = setInterval(() => {
      const progress = quick ? 1 : Math.min(1, (performance.now() - began) / DURATION);
      current.current = Math.round(start + (target - start) * (1 - (1 - progress) ** 3));
      setShown(current.current);
      if (progress === 1) clearInterval(timer);
    }, STEP);
    return () => clearInterval(timer);
  }, [target]);

  return shown.toLocaleString();
}
