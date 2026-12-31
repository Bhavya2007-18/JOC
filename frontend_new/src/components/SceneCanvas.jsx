import React, { useEffect, useRef, useState } from 'react';
import { cn } from '../utils/cn';

/**
 * Hosts one three.js scene. `load` imports the scene module, so three.js is only
 * fetched when a scene is on screen. `state` goes to the scene whenever it changes.
 * Children with data-label are moved along with the point of that name.
 * Without WebGL, `fallback` takes its place.
 */
export function SceneCanvas({ load, state, fallback = null, onFail, className, children }) {
  const host = useRef(null);
  const [scene, setScene] = useState(null);
  const [failed, setFailed] = useState(false);
  const key = JSON.stringify(state);
  const report = useRef(onFail);

  useEffect(() => {
    let created = null;
    let active = true;
    load()
      .then(({ createScene }) => {
        if (!active) return;
        created = createScene(host.current);
        setScene(created);
      })
      .catch(() => {
        if (!active) return;
        setFailed(true);
        report.current?.();
      });
    return () => {
      active = false;
      created?.dispose();
    };
  }, [load]);

  useEffect(() => {
    scene?.update(JSON.parse(key));
  }, [scene, key]);

  if (failed) return fallback;
  return (
    <div ref={host} data-scene={scene ? 'ready' : 'loading'} className={cn('absolute inset-0 overflow-hidden transition-opacity duration-700', scene ? 'opacity-100' : 'opacity-0', className)}>
      {scene && children}
    </div>
  );
}
