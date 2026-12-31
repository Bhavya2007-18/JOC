import React from 'react';
import { changeMode, MODES } from '../lib/actions';
import useSystemStore from '../store/useSystemStore';
import { cn } from '../utils/cn';

export function ModeSwitch() {
  const mode = useSystemStore((state) => state.mode);
  const pending = useSystemStore((state) => state.modePending);
  const current = MODES.find((item) => item.id === mode);
  return (
    <div>
      <div role="radiogroup" aria-label="Mode" className="grid grid-cols-3 rounded-[10px] bg-track p-[3px]">
        {MODES.map((item) => (
          <button
            key={item.id}
            type="button"
            role="radio"
            aria-checked={item.id === mode}
            title={item.detail}
            disabled={pending}
            onClick={() => changeMode(item.id)}
            className={cn('h-8 rounded-[7px] text-[13px] font-semibold transition-colors', item.id === mode ? 'bg-accent text-accent-ink' : 'text-muted hover:text-text')}
          >
            {item.name}
          </button>
        ))}
      </div>
      <p className="mt-2 min-h-10 text-[13px] text-muted">{pending ? 'Changing mode' : current?.detail}</p>
    </div>
  );
}
