import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDown, ArrowRight, Fan, Pause, Play, RotateCcw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTweakRun } from '../hooks/useTweakRun';
import { changeMode } from '../lib/actions';
import { describeSystem } from '../lib/status';
import { buildStory, describeBlock, STORY_TWEAK } from '../lib/story';
import useSystemStore from '../store/useSystemStore';
import { cn } from '../utils/cn';
import { AnimatedNumber } from './AnimatedNumber';
import { PulseDial } from './PulseDial';
import { SceneCanvas } from './SceneCanvas';
import { Button, Loading, ToneIcon } from './ui';

const loadBlocks = () => import('../three/blocks');
const CHAPTER_SECONDS = 7;

function Now({ summary }) {
  const items = [['Processor', summary?.cpu_percent], ['Memory', summary?.memory_percent], ['Windows drive', summary?.disk_percent]];
  return (
    <dl className="mt-9 flex gap-[clamp(20px,3cqw,40px)]">
      {items.map(([name, value]) => (
        <div key={name}>
          <dt className="text-[13px] whitespace-nowrap text-muted">{name}</dt>
          <dd className="numeral text-[28px] leading-tight">{Number.isFinite(value) ? <><AnimatedNumber value={value} />%</> : '–'}</dd>
        </div>
      ))}
    </dl>
  );
}

