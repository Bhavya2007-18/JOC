import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { timeTicks, toSegments } from '../lib/series';

const HEIGHT = 250;
const PAD = { top: 12, right: 12, bottom: 26, left: 40 };
const SERIES = [
  { key: 'cpu', name: 'Processor', color: 'var(--cpu)' },
  { key: 'memory', name: 'Memory', color: 'var(--mem)' },
];

/** Processor and memory over time. `points`: { at (s), cpu, memory }. */
export function UsageChart({ points, minutes, now }) {
  const box = useRef(null);
  const id = useId();
  const [width, setWidth] = useState(800);
  const [active, setActive] = useState(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const segments = useMemo(() => toSegments(points), [points]);
  const flat = segments.flat();
  // Short histories fill the width instead of hugging the right edge.
  const from = Math.max(now - minutes * 60, Math.min(flat[0]?.at ?? now, now - 600));
  const x = (at) => PAD.left + ((at - from) / (now - from)) * (width - PAD.left - PAD.right);
  const y = (value) => PAD.top + (1 - value / 100) * (HEIGHT - PAD.top - PAD.bottom);
  const label = (at) => new Date(at * 1000).toLocaleString([], minutes > 2880 ? { weekday: 'short', hour: 'numeric' } : { hour: 'numeric', minute: '2-digit' });

  const onMove = (event) => {
    const px = event.clientX - box.current.getBoundingClientRect().left;
    let best = 0;
    flat.forEach((point, index) => {
      if (Math.abs(x(point.at) - px) < Math.abs(x(flat[best].at) - px)) best = index;
    });
    setActive(best);
  };
  const onKeyDown = (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    setActive((index) => Math.max(0, Math.min(flat.length - 1, (index ?? flat.length) + step)));
  };

  const newest = flat.at(-1);
  const point = active === null ? null : flat[active];
  const mean = (key) => Math.round(flat.reduce((sum, item) => sum + item[key], 0) / flat.length);

  return (
    <figure className="m-0">
      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-muted">
        {SERIES.map((series) => (
          <span key={series.key} className="inline-flex items-center gap-2">
            <span className="h-0.5 w-4 rounded-full" style={{ background: series.color }} />
            {series.name}
            <span>average {mean(series.key)}%</span>
          </span>
        ))}
      </figcaption>
      <div ref={box} className="relative mt-2">
        <svg
          width={width}
          height={HEIGHT}
          tabIndex={0}
          role="img"
          aria-label={`Processor averaged ${mean('cpu')}% and memory ${mean('memory')}%. Use the arrow keys to read single points.`}
          className="block"
          onPointerMove={onMove}
          onPointerLeave={() => setActive(null)}
          onKeyDown={onKeyDown}
          onBlur={() => setActive(null)}
        >
          {[0, 50, 100].map((value) => (
            <g key={value}>
              <line x1={PAD.left} x2={width - PAD.right} y1={y(value)} y2={y(value)} stroke="var(--line)" />
              <text x={PAD.left - 8} y={y(value) + 4} textAnchor="end" fontSize="12" fill="var(--faint)">{value}%</text>
            </g>
          ))}
          {timeTicks(from, now, Math.max(2, Math.floor(width / 130))).map((at) => x(at) > PAD.left + 24 && x(at) < width - 36 && (
            <text key={at} x={x(at)} y={HEIGHT - 6} textAnchor="middle" fontSize="12" fill="var(--faint)">{label(at)}</text>
          ))}
          <defs>
            <clipPath id={`${id}-clip`}><rect key={minutes} className="chart-reveal" x="0" y="0" width={width} height={HEIGHT} /></clipPath>
            {SERIES.map((series) => (
              <linearGradient key={series.key} id={`${id}-${series.key}`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor={series.color} stopOpacity="0.1" />
                <stop offset="1" stopColor={series.color} stopOpacity="0" />
              </linearGradient>
            ))}
          </defs>
          <g clipPath={`url(#${id}-clip)`}>
          {SERIES.map((series) => segments.filter((segment) => segment.length > 1).map((segment, index) => (
            <polygon
              key={`${series.key}-area-${index}`}
              points={`${x(segment[0].at).toFixed(1)},${y(0)} ${segment.map((item) => `${x(item.at).toFixed(1)},${y(item[series.key]).toFixed(1)}`).join(' ')} ${x(segment.at(-1).at).toFixed(1)},${y(0)}`}
              fill={`url(#${id}-${series.key})`}
            />
          )))}
          {SERIES.map((series) => segments.map((segment, index) =>
            segment.length === 1 ? (
              <circle key={`${series.key}-${index}`} cx={x(segment[0].at)} cy={y(segment[0][series.key])} r="2" fill={series.color} />
            ) : (
              <polyline
                key={`${series.key}-${index}`}
                points={segment.map((item) => `${x(item.at).toFixed(1)},${y(item[series.key]).toFixed(1)}`).join(' ')}
                fill="none"
                stroke={series.color}
                strokeWidth="2"
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            )
          ))}
          </g>
          {!point && now - newest.at < 180 && SERIES.map((series) => (
            <g key={series.key} transform={`translate(${x(newest.at)} ${y(newest[series.key])})`}>
              <circle className="live-ring" r="4" fill={series.color} opacity="0" />
              <circle r="4" fill={series.color} stroke="var(--panel)" strokeWidth="2" />
            </g>
          ))}
          {point && (
            <g>
              <line x1={x(point.at)} x2={x(point.at)} y1={PAD.top} y2={HEIGHT - PAD.bottom} stroke="var(--line-strong)" />
              {SERIES.map((series) => (
                <circle key={series.key} cx={x(point.at)} cy={y(point[series.key])} r="5" fill={series.color} stroke="var(--panel)" strokeWidth="2" />
              ))}
            </g>
          )}
        </svg>
        {point && (
          <div
            role="status"
            className="pointer-events-none absolute top-2 rounded-lg border border-line-strong bg-raised px-3 py-2 text-[13px] whitespace-nowrap shadow-(--shadow)"
            style={x(point.at) > width / 2 ? { right: width - x(point.at) + 12 } : { left: x(point.at) + 12 }}
          >
            <p className="text-muted">{label(point.at)}</p>
            {SERIES.map((series) => (
              <p key={series.key} className="flex items-center gap-2">
                <span className="h-0.5 w-3 rounded-full" style={{ background: series.color }} />
                <strong className="font-semibold">{Math.round(point[series.key])}%</strong>
                <span className="text-muted">{series.name}</span>
              </p>
            ))}
          </div>
        )}
      </div>
    </figure>
  );
}
