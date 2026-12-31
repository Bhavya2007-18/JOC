import React, { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { Monitor, Moon, Search, Sun } from 'lucide-react';
import { PAGES } from '../lib/navigation';
import { useTheme } from '../hooks/useTheme';
import useSystemStore from '../store/useSystemStore';
import { cn } from '../utils/cn';
import { CommandPalette } from './CommandPalette';
import { ConfirmDialog } from './ConfirmDialog';
import { ModeSwitch } from './ModeSwitch';
import { Toasts } from './Toasts';
import { TweakDialog } from './TweakDialog';

const ROW = 38; // height of a navigation item plus its gap

const THEMES = [
  { id: 'system', name: 'Match Windows', icon: Monitor },
  { id: 'light', name: 'Light', icon: Sun },
  { id: 'dark', name: 'Dark', icon: Moon },
];

function Logo() {
  return (
    <svg viewBox="0 0 64 64" className="size-7" aria-hidden>
      <path d="M32 5 55.400 18.500v27L32 59 8.600 45.500v-27z" fill="none" stroke="var(--accent)" strokeWidth="5" strokeLinejoin="round" />
      <path d="M32 20 42.400 26v12L32 44l-10.400-6V26z" fill="var(--accent)" />
    </svg>
  );
}

export function Layout() {
  const connected = useSystemStore((state) => state.connected);
  const everConnected = useSystemStore((state) => state.intelligence !== null);
  const [palette, setPalette] = useState(false);
  const { theme, setTheme } = useTheme();
  const { pathname } = useLocation();
  const main = useRef(null);
  const current = PAGES.findIndex((page) => page.path === pathname);

  useEffect(() => {
    main.current?.scrollTo?.(0, 0);
  }, [pathname]);

  useEffect(() => {
    const onKeyDown = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        // Another dialog is waiting for an answer.
        if (!document.querySelector('dialog[open]')) setPalette(true);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  return (
    <div className="grid h-screen grid-cols-[228px_minmax(0,1fr)] bg-bg">
      <aside className="flex min-h-0 flex-col overflow-y-auto px-3 pt-5 pb-4">
        <div className="flex items-center gap-2.5 px-2.5">
          <Logo />
          <span className="numeral text-xl">JOC</span>
        </div>

        <button
          type="button"
          onClick={() => setPalette(true)}
          className="mt-5 flex h-9 shrink-0 items-center gap-2 rounded-lg border border-line px-2.5 text-[13px] text-muted transition-colors hover:border-line-strong hover:text-text"
        >
          <Search className="size-4" aria-hidden />
          <span className="flex-1 text-left">Find anything</span>
          <kbd className="font-sans text-xs text-faint">Ctrl K</kbd>
        </button>

        <nav aria-label="Main" className="relative mt-4 flex flex-1 flex-col gap-0.5">
          <span aria-hidden className={cn('absolute top-0 left-0 h-9 w-full rounded-lg bg-hover transition-[transform,opacity] duration-300 ease-out', current < 0 && 'opacity-0')} style={{ transform: `translateY(${Math.max(0, current) * ROW}px)` }}>
            <span className="absolute inset-y-2.5 left-0 w-[3px] rounded-full bg-accent" />
          </span>
          {PAGES.map((page) => (
            <NavLink
              key={page.path}
              to={page.path}
              end={page.path === '/'}
              className={({ isActive }) =>
                cn('relative flex h-9 shrink-0 items-center gap-3 rounded-lg px-3 font-medium transition-colors', isActive ? 'text-text [&>svg]:text-accent' : 'text-muted hover:text-text')
              }
            >
              <page.icon className="size-[18px]" aria-hidden />
              {page.name}
            </NavLink>
          ))}
        </nav>

        <div className="mt-6 px-1">
          <ModeSwitch />
          <div className="mt-3 flex items-center justify-between border-t border-line pt-3">
            <span className="flex items-center gap-2 text-[13px] text-muted">
              <span className={cn('size-2 rounded-full', connected ? 'bg-good' : 'bg-warn')} />
              {connected ? 'Live' : everConnected ? 'Reconnecting' : 'Connecting'}
            </span>
            <div role="radiogroup" aria-label="Theme" className="flex">
              {THEMES.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={theme === item.id}
                  aria-label={item.name}
                  title={item.name}
                  onClick={() => setTheme(item.id)}
                  className={cn('grid size-7 place-items-center rounded-md transition-colors', theme === item.id ? 'bg-hover text-text' : 'text-faint hover:text-text')}
                >
                  <item.icon className="size-3.5" aria-hidden />
                </button>
              ))}
            </div>
          </div>
        </div>
      </aside>

      <main ref={main} className={cn('min-h-0 overflow-y-auto border-l border-line bg-panel', pathname === '/' && 'snap-y snap-proximity')}>
        <div key={pathname} className="page-enter">
          <Outlet />
        </div>
      </main>

      {palette && <CommandPalette onClose={() => setPalette(false)} />}
      <TweakDialog />
      <ConfirmDialog />
      <Toasts />
    </div>
  );
}