function Apps({ apps, hot }) {
  const colors = [hot ? 'var(--hot)' : 'var(--cool)', 'var(--block-1)', 'var(--block-2)', 'var(--block-3)'];
  return (
    <ul className="mt-7 max-w-[420px] space-y-3">
      {apps.map((app, index) => (
        <li key={app.id}>
          <div className="flex justify-between gap-4">
            <span className="truncate font-medium">{app.name}</span>
            <span className="text-muted"><AnimatedNumber value={app.share} />%</span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-track">
            <div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${(app.share / apps[0].share) * 100}%`, background: colors[index] }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function Solution({ chapter, kind, tweak, run, checking }) {
  const mode = useSystemStore((state) => state.mode);
  const pending = useSystemStore((state) => state.modePending);
  const setState = useSystemStore((state) => state.setState);
  if (kind === 'heat') {
    return mode === 'chill'
      ? <p className="mt-7 flex items-center gap-2.5 font-medium"><ToneIcon tone="good" />Chill mode is on. Give it a minute.</p>
      : <Button variant="primary" size="lg" icon={Fan} loading={Boolean(pending)} className="mt-7" onClick={() => changeMode('chill')}>Switch to Chill mode</Button>;
  }
  if (run.error) {
    return (
      <div className="mt-6">
        <p role="alert" className="flex items-start gap-2.5"><ToneIcon tone="bad" className="mt-0.5" />{run.error}</p>
        <Button className="mt-4" onClick={run.reset}>Try again</Button>
      </div>
    );
  }
  if (!run.preview && !checking) return null;
  if (!run.preview) return <Loading className="mt-3">Checking this PC. Nothing changes yet.</Loading>;
  const elsewhere = kind === 'disk' ? ['/storage', 'Look for larger files'] : ['/processes', 'See what is running'];
  return (
    <div className="mt-7">
      <div className="flex flex-wrap items-center gap-3">
        {!chapter.empty && <Button variant="primary" size="lg" icon={tweak.icon} loading={run.busy} onClick={run.apply}>{run.busy ? 'Working on it' : tweak.title}</Button>}
        {!chapter.empty && <Button size="lg" disabled={run.busy} onClick={() => setState({ tweakId: tweak.id })}>See every change</Button>}
        {chapter.empty && <Link to={elsewhere[0]} className="inline-flex items-center gap-2 font-medium text-accent hover:underline">{elsewhere[1]}<ArrowRight className="size-4" aria-hidden /></Link>}
      </div>
      {!chapter.empty && tweak.caution && <p className="mt-4 max-w-[46ch] text-[13px] text-muted">{tweak.caution}</p>}
    </div>
  );
}

function Result({ chapter, tweak, run, onRestart }) {
  const compare = Number.isFinite(chapter.before) && Number.isFinite(chapter.after);
  return (
    <div className="mt-7">
      {compare && (
        <p className="flex items-center gap-4">
          <span><span className="block text-[13px] text-muted">Memory before</span><span className="numeral text-[34px] leading-tight text-muted">{Math.round(chapter.before)}%</span></span>
          <ArrowRight className="mt-4 size-6 text-faint" aria-hidden />
          <span><span className="block text-[13px] text-muted">After</span><span className="numeral text-[34px] leading-tight"><AnimatedNumber value={chapter.after} from={chapter.before} />%</span></span>
        </p>
      )}
      <div className="mt-7 flex flex-wrap gap-3">
        <Button variant="primary" size="lg" icon={RotateCcw} onClick={onRestart}>Back to now</Button>
        {!tweak.permanent && <Button size="lg" loading={run.busy} onClick={async () => (await run.undo()) && onRestart()}>Undo</Button>}
      </div>
    </div>
  );
}

function SceneLabels({ story, scene }) {
  const summed = scene.groups.reduce((sum, group) => sum + group.share, 0);
  const items = [
    ...scene.groups.map((group) => ({ id: group.id, name: group.name, share: group.share })),
    { id: 'rest', name: 'The rest', share: Math.max(0, scene.used - summed) },
    { id: 'free', name: story.kind === 'cpu' || story.kind === 'heat' ? 'Idle' : 'Free', share: 100 - scene.used },
  ];
  return items.map((item) => (
    <div key={item.id} data-label={item.id} aria-hidden className={cn('scene-label w-[clamp(68px,7.4cqw,100px)] text-center text-xs transition-opacity duration-500', scene.view === 'towers' ? 'opacity-100 delay-300' : 'opacity-0')}>
      <span className="line-clamp-2 leading-tight break-words text-muted">{item.name}</span>
      <span className="numeral block text-[15px]">{Math.round(item.share)}%</span>
    </div>
  ));
}

/**
 * The PC as a presentation: what is happening, why it matters, what causes it and
 * the way out, each on its own screen around one live model of the machine.
 */
export function Story({ onDetails }) {
  const intelligence = useSystemStore((state) => state.intelligence);
  const samples = useSystemStore((state) => state.samples);
  const live = describeSystem(intelligence).kind;
  const [kind, setKind] = useState(live);
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [drawn, setDrawn] = useState(true); // false without WebGL: then there are no blocks to explain
  const sections = useRef([]);
  const nav = useRef(null);
  const run = useTweakRun(STORY_TWEAK[kind] ?? null, active > 0);
  // The subject may change while the first chapter is up, never halfway through the story.
  if (kind !== live && ((active === 0 && !run.outcome) || kind === 'loading')) setKind(live);

  const summary = intelligence?.diagnostic_report?.snapshot_summary;
  const { chapters, tweak } = buildStory(kind, intelligence, run);
  const index = Math.min(active, chapters.length - 1);
  const chapter = chapters[index];
  const ids = chapters.map((item) => item.id).join();
  const solutionAt = chapters.findIndex((item) => item.id === 'solution');
  const scene = { ...chapter.scene, energy: Math.min(1, (summary?.cpu_percent || 0) / 100) };

  const go = useCallback((target) => sections.current[target]?.scrollIntoView({ behavior: 'smooth', block: 'start' }), []);

  useEffect(() => {
    // The chapter crossing the middle of the window is the one on stage.
    const observer = new IntersectionObserver((entries) => {
      const entry = entries.find((item) => item.isIntersecting);
      if (entry) setActive(Number(entry.target.dataset.index));
    }, { rootMargin: '-50% 0px -50% 0px' });
    sections.current.filter(Boolean).forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, [ids]);

  const outcome = run.outcome;
  useEffect(() => {
    if (outcome) go(sections.current.filter(Boolean).length - 1);
  }, [outcome, go]);

  // Playing stops at the way out: applying it is the user's decision.
  const last = solutionAt === -1 ? 0 : solutionAt;
  const advancing = playing && index < last;
  useEffect(() => {
    if (!advancing) return undefined;
    const timer = setTimeout(() => {
      go(index + 1);
      if (index + 1 >= last) setPlaying(false);
    }, CHAPTER_SECONDS * 1000);
    const stop = () => setPlaying(false);
    window.addEventListener('wheel', stop, { passive: true });
    return () => {
      clearTimeout(timer);
      window.removeEventListener('wheel', stop);
    };
  }, [advancing, index, last, go]);

  useEffect(() => {
    const onKeyDown = (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step || document.querySelector('dialog[open]')) return;
      if (event.target !== document.body && !nav.current?.contains(event.target)) return;
      setPlaying(false);
      go(index + step);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [index, go]);

  const play = () => {
    if (advancing) {
      setPlaying(false);
      return;
    }
    setPlaying(true);
    go(index >= last ? 0 : index + 1);
  };
  const restart = () => {
    go(0);
    run.reset();
  };

  return (
    <div className="@container relative">
      <div className="absolute inset-0">
        <div className="sticky top-0 h-screen overflow-hidden">
          <div className="glow glow-hot" data-on={scene.hot} />
          <div className="glow glow-cool" data-on={!scene.hot} />
          <SceneCanvas
            load={loadBlocks}
            state={scene}
            onFail={() => setDrawn(false)}
            fallback={<div className="absolute inset-y-0 right-[6%] grid w-[42%] place-items-center"><PulseDial samples={samples} headroom={intelligence?.diagnostic_report?.system_health_score ?? 0} /></div>}
          >
            <SceneLabels story={{ kind }} scene={scene} />
          </SceneCanvas>
        </div>
      </div>

      {chapters.map((item, position) => {
        const Title = position === 0 ? 'h1' : 'h2';
        return (
          <section
            key={item.id}
            ref={(element) => { sections.current[position] = element; }}
            data-index={position}
            aria-label={item.nav}
            className="pointer-events-none relative flex h-screen snap-start items-center pb-16 pl-[clamp(32px,5cqw,72px)]"
          >
            <div className="chapter w-[42cqw]" data-active={position === index}>
              {item.figure && (
                <p className="flex items-baseline gap-3">
                  <span className="numeral text-[clamp(76px,13cqw,168px)] leading-[0.86] text-hot"><AnimatedNumber value={item.figure.value} />{item.figure.unit}</span>
                </p>
              )}
              {item.figure && <p className="mt-3 text-[15px] text-muted">{item.figure.label}</p>}
              <Title
                aria-live={position === 0 ? 'polite' : undefined}
                className={cn('tracking-[-0.03em] [font-stretch:120%] [overflow-wrap:anywhere]', item.figure ? 'mt-7 text-[clamp(28px,3.6cqw,46px)]' : 'text-[clamp(38px,5.5cqw,72px)]', 'leading-[1.04]')}
              >
                {item.title}
              </Title>
              <p className="mt-5 max-w-[46ch] text-[clamp(15px,1.4cqw,18px)] leading-relaxed text-muted">{item.body}</p>
              <div className="pointer-events-auto">
                {item.id === 'now' && (
                  <>
                    {chapters.length > 1 && (
                      <div className="mt-8 flex flex-wrap gap-3">
                        <Button variant="primary" size="lg" icon={kind === 'clear' ? ArrowDown : tweak?.icon || Fan} onClick={() => go(kind === 'clear' ? 1 : solutionAt)}>{kind === 'clear' ? 'Look inside' : 'Go to the fix'}</Button>
                        {kind !== 'clear' && <Button size="lg" onClick={() => go(1)}>Show me why</Button>}
                      </div>
                    )}
                    <Now summary={summary} />
                  </>
                )}
                {item.apps && <Apps apps={item.apps} hot={item.scene.hot} />}
                {item.id === 'solution' && <Solution chapter={item} kind={kind} tweak={tweak} run={run} checking={active > 0} />}
                {item.id === 'result' && <Result chapter={item} tweak={tweak} run={run} onRestart={restart} />}
              </div>
            </div>
          </section>
        );
      })}

      <nav ref={nav} aria-label="Chapters" className="sticky bottom-0 z-10 -mt-[72px] flex h-[72px] items-center gap-2 pr-6 pl-[clamp(24px,4.4cqw,64px)]">
        {chapters.length > 1 && (
          <>
            <button type="button" onClick={play} aria-label={advancing ? 'Pause' : 'Play the story'} title={advancing ? 'Pause' : 'Play the story'} className="mr-2 grid size-10 shrink-0 place-items-center rounded-full border border-line-strong bg-raised transition-colors hover:bg-hover">
              {advancing ? <Pause className="size-4" aria-hidden /> : <Play className="ml-0.5 size-4" aria-hidden />}
            </button>
            {chapters.map((item, position) => (
              <button
                key={item.id}
                type="button"
                aria-current={position === index ? 'step' : undefined}
                onClick={() => { setPlaying(false); go(position); }}
                className={cn('group min-w-[clamp(56px,7cqw,92px)] pt-1 text-left text-[13px] font-medium transition-colors', position === index ? 'text-text' : 'text-muted hover:text-text')}
              >
                <span className="mb-2 block h-[3px] overflow-hidden rounded-full bg-line-strong/60">
                  <span
                    key={advancing && position === index ? 'run' : 'rest'}
                    className={cn('block h-full origin-left rounded-full bg-accent', advancing && position === index ? 'chapter-run' : 'transition-transform duration-500', position > index && 'scale-x-0')}
                    style={advancing && position === index ? { animationDuration: `${CHAPTER_SECONDS}s` } : undefined}
                  />
                </span>
                {item.nav}
              </button>
            ))}
          </>
        )}
        <p className="mr-3 ml-auto hidden text-[13px] text-faint @4xl:block">{drawn && describeBlock(kind, summary)}</p>
        <Button variant="ghost" className="ml-auto @4xl:ml-0" icon={ArrowDown} onClick={onDetails}>Details</Button>
      </nav>
    </div>
  );
}
