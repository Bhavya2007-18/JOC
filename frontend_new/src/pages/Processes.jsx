import React, { useState } from 'react';
import { ArrowDown, ChevronsDown, ChevronsUp, CircleX, Equal, Lock, MoreHorizontal, Pause, Play, Search } from 'lucide-react';
import { errorMessage, processApi, systemApi } from '../api/client';
import { Empty, LoadError, Loading, Menu, PageHeader } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { closeApp } from '../lib/actions';
import { appName } from '../lib/format';
import useSystemStore from '../store/useSystemStore';
import { cn } from '../utils/cn';

const COLUMNS = [
  { key: 'name', name: 'App' },
  { key: 'cpu_percent', name: 'Processor' },
  { key: 'memory_percent', name: 'Memory' },
];

function Share({ value, color }) {
  return (
    <span className="flex items-center justify-end gap-3">
      <span className="h-1 w-20 overflow-hidden rounded-full bg-track" aria-hidden>
        <span className="block h-full rounded-full" style={{ width: `${Math.min(100, value)}%`, background: color }} />
      </span>
      <span className="w-14 text-right">{value.toFixed(1)}%</span>
    </span>
  );
}

export function Processes() {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState('cpu_percent');
  const { data, error, refresh } = useFetch(() => systemApi.getProcesses(120), { interval: 5000 });
  const notify = useSystemStore((state) => state.notify);

  const rows = (data?.top_processes || [])
    .map((process) => ({ ...process, name: process.name || 'Unknown', cpu_percent: process.cpu_percent || 0, memory_percent: process.memory_percent || 0 }))
    .filter((process) => `${process.name} ${appName(process.name)} ${process.pid}`.toLowerCase().includes(query.trim().toLowerCase()))
    .sort((a, b) => (sort === 'name' ? appName(a.name).localeCompare(appName(b.name)) : b[sort] - a[sort]));

  const run = async (request, done, failed) => {
    try {
      const { data: result } = await request;
      notify(result.success ? 'good' : 'bad', result.success ? done : result.message || failed);
    } catch (failure) {
      notify('bad', errorMessage(failure, failed));
    }
    refresh();
  };
  const actions = ({ pid, name }) => {
    const app = appName(name);
    const priority = (level, text) => run(processApi.priority(pid, level), `${app} now has ${text} priority`, `Could not change the priority of ${app}.`);
    return [
      { label: 'Give high priority', icon: ChevronsUp, onSelect: () => priority(-10, 'high') },
      { label: 'Normal priority', icon: Equal, onSelect: () => priority(0, 'normal') },
      { label: 'Give low priority', icon: ChevronsDown, onSelect: () => priority(10, 'low') },
      { label: 'Pause', icon: Pause, onSelect: () => run(processApi.suspend(pid), `${app} is paused`, `Could not pause ${app}.`) },
      { label: 'Resume', icon: Play, onSelect: () => run(processApi.resume(pid), `${app} is running again`, `Could not resume ${app}.`) },
      { label: `Close ${app}`, icon: CircleX, onSelect: async () => (await closeApp(name, pid)) && refresh() },
    ];
  };

  return (
    <div className="page">
      <PageHeader title="Processes">Everything running on this PC, busiest first. Windows and your antivirus are locked so they cannot be closed by mistake.</PageHeader>
      <div className="relative mt-7 max-w-sm">
        <Search className="absolute top-3 left-3 size-4 text-faint" aria-hidden />
        <input
          type="search"
          aria-label="Find a process"
          placeholder="Find a process"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="h-10 w-full rounded-lg border border-line-strong bg-raised pr-3 pl-9 placeholder:text-faint"
        />
      </div>

      {error && !data && <div className="mt-6"><LoadError onRetry={refresh}>{errorMessage(error, 'The process list could not be loaded.')}</LoadError></div>}
      {!data && !error && <Loading>Reading processes</Loading>}
      {data && !rows.length && <div className="mt-6"><Empty title="No process matches">Try a shorter name or a process number.</Empty></div>}
      {rows.length > 0 && (
        <table className="mt-4 w-full border-collapse">
          <thead>
            <tr className="text-[13px] text-muted">
              {COLUMNS.map((column) => (
                <th key={column.key} scope="col" aria-sort={sort === column.key ? (column.key === 'name' ? 'ascending' : 'descending') : undefined} className={cn('sticky top-0 z-10 border-b border-line bg-panel py-2 font-medium', column.key === 'name' ? 'text-left' : 'text-right')}>
                  <button type="button" onClick={() => setSort(column.key)} className={cn('inline-flex items-center gap-1 rounded px-1 hover:text-text', sort === column.key && 'text-text')}>
                    {column.name}
                    <ArrowDown className={cn('size-3.5', sort !== column.key && 'invisible')} aria-hidden />
                  </button>
                </th>
              ))}
              <th scope="col" className="sticky top-0 z-10 w-14 border-b border-line bg-panel"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((process) => (
              <tr key={process.pid} className="row-hover border-b border-line">
                <td className="h-11 max-w-0 w-full truncate pl-1">
                  <span className="font-medium">{appName(process.name)}</span>
                  <span className="ml-2 text-[13px] text-faint">{process.pid}</span>
                </td>
                <td className="pl-6"><Share value={process.cpu_percent} color="var(--cpu)" /></td>
                <td className="pl-6"><Share value={process.memory_percent} color="var(--mem)" /></td>
                <td className="pl-4 text-right">
                  {process.protected ? (
                    <span className="grid size-8 place-items-center text-faint" title="Protected: Windows needs it"><Lock className="size-4" aria-label="Protected" /></span>
                  ) : (
                    <Menu label={`Actions for ${appName(process.name)}`} icon={MoreHorizontal} items={actions(process)} />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
