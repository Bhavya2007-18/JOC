import React from 'react';
import { useTweakRun } from '../hooks/useTweakRun';
import { describeEffects, getTweak } from '../lib/tweaks';
import useSystemStore from '../store/useSystemStore';
import { Button, Loading, Modal, ToneIcon } from './ui';

function Facts({ result, empty }) {
  const facts = describeEffects(result);
  if (!facts.length) return <p className="text-muted">{empty}</p>;
  return (
    <dl className="divide-y divide-line rounded-xl border border-line">
      {facts.map((fact) => (
        <div key={fact.label} className="px-4 py-2.5">
          <div className="flex items-baseline justify-between gap-6">
            <dt className="text-muted">{fact.label}</dt>
            <dd className="text-right font-medium">{fact.value}</dd>
          </div>
          {fact.detail && <dd className="mt-0.5 text-[13px] break-words text-muted">{fact.detail}</dd>}
        </div>
      ))}
    </dl>
  );
}

/** Every tweak goes through here: see what it would do on this PC, apply it, undo it. */
function TweakFlow({ id, onClose }) {
  const tweak = getTweak(id);
  const { preview, outcome, error, busy, apply, undo } = useTweakRun(id);

  if (outcome) {
    const { result } = outcome;
    const partial = result.status === 'partial';
    return (
      <Modal
        title={partial ? `${tweak.title}: partly done` : `${tweak.title}: done`}
        onClose={onClose}
        footer={
          <>
            {!tweak.permanent && describeEffects(result).length > 0 && <Button loading={busy} onClick={async () => (await undo()) && onClose()}>Undo</Button>}
            <Button variant="primary" onClick={onClose}>Close</Button>
          </>
        }
      >
        <p className="mb-4 flex items-start gap-2.5">
          <ToneIcon tone={partial ? 'warn' : 'good'} className="mt-0.5" />
          <span>{result.summary || result.message}</span>
        </p>
        <Facts result={result} empty="Nothing on this PC needed changing." />
        {partial && result.message && result.message !== result.summary && <p className="mt-3 text-muted">{result.message}</p>}
        <p className="mt-3 text-[13px] text-muted">You can find this later in History.</p>
      </Modal>
    );
  }

  return (
    <Modal
      title={tweak.title}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={!preview} onClick={apply}>{busy ? 'Applying' : 'Apply'}</Button>
        </>
      }
    >
      {tweak.does.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-muted">
          {tweak.does.map((line) => <li key={line}>{line}</li>)}
        </ul>
      )}
      <h3 className="mt-5 mb-2">On this PC right now</h3>
      {!preview && !error && <Loading className="py-3">Checking what would change</Loading>}
      {preview && <Facts result={preview} empty="Nothing on this PC needs changing at the moment." />}
      {tweak.caution && (
        <p className="mt-4 flex items-start gap-2.5">
          <ToneIcon tone="warn" className="mt-0.5" />
          <span>{tweak.caution}</span>
        </p>
      )}
      {error && (
        <p role="alert" className="mt-4 flex items-start gap-2.5">
          <ToneIcon tone="bad" className="mt-0.5" />
          <span>{error}</span>
        </p>
      )}
    </Modal>
  );
}

export function TweakDialog() {
  const id = useSystemStore((state) => state.tweakId);
  const setState = useSystemStore((state) => state.setState);
  if (!id) return null;
  return <TweakFlow key={id} id={id} onClose={() => setState({ tweakId: null })} />;
}
