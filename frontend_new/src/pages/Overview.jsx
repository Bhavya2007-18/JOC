import React, { useRef, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { systemApi } from '../api/client';
import { EventList } from '../components/EventList';
import { IssueList } from '../components/IssueList';
import { PulseDial } from '../components/PulseDial';
import { Story } from '../components/Story';
import { UsageChart } from '../components/UsageChart';
import { AnimatedNumber } from '../components/AnimatedNumber';
import { Empty, LoadError, Loading, Meter, Section, Segmented, Switch } from '../components/ui';
import { useFetch } from '../hooks/useFetch';
import { setAutopilot } from '../lib/actions';
import { splitRate } from '../lib/format';
import { realTemperatures } from '../lib/status';
import { getTweak } from '../lib/tweaks';
import useSystemStore, { toSample } from '../store/useSystemStore';
import { fromTimeline, mergeEvents } from '../utils/events';

const QUICK = ['clean_ram', 'performance_boost', 'disk_cleanup'];
const RANGES = [
  { id: 60, name: '1 hour' },
  { id: 1440, name: '24 hours' },
  { id: 10080, name: '7 days' },
];

function Readout({ name, swatch, value, unit, meter, note }) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center gap-2 text-[13px] text-muted">
        {swatch && <span className="h-3 w-1 rounded-full" style={{ background: swatch }} aria-hidden />}
        {name}
      </dt>
      <dd className="mt-1">
        <span className="numeral text-[30px] leading-tight">{typeof value === 'number' ? <AnimatedNumber value={value} /> : value}</span>
        {unit && <span className="ml-1 text-muted">{unit}</span>}
        {meter !== undefined && <Meter value={meter} label={name} className="mt-2" />}
        {note && <span className="mt-1 block text-[13px] text-faint">{note}</span>}
      </dd>
    </div>
  );
}

function Readouts({ intelligence }) {
  const summary = intelligence?.diagnostic_report?.snapshot_summary;
  const { cpu, gpu } = realTemperatures(intelligence?.thermal);
  const percent = (value) => (Number.isFinite(value) ? [Math.round(value), '%', value] : ['–']);
  const [cpuValue, cpuUnit, cpuMeter] = percent(summary?.cpu_percent);
  const [memValue, memUnit, memMeter] = percent(summary?.memory_percent);
  const [diskValue, diskUnit, diskMeter] = percent(summary?.disk_percent);
  const [rate, rateUnit] = summary ? splitRate(summary.network_bytes_per_sec) : ['–'];
  const temperature = cpu ?? gpu;
  return (
    <dl className="grid grid-cols-3 gap-x-[clamp(20px,2.2vw,32px)] gap-y-6">
      <Readout name="Processor" swatch="var(--cpu)" value={cpuValue} unit={cpuUnit} meter={cpuMeter} />
      <Readout name="Memory" swatch="var(--mem)" value={memValue} unit={memUnit} meter={memMeter} />
      <Readout name="Windows drive" value={diskValue} unit={diskUnit} meter={diskMeter} />
      <Readout name="Network" value={rate} unit={rateUnit} />
      {temperature !== null && <Readout name={cpu !== null ? 'Processor temperature' : 'Graphics temperature'} value={Math.round(temperature)} unit="°C" />}
      <Readout name="Running processes" value={summary?.process_count?.toLocaleString() ?? '–'} />
    </dl>
  );
}

function Usage() {
  const [minutes, setMinutes] = useState(60);
  const { data, error, loading, refresh } = useFetch(
    async () => {
      const { data: usage } = await systemApi.getUsage(minutes);
      return { data: { minutes, now: usage.now, points: usage.points.map(toSample) } };
    },
    { interval: minutes === 60 ? 15000 : 60000, key: minutes }
  );
  const ready = data?.minutes === minutes;
  return (
    <Section title="Usage" actions={<Segmented label="Time range" options={RANGES} value={minutes} onChange={setMinutes} />}>
      <div className="min-h-[230px]">
        {error && !ready && <LoadError onRetry={refresh}>The usage history could not be loaded.</LoadError>}
        {!ready && !error && loading && <Loading>Loading usage</Loading>}
        {!ready && !error && !loading && <Loading>Loading usage</Loading>}
        {ready && data.points.length < 2 && <Empty title="No history yet">JOC saves a point every minute while it is open.</Empty>}
        {ready && data.points.length >= 2 && <UsageChart {...data} />}
      </div>
    </Section>
  );
}

export function Overview() {
  const intelligence = useSystemStore((state) => state.intelligence);
  const samples = useSystemStore((state) => state.samples);
  const autopilot = useSystemStore((state) => state.autopilot);
  const practice = useSystemStore((state) => state.autopilotPractice);
  const localEvents = useSystemStore((state) => state.events);
  const setState = useSystemStore((state) => state.setState);
  const { data: timeline, error: timelineError } = useFetch(() => systemApi.getTimeline(20), { interval: 15000 });

  const details = useRef(null);
  const events = mergeEvents(localEvents, (timeline?.events || []).map(fromTimeline)).slice(0, 6);

  return (
    <>
      <Story onDetails={() => details.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })} />
      <div ref={details} className="snap-start border-t border-line">
        <div className="page space-y-14">
        <div className="grid grid-cols-[minmax(0,1fr)_clamp(250px,25vw,340px)] items-center gap-x-[clamp(28px,4vw,56px)]">
          <Section title="Right now"><div className="mt-5"><Readouts intelligence={intelligence} /></div></Section>
          <figure className="m-0">
            <PulseDial samples={samples} headroom={intelligence?.diagnostic_report?.system_health_score ?? 0} />
            <figcaption className="mt-2 text-center text-[13px] text-faint">Last 5 minutes. Processor outwards, memory inwards.</figcaption>
          </figure>
        </div>

        <Usage />

        <div className="grid grid-cols-1 gap-x-14 gap-y-12 min-[1100px]:grid-cols-[minmax(0,1fr)_340px]">
          <Section title="Worth a look">
            <IssueList report={intelligence?.diagnostic_report} />
          </Section>
          <div className="space-y-10">
            <Section title="Quick fixes">
              <ul className="divide-y divide-line rounded-xl border border-line">
                {QUICK.map((id) => getTweak(id)).map((tweak) => (
                  <li key={tweak.id}>
                    <button type="button" onClick={() => setState({ tweakId: tweak.id })} className="row-hover flex w-full items-center gap-3 px-4 py-3 text-left">
                      <tweak.icon className="size-[18px] text-accent" aria-hidden />
                      <span className="flex-1 font-medium">{tweak.title}</span>
                      <ArrowRight className="size-4 text-faint" aria-hidden />
                    </button>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-[13px] text-faint">You see what will change before anything happens.</p>
            </Section>
            <Section title="Autopilot" actions={<Switch checked={Boolean(autopilot)} disabled={autopilot === null} onChange={setAutopilot} label="Autopilot" />}>
              <p className="text-muted">
                {practice
                  ? 'Practice only: JOC notes what it would do and changes nothing. '
                  : autopilot ? 'JOC fixes problems by itself when it is confident. ' : 'Let JOC fix problems by itself when it is confident. '}
                <Link to="/history?view=autopilot" className="font-medium text-accent hover:underline">See what it decided</Link>
              </p>
            </Section>
          </div>
        </div>

        <Section title="Recent activity" actions={<Link to="/history?view=activity" className="text-[13px] font-medium text-accent hover:underline">All activity</Link>}>
          {timelineError && !timeline ? <LoadError>Activity could not be loaded.</LoadError> : <EventList events={events} />}
        </Section>
        </div>
      </div>
    </>
  );
}
