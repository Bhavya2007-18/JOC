import React, { useEffect, useId, useRef, useState } from 'react';
import { Check, CircleAlert, LoaderCircle, TriangleAlert, X } from 'lucide-react';
import { cn } from '../utils/cn';

const VARIANTS = {
  primary: 'bg-accent text-accent-ink hover:brightness-110',
  secondary: 'border border-line-strong bg-raised hover:bg-hover',
  ghost: 'text-muted hover:bg-hover hover:text-text',
  danger: 'bg-bad text-bg hover:brightness-110',
};

export function Button({ variant = 'secondary', size = 'md', loading = false, icon: Icon, className, children, ...props }) {
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        'inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-[background-color,filter,color] duration-150 active:translate-y-px disabled:opacity-45 disabled:active:translate-y-0',
        { sm: 'h-8 px-3 text-[13px]', md: 'h-10 px-4', lg: 'h-12 rounded-xl px-5 text-[15px]' }[size],
        VARIANTS[variant],
        className
      )}
    >
      {loading ? <LoaderCircle className="spin size-4 animate-spin" aria-hidden /> : Icon && <Icon className="size-4" aria-hidden />}
      {children}
    </button>
  );
}

export function IconButton({ label, icon, className, ...props }) {
  const Icon = icon;
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...props}
      className={cn('grid size-8 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-hover hover:text-text disabled:opacity-40', className)}
    >
      <Icon className="size-4" aria-hidden />
    </button>
  );
}

export function PageHeader({ title, children, actions }) {
  return (
    <header className="flex items-end justify-between gap-8">
      <div className="max-w-2xl min-w-0">
        <h1>{title}</h1>
        {children && <p className="mt-2 text-[15px] text-muted">{children}</p>}
      </div>
      {actions && <div className="flex shrink-0 gap-2">{actions}</div>}
    </header>
  );
}

export function Section({ title, detail, actions, className, children }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn('min-w-0', className)}>
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id={id}>{title}</h2>
        {actions}
      </div>
      {detail && <p className="mt-0.5 max-w-prose text-[13px] text-muted">{detail}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

const TONES = {
  good: { icon: Check, color: 'text-good' },
  warn: { icon: TriangleAlert, color: 'text-warn' },
  bad: { icon: CircleAlert, color: 'text-bad' },
};

export function ToneIcon({ tone, className }) {
  const { icon: Icon, color } = TONES[tone] || TONES.good;
  return <Icon className={cn('size-[18px] shrink-0', color, className)} aria-hidden />;
}

/** State in words, with a matching icon so it never rests on colour alone. */
export function Status({ tone, children }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-medium">
      <ToneIcon tone={tone} className="size-4" />
      {children}
    </span>
  );
}

export function Tag({ children }) {
  return <span className="rounded-md border border-line px-1.5 py-px text-xs text-muted">{children}</span>;
}

export function Switch({ checked, onChange, label, disabled }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn('relative h-6 w-11 shrink-0 rounded-full border transition-colors disabled:opacity-45', checked ? 'border-transparent bg-accent' : 'border-line-strong bg-track')}
    >
      <span className={cn('absolute top-[3px] left-[3px] size-4 rounded-full transition-transform duration-150', checked ? 'translate-x-5 bg-accent-ink' : 'bg-muted')} />
    </button>
  );
}

/** A small set of exclusive choices: ranges, themes and tabs that filter a view. */
export function Segmented({ label, options, value, onChange, className }) {
  return (
    <div role="radiogroup" aria-label={label} className={cn('inline-flex rounded-lg bg-track p-0.5', className)}>
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          role="radio"
          aria-checked={option.id === value}
          title={option.title}
          onClick={() => onChange(option.id)}
          className={cn('h-7 flex-1 rounded-md px-3 text-[13px] font-medium whitespace-nowrap transition-colors', option.id === value ? 'bg-raised text-text shadow-sm' : 'text-muted hover:text-text')}
        >
          {option.name}
        </button>
      ))}
    </div>
  );
}

export function Meter({ value, label, className }) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0));
  const color = percent >= 90 ? 'bg-bad' : percent >= 80 ? 'bg-warn' : 'bg-accent';
  return (
    <div role="meter" aria-label={label} aria-valuenow={Math.round(percent)} aria-valuemin={0} aria-valuemax={100} className={cn('h-1 overflow-hidden rounded-full bg-track', className)}>
      <div className={cn('bar-in h-full rounded-full transition-[width] duration-700', color)} style={{ width: `${percent}%` }} />
    </div>
  );
}

