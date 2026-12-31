import React, { useState } from 'react';
import { DIAL_SLOTS } from '../store/useSystemStore';

const SIZE = 340;
const CENTER = SIZE / 2;
const CPU_RADIUS = 122; // processor ticks grow outwards from here
const MEMORY_RADIUS = 116; // memory ticks grow inwards from here
const LENGTH = 40;

const angleOf = (slot) => (slot / DIAL_SLOTS) * 360;
const length = (percent) => Math.max(1.5, (Math.min(100, percent) / 100) * LENGTH);

/**
 * The last five minutes as a clock face. Each tick is one real reading: processor
 * outwards, memory inwards. The newest is brightest, and older ones fade until
 * they are overwritten a full turn later.
 */
export function PulseDial({ samples, headroom }) {
  const [hovered, setHovered] = useState(null);
  const newest = samples.at(-1);
  const shown = samples.find((sample) => sample.slot === hovered) || null;
  const summary = newest
    ? `${Math.round(headroom)}% free headroom. Processor ${Math.round(newest.cpu)}%, memory ${Math.round(newest.memory)}%.`
    : 'Waiting for the first reading.';

  return (
    <div className="relative mx-auto aspect-square w-full max-w-[340px]">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={summary} className="size-full" onPointerLeave={() => setHovered(null)}>
        {Array.from({ length: DIAL_SLOTS }, (_, slot) => (
          <g key={slot} transform={`rotate(${angleOf(slot)} ${CENTER} ${CENTER})`}>
            <line x1={CENTER} x2={CENTER} y1={CENTER - CPU_RADIUS} y2={CENTER - MEMORY_RADIUS} stroke="var(--line-strong)" strokeWidth={slot % 12 === 0 ? 2 : 1} />
          </g>
        ))}
        {samples.map((sample, index) => {
          const age = (samples.length - 1 - index) / DIAL_SLOTS;
          const isNewest = sample === newest;
          const lifted = sample.slot === hovered;
          return (
            <g
              key={sample.at}
              transform={`rotate(${angleOf(sample.slot)} ${CENTER} ${CENTER})`}
              opacity={lifted ? 1 : 1 - age * 0.72}
              strokeWidth={isNewest || lifted ? 6 : 4}
              strokeLinecap="round"
              className={isNewest ? 'dial-now' : undefined}
            >
              <line x1={CENTER} x2={CENTER} y1={CENTER - CPU_RADIUS - 4} y2={CENTER - CPU_RADIUS - 4 - length(sample.cpu)} stroke="var(--cpu)" />
              <line x1={CENTER} x2={CENTER} y1={CENTER - MEMORY_RADIUS + 4} y2={CENTER - MEMORY_RADIUS + 4 + length(sample.memory)} stroke="var(--mem)" />
              <path d={`M${CENTER} ${CENTER} L${CENTER - 9} 0 L${CENTER + 9} 0 Z`} fill="transparent" stroke="none" onPointerEnter={() => setHovered(sample.slot)} />
            </g>
          );
        })}
      </svg>
      <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
        {shown ? (
          <>
            <p className="text-[13px] text-muted">{new Date(shown.at * 1000).toLocaleTimeString()}</p>
            <p className="mt-1 font-semibold">{Math.round(shown.cpu)}% <span className="font-normal text-muted">processor</span></p>
            <p className="font-semibold">{Math.round(shown.memory)}% <span className="font-normal text-muted">memory</span></p>
          </>
        ) : (
          <>
            <p className="numeral text-[52px] leading-none">{newest ? Math.round(headroom) : '–'}{newest && <span className="text-[24px]">%</span>}</p>
            <p className="mt-1.5 text-[13px] text-muted">free headroom</p>
          </>
        )}
      </div>
    </div>
  );
}
