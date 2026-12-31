import React from 'react';
import { X } from 'lucide-react';
import useSystemStore from '../store/useSystemStore';
import { Button, IconButton, ToneIcon } from './ui';

export function Toasts() {
  const toasts = useSystemStore((state) => state.toasts);
  const dismiss = useSystemStore((state) => state.dismissToast);
  return (
    <div aria-live="polite" className="fixed right-6 bottom-6 z-40 flex w-96 max-w-[calc(100vw-48px)] flex-col gap-2">
      {toasts.map((toast) => (
        <div key={toast.id} className="toast flex items-center gap-3 rounded-xl border border-line-strong bg-raised py-2.5 pr-2 pl-4 shadow-(--shadow)">
          <ToneIcon tone={toast.tone} />
          <p className="min-w-0 flex-1 break-words">{toast.message}</p>
          {toast.action && (
            <Button size="sm" variant="ghost" className="text-accent" onClick={() => { dismiss(toast.id); toast.action.run(); }}>{toast.action.label}</Button>
          )}
          <IconButton label="Dismiss" icon={X} onClick={() => dismiss(toast.id)} />
        </div>
      ))}
    </div>
  );
}
