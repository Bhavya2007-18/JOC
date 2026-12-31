import { useCallback, useEffect, useState } from 'react';
import { errorMessage, tweakApi } from '../api/client';
import { undoAction } from '../lib/actions';

const EMPTY = { preview: null, outcome: null, error: null, busy: false };

/**
 * One tweak from start to finish: preview what it would do on this PC, apply it, undo it.
 * The preview starts once `enabled` is true. Pass a null id for "nothing to run".
 */
export function useTweakRun(id, enabled = true) {
  const [state, setState] = useState({ ...EMPTY, id });
  // A different tweak starts from scratch, and never shows the last one's result.
  if (state.id !== id) setState({ ...EMPTY, id });
  const patch = useCallback((data) => setState((current) => (current.id === id ? { ...current, ...data } : current)), [id]);
  const wanted = Boolean(id) && enabled && !state.preview && !state.outcome && !state.error;

  useEffect(() => {
    if (!wanted) return undefined;
    let active = true;
    tweakApi.run(id, { dryRun: true })
      .then(({ data }) => active && patch({ preview: data.result }))
      .catch((failure) => active && patch({ error: errorMessage(failure, 'JOC could not check what this would change.') }));
    return () => { active = false; };
  }, [id, wanted, patch]);

  const apply = async () => {
    patch({ busy: true, error: null });
    try {
      const { data } = await tweakApi.run(id, { dryRun: false });
      const { result } = data;
      if (['failed', 'blocked'].includes(result.status)) {
        patch({ busy: false, error: result.meta?.guard?.warnings?.[0] || result.message || result.summary || 'Nothing was changed.' });
        return false;
      }
      patch({ busy: false, outcome: data });
      return true;
    } catch (failure) {
      patch({ busy: false, error: errorMessage(failure, 'This could not be applied.') });
      return false;
    }
  };

  const undo = async () => {
    patch({ busy: true });
    const undone = await undoAction(state.outcome.action_id);
    patch({ busy: false });
    return undone;
  };

  const reset = useCallback(() => setState({ ...EMPTY, id }), [id]);

  return { ...state, apply, undo, reset };
}
