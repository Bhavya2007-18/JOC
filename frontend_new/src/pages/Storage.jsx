import React, { useState } from 'react';
import { CopyMinus, Eraser, FileClock, FolderSearch } from 'lucide-react';
import { errorMessage, storageApi } from '../api/client';
import { CleanupReview } from '../components/CleanupReview';
import { SceneHero } from '../components/SceneHero';
import { Button, Empty, LoadError, Working } from '../components/ui';
import { formatBytes, formatMb, plural } from '../lib/format';
import useSystemStore from '../store/useSystemStore';

const loadBlocks = () => import('../three/blocks');

const KINDS = [
  { id: 'junk', icon: Eraser, title: 'Temporary and log files', detail: 'Leftovers that apps normally recreate.', read: (scan) => [scan.junk?.total_junk_size, scan.junk?.count, scan.junk?.junk_files] },
  { id: 'cold', icon: FileClock, title: 'Files not changed in 60 days', detail: 'Your own files. Old does not mean unneeded.', read: (scan) => [scan.cold_files?.total_cold_size, scan.cold_files?.count, scan.cold_files?.cold_files] },
  { id: 'duplicates', icon: CopyMinus, title: 'Identical copies', detail: 'The same file saved more than once.', read: (scan) => [scan.duplicates?.total_duplicate_size, scan.duplicates?.count, scan.duplicates?.duplicates] },
];

export function Storage() {
  const [path, setPath] = useState('C:/Users');
  const [scan, setScan] = useState(null);
  const [scanned, setScanned] = useState('');
  const [scanning, setScanning] = useState(false);
  const [error, setError] = useState(null);
  const [review, setReview] = useState(null);
  const [moving, setMoving] = useState(false);
  const notify = useSystemStore((state) => state.notify);
  const summary = useSystemStore((state) => state.intelligence?.diagnostic_report?.snapshot_summary);

  const used = summary?.disk_percent ?? 0;
  const total = summary?.disk_total_mb;
  // What the scan says can go. Files that are merely old are not counted.
  const removable = scan && /^c:/i.test(scanned) ? (scan.junk?.total_junk_size || 0) + (scan.duplicates?.total_duplicate_size || 0) : 0;
  const marked = total ? Math.min(Math.round(used * 10), Math.round((removable / (total * 1024 * 1024)) * 1000)) : 0;
  const scene = { groups: [], used, view: marked ? 'lift' : 'tank', paint: marked ? 'plain' : 'level', hot: used >= 90 && !scanning && !marked, marked, energy: 0.1, scanning };

  const runScan = async () => {
    setScanning(true);
    setError(null);
    try {
      const { data } = await storageApi.scan(path.trim());
      if (data.error) throw new Error(data.error);
      setScan(data);
      setScanned(path.trim());
    } catch (failure) {
      setError(errorMessage(failure, failure.message || 'This folder could not be scanned.'));
    } finally {
      setScanning(false);
    }
  };

  const recycle = async (paths) => {
    setMoving(true);
    try {
      const { data } = await storageApi.recycle(review.id, paths);
      const failed = data.total_failed || 0;
      notify(failed ? 'warn' : 'good', `${plural(data.total_deleted || 0, 'file')} moved to the Recycle Bin${failed ? `. ${plural(failed, 'file')} could not be moved, probably because an app is using ${failed === 1 ? 'it' : 'them'}.` : ''}`);
      setReview(null);
      runScan();
    } catch (failure) {
      notify('bad', errorMessage(failure, 'The files could not be moved.'));
    } finally {
      setMoving(false);
    }
  };

  return (
    <>
      <SceneHero
        load={loadBlocks}
        state={scene}
        hot={scene.hot}
        title={!summary ? 'Reading your drive' : used >= 90 ? 'Your drive is almost full' : total ? `${formatMb(total * (1 - used / 100))} free` : `${Math.round(100 - used)}% free`}
        detail={summary && `${Math.round(used)}% of your Windows drive is in use. Scan a folder to find what you may not need. You choose each file, and it goes to the Recycle Bin.`}
        note={total && (marked ? 'Mint blocks: temporary files and extra copies this scan found.' : `Each block is ${formatMb(total / 1000)} of your Windows drive.`)}
      >
      <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); runScan(); }}>
        <input
          aria-label="Folder to scan"
          value={path}
          onChange={(event) => setPath(event.target.value)}
          disabled={scanning}
          spellCheck={false}
          className="h-10 min-w-0 flex-1 rounded-lg border border-line-strong bg-raised px-3 disabled:opacity-60"
        />
        <Button type="submit" variant="primary" icon={FolderSearch} loading={scanning} disabled={!path.trim()}>{scanning ? 'Scanning' : 'Scan folder'}</Button>
      </form>
      </SceneHero>
      <div className="page">
      <div>
        {scanning && <Working title={`Looking through ${path}`} detail="A whole user folder can take up to a minute. You can keep using JOC meanwhile, but stay on this page to see the result." />}
        {!scanning && error && <LoadError onRetry={runScan}>{error}</LoadError>}
        {!scanning && !error && !scan && <Empty title="Nothing scanned yet">Start with your user folder, or enter a folder such as C:/Users/you/Downloads.</Empty>}
        {!scanning && !error && scan && (
          <>
            <p className="text-muted">
              Looked at {plural(scan.summary?.total_files || 0, 'file')} using {formatBytes(scan.summary?.scanned_bytes)}.
              {scan.summary?.truncated && ' This folder holds more files than JOC checks at once. Scan a smaller folder to see the rest.'}
            </p>
            <ul className="mt-4 divide-y divide-line rounded-xl border border-line">
              {KINDS.map((kind) => {
                const [size, count = 0, items = []] = kind.read(scan);
                return (
                  <li key={kind.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 px-5 py-4">
                    <kind.icon className="size-5 text-accent" aria-hidden />
                    <div className="min-w-[200px] flex-1">
                      <h2 className="text-base">{kind.title}</h2>
                      <p className="text-muted">{kind.detail}</p>
                    </div>
                    <div className="text-right">
                      <p className="numeral text-xl">{typeof size === 'string' ? size : formatBytes(size)}</p>
                      <p className="text-[13px] text-muted">{plural(count, kind.id === 'duplicates' ? 'set' : 'file')}</p>
                    </div>
                    <Button disabled={!items.length} onClick={() => setReview({ id: kind.id, items, total: count })}>Review</Button>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </div>
      {review && <CleanupReview type={review.id} items={review.items} total={review.total} busy={moving} onCancel={() => setReview(null)} onConfirm={recycle} />}
      </div>
    </>
  );
}
