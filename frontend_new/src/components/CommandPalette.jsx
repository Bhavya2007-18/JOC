import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, Sun, Zap } from 'lucide-react';
import { changeMode, MODES } from '../lib/actions';
import { PAGES } from '../lib/navigation';
import { getTweak } from '../lib/tweaks';
import useSystemStore from '../store/useSystemStore';
import { cn } from '../utils/cn';

const TWEAK_IDS = ['clean_ram', 'performance_boost', 'disk_cleanup', 'gaming_boost', 'battery_saver', 'high_performance_mode', 'optimize_services', 'disable_startup_apps', 'reduce_visual_effects', 'disable_service'];

export function CommandPalette({ onClose }) {
  const navigate = useNavigate();
  const { mode, setState, setTheme } = useSystemStore.getState();
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const dialog = useRef(null);
  const list = useRef(null);

  const commands = useMemo(() => [
    ...PAGES.map((page) => ({ name: page.name, kind: 'Go to', icon: page.icon, run: () => navigate(page.path) })),
    ...MODES.filter((item) => item.id !== mode).map((item) => ({ name: `${item.name} mode`, kind: 'Mode', icon: Zap, run: () => changeMode(item.id) })),
    ...TWEAK_IDS.map((id) => getTweak(id)).map((tweak) => ({ name: tweak.title, kind: 'Tweak', icon: tweak.icon, run: () => setState({ tweakId: tweak.id }) })),
    ...['Light', 'Dark', 'System'].map((name) => ({ name: `${name} theme`, kind: 'Appearance', icon: Sun, run: () => setTheme(name.toLowerCase()) })),
  ], [mode, navigate, setState, setTheme]);

  const found = commands.filter((command) => `${command.name} ${command.kind}`.toLowerCase().includes(query.trim().toLowerCase()));

  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal?.();
  }, []);
  useEffect(() => {
    list.current?.children[active]?.scrollIntoView?.({ block: 'nearest' });
  }, [active]);

  const run = (command) => {
    if (!command) return;
    onClose();
    command.run();
  };
  const onKeyDown = (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && found.length) {
      event.preventDefault();
      setActive((active + step + found.length) % found.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      run(found[active]);
    }
  };

  return (
    <dialog
      ref={dialog}
      aria-label="Find a page or action"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onMouseDown={(event) => event.target === dialog.current && onClose()}
      className="mx-auto mt-[14vh] mb-auto w-[min(560px,calc(100vw-48px))] rounded-2xl border border-line-strong bg-raised p-0 text-text shadow-(--shadow)"
    >
      <div className="flex items-center gap-3 border-b border-line px-4">
        <Search className="size-4 text-muted" aria-hidden />
        <input
          autoFocus
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          aria-activedescendant={found[active] ? `palette-${active}` : undefined}
          aria-label="Find a page or action"
          placeholder="Find a page or action"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          onKeyDown={onKeyDown}
          className="h-13 flex-1 bg-transparent text-[15px] outline-none placeholder:text-faint"
        />
      </div>
      <ul ref={list} id="palette-list" role="listbox" aria-label="Results" className="max-h-[360px] overflow-y-auto p-1.5">
        {found.map((command, index) => (
          <li
            key={`${command.kind}-${command.name}`}
            id={`palette-${index}`}
            role="option"
            aria-selected={index === active}
            onPointerMove={() => setActive(index)}
            onClick={() => run(command)}
            className={cn('flex h-10 cursor-pointer items-center gap-3 rounded-lg px-3', index === active && 'bg-hover')}
          >
            <command.icon className="size-4 text-muted" aria-hidden />
            <span className="flex-1">{command.name}</span>
            <span className="text-[13px] text-faint">{command.kind}</span>
          </li>
        ))}
        {!found.length && <li className="px-3 py-6 text-center text-muted">Nothing matches “{query}”.</li>}
      </ul>
    </dialog>
  );
}
