import React, { useMemo, useState } from 'react';
import { cn } from '../utils/cn';
import { Button, Modal } from './ui';

const COPY = {
  junk: { title: 'Temporary and log files', hint: 'Leftover files that apps normally recreate.' },
  cold: { title: 'Files not changed in 60 days', hint: 'These are your own files, and old does not mean unneeded. Nothing is selected for you.' },
  duplicates: { title: 'Identical copies', hint: 'Pick the copies to remove. One copy of each file is always kept.' },
};

/** Flatten scan results into rows; duplicate copies share a `group`. */
function toRows(type, items) {
  if (type !== 'duplicates') return items.map((file) => ({ path: file.path, size: file.size, group: null }));
  return items.flatMap((group, index) => group.files.map((path) => ({ path, size: group.size, group: index })));
}

export function CleanupReview({ type, items, total, busy, onCancel, onConfirm }) {
  const rows = useMemo(() => toRows(type, items), [type, items]);
  const [selected, setSelected] = useState(() => new Set(type === 'junk' ? rows.map((row) => row.path) : []));

  const isLastCopy = (row) =>
    row.group !== null &&
    !selected.has(row.path) &&
    rows.every((other) => other.group !== row.group || other.path === row.path || selected.has(other.path));

  const toggle = (path) => {
    setSelected((previous) => {
      const next = new Set(previous);
      if (!next.delete(path)) next.add(path);
      return next;
    });
  };

  return (
    <Modal
      title={COPY[type].title}
      onClose={() => !busy && onCancel()}
      className="w-[min(860px,calc(100vw-48px))]"
      footer={
        <>
          <span className="mr-auto text-muted" aria-live="polite">{selected.size.toLocaleString()} selected</span>
          <Button disabled={busy} onClick={onCancel}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={selected.size === 0} onClick={() => onConfirm([...selected])}>Move to Recycle Bin</Button>
        </>
      }
    >
      <p className="text-muted">
        {COPY[type].hint}
        {items.length < total && <> Showing the {items.length} largest of {total.toLocaleString()}.</>}
      </p>
      <ul className="mt-4 rounded-xl border border-line">
        {rows.map((row, index) => {
          const cut = Math.max(row.path.lastIndexOf('\\'), row.path.lastIndexOf('/')) + 1;
          return (
            <li key={row.path} className={cn(index > 0 && 'border-t', row.group !== null && index > 0 && rows[index - 1].group !== row.group ? 'border-t-2 border-line-strong' : 'border-line')}>
              <label className="row-hover flex items-center gap-4 px-4 py-2.5">
                <input
                  type="checkbox"
                  checked={selected.has(row.path)}
                  disabled={busy || isLastCopy(row)}
                  onChange={() => toggle(row.path)}
                  className="size-4 shrink-0 accent-(--accent)"
                />
                <span className="min-w-0 flex-1 break-all">
                  <span className="text-[13px] text-faint">{row.path.slice(0, cut)}</span>{row.path.slice(cut)}
                </span>
                <span className="shrink-0 text-muted">{row.size}</span>
              </label>
            </li>
          );
        })}
      </ul>
    </Modal>
  );
}
