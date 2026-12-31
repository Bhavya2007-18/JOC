import React, { useState } from 'react';
import { SceneCanvas } from './SceneCanvas';

/** The top of a page with its own live scene: words on the left, the scene behind and to the right. */
export function SceneHero({ load, state, hot = false, title, detail, note, labels, children }) {
  const [drawn, setDrawn] = useState(true);
  return (
    <header className="@container relative h-[clamp(360px,54vh,520px)] overflow-hidden border-b border-line">
      <div className="glow glow-hot" data-on={hot} />
      <div className="glow glow-cool" data-on={!hot} />
      <SceneCanvas load={load} state={state} onFail={() => setDrawn(false)}>{labels}</SceneCanvas>
      <div className="relative mx-auto flex h-full max-w-[1180px] items-center px-10">
        <div className="w-[calc(47cqw-40px)] max-w-[520px]">
          <h1 className="text-[clamp(34px,4.6cqw,56px)]">{title}</h1>
          {detail && <p className="mt-4 text-[15px] text-muted">{detail}</p>}
          {children && <div className="mt-6">{children}</div>}
          {drawn && note && <p className="mt-5 text-[13px] text-faint">{note}</p>}
        </div>
      </div>
    </header>
  );
}
