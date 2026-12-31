import React from 'react';
import { ArrowRight, Sparkles } from 'lucide-react';
import { errorMessage, tweakApi } from '../api/client';
import { Button, LoadError, Loading, PageHeader, Section, Tag } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { getTweak, GROUPS } from '../lib/tweaks';
import useSystemStore from '../store/useSystemStore';

function Suggestion({ onOpen }) {
  const { data } = useFetch(() => tweakApi.suggest(), { interval: 30000 });
  if (!data?.recommended) return null;
  const tweak = getTweak(data.recommended);
  return (
    <div className="mt-7 flex flex-wrap items-center gap-4 rounded-xl border border-accent/50 bg-accent/8 px-5 py-4">
      <Sparkles className="size-5 text-accent" aria-hidden />
      <div className="min-w-[220px] flex-1">
        <h2 className="text-base">{tweak.title} would help right now</h2>
        <p className="text-muted">{data.reason}</p>
      </div>
      <Button variant="primary" onClick={() => onOpen(tweak.id)}>See what changes</Button>
    </div>
  );
}

export function Tweaks() {
  const { data, error, refresh } = useFetch(() => tweakApi.list());
  const setState = useSystemStore((state) => state.setState);
  const open = (id) => setState({ tweakId: id });
  const tweaks = (Array.isArray(data) ? data : data?.tweaks || []).map((tweak) => getTweak(tweak.id || tweak.tweak_id || tweak.name, tweak));

  return (
    <div className="page">
      <PageHeader title="What is bothering you?">Find the problem on the left. The fix next to it shows exactly what it would change on this PC, and nothing happens until you apply it.</PageHeader>
      <Suggestion onOpen={open} />
      {error && !data && <div className="mt-7"><LoadError onRetry={refresh}>{errorMessage(error, 'The tweaks could not be loaded.')}</LoadError></div>}
      {!data && !error && <Loading>Loading tweaks</Loading>}
      <div className="mt-9 space-y-9">
        {GROUPS.map((group) => ({ group, items: tweaks.filter((tweak) => tweak.group === group) })).filter(({ items }) => items.length).map(({ group, items }) => (
          <Section key={group} title={group}>
            <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
              {items.map((tweak) => (
                <li key={tweak.id}>
                  <button type="button" onClick={() => open(tweak.id)} className="group grid w-full grid-cols-[minmax(0,5fr)_40px_minmax(0,6fr)] items-stretch text-left">
                    <span className="flex items-center py-4 pr-2 pl-5 text-[15px] text-muted transition-colors group-hover:text-text">{tweak.problem}</span>
                    <span className="grid place-items-center text-faint"><ArrowRight className="size-5 transition-transform duration-200 group-hover:translate-x-1 group-hover:text-accent" aria-hidden /></span>
                    <span className="flex items-center gap-4 bg-raised/60 px-5 py-4 transition-colors group-hover:bg-hover">
                      <tweak.icon className="size-5 shrink-0 text-accent" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block text-[15px] font-semibold">{tweak.title}</span>
                        <span className="block text-muted">{tweak.summary}</span>
                      </span>
                      {tweak.permanent && <Tag>Cannot be undone</Tag>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Section>
        ))}
      </div>
    </div>
  );
}