export function Slider({ label, value, min, max, step = 1, display, onChange, onCommit, disabled }) {
  const id = useId();
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <label htmlFor={id} className="font-medium">{label}</label>
        <output htmlFor={id} className="text-muted">{display}</output>
      </div>
      <input
        id={id}
        type="range"
        className="slider mt-1"
        style={{ '--fill': `${((value - min) / (max - min)) * 100}%` }}
        {...{ value, min, max, step, disabled }}
        aria-valuetext={display}
        onChange={(event) => onChange(Number(event.target.value))}
        onPointerUp={() => onCommit?.()}
        onKeyUp={() => onCommit?.()}
        onBlur={() => onCommit?.()}
      />
    </div>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="rounded-xl border border-dashed border-line-strong px-6 py-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <p className="mx-auto mt-1 max-w-md text-muted">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadError({ children, onRetry }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-line-strong px-4 py-3">
      <ToneIcon tone="bad" />
      <p className="min-w-0 flex-1">{children}</p>
      {onRetry && <Button size="sm" onClick={onRetry}>Try again</Button>}
    </div>
  );
}

export function Loading({ children, className }) {
  return (
    <p role="status" className={cn('flex items-center gap-2 py-6 text-muted', className)}>
      <LoaderCircle className="spin size-4 animate-spin" aria-hidden />
      {children}
    </p>
  );
}

/** Work of unknown length, with the time spent so far instead of an invented percentage. */
export function Working({ title, detail }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.round((Date.now() - started) / 1000)), 1000);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="rounded-xl border border-line px-6 py-6">
      <div className="flex items-baseline justify-between gap-4">
        <p role="status" className="font-medium">{title}</p>
        <span className="text-muted">{seconds} s</span>
      </div>
      <div className="mt-4 h-1 overflow-hidden rounded-full bg-track">
        <div className="indeterminate h-full w-1/3 rounded-full bg-accent" />
      </div>
      {detail && <p className="mt-3 text-[13px] text-muted">{detail}</p>}
    </div>
  );
}

export function Modal({ title, onClose, footer, className, children }) {
  const ref = useRef(null);
  const id = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (dialog.open) return;
    if (dialog.showModal) dialog.showModal();
    else dialog.setAttribute('open', ''); // jsdom
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onMouseDown={(event) => event.target === ref.current && onClose()}
      className={cn('m-auto max-h-[86vh] w-[min(560px,calc(100vw-48px))] rounded-2xl border border-line-strong bg-raised p-0 text-text shadow-(--shadow)', className)}
    >
      <div className="flex max-h-[inherit] flex-col">
        <div className="flex items-start justify-between gap-4 px-6 pt-5">
          <h2 id={id} className="text-xl">{title}</h2>
          <IconButton label="Close" icon={X} onClick={onClose} className="-mt-0.5 -mr-2" />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-2 pb-5">{children}</div>
        {footer && <div className="flex items-center justify-end gap-2 border-t border-line px-6 py-4">{footer}</div>}
      </div>
    </dialog>
  );
}

/** A "more actions" button. Items: { label, icon, onSelect, disabled }. */
export function Menu({ label, icon, items }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    root.current.querySelector('[role="menuitem"]:not(:disabled)')?.focus();
    const close = (event) => !root.current?.contains(event.target) && setOpen(false);
    document.addEventListener('pointerdown', close);
    return () => document.removeEventListener('pointerdown', close);
  }, [open]);

  const onKeyDown = (event) => {
    if (!open) return;
    if (event.key === 'Escape') {
      setOpen(false);
      root.current.querySelector('button').focus();
    }
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const options = [...root.current.querySelectorAll('[role="menuitem"]:not(:disabled)')];
    options[(options.indexOf(document.activeElement) + step + options.length) % options.length]?.focus();
  };

  return (
    <div ref={root} className="relative" onKeyDown={onKeyDown}>
      <IconButton label={label} icon={icon} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} />
      {open && (
        <div role="menu" aria-label={label} className="absolute top-9 right-0 z-20 w-56 rounded-xl border border-line-strong bg-raised p-1 shadow-(--shadow)">
          {items.map((item) => (
            <button
              key={item.label}
              type="button"
              role="menuitem"
              disabled={item.disabled}
              onClick={() => {
                setOpen(false);
                item.onSelect();
              }}
              className="flex h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-left hover:bg-hover disabled:opacity-40"
            >
              <item.icon className="size-4 text-muted" aria-hidden />
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
