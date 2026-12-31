import React from 'react';
import { Info } from 'lucide-react';
import { formatWhen } from '../lib/format';
import { Empty, ToneIcon } from './ui';

export function EventList({ events }) {
  if (!events.length) return <Empty title="Nothing yet">Changes, warnings and process activity show up here.</Empty>;
  return (
    <ul className="divide-y divide-line">
      {events.map((event) => (
        <li key={event.id} className="flex items-start gap-3 py-2.5">
          {event.type === 'warning' ? <ToneIcon tone="warn" className="mt-0.5 size-4" /> : event.type === 'success' ? <ToneIcon tone="good" className="mt-0.5 size-4" /> : <Info className="mt-0.5 size-4 shrink-0 text-faint" aria-hidden />}
          <span className="min-w-0 flex-1 break-words">{event.message}</span>
          <time className="shrink-0 text-[13px] text-faint">{formatWhen(event.at)}</time>
        </li>
      ))}
    </ul>
  );
}
