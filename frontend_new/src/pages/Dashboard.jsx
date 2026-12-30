import React, { useState, useEffect } from 'react';
// Added missing LineChart, Line, and ReferenceLine imports
import { 
  AreaChart, 
  Area, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer, 
  LineChart, 
  Line, 
  ReferenceLine 
} from 'recharts';
import { Card } from '../components/Card';
import { Button } from '../components/Button';
import { SystemHealthScore } from '../components/SystemHealthScore';
import { EventStream } from '../components/EventStream';
import { useSystemData } from '../hooks/useSystemData';
import { systemApi, optimizerApi, autonomyApi } from '../api/client';
import { useSystemMode } from '../context/SystemModeContext';
import useSystemStore from '../store/useSystemStore';
import { AnimatePresence, motion as Motion } from 'framer-motion'; // Consistent alias
import {
  Activity,
  HardDrive,
  Zap,
  AlertTriangle,
  Cpu,
  Monitor,
  ShieldCheck,
  BrainCircuit,
  Trash2,
  CheckCircle2,
} from 'lucide-react';
import { cn } from '../utils/cn';
import { StatCardBg } from '../components/StatCardBg';
import { ProtocolBg } from '../components/ProtocolBg';
import { ThermalPanel } from '../components/thermal-panel';
import { ThermalPrediction } from '../components/thermal-prediction';
import { ModeControl } from '../components/mode-control';
import { LogsPanel } from '../components/logs-panel';

export function Dashboard() {
  const { stats, processes, anomalies, decisions, health, loading, error, events: historyEvents, forecast, addEvent } = useSystemData(15000);
  const { systemMode, setSystemMode } = useSystemMode();
  const thermal = useSystemStore((state) => state.thermal);
  const thermalPrediction = useSystemStore((state) => state.thermalPrediction);
  const wsEvents = useSystemStore((state) => state.events);
  const [chartData, setChartData] = useState([]);
  const [modeLoading, setModeLoading] = useState(false);
  const [boostLoading, setBoostLoading] = useState(false);
  const [flushLoading, setFlushLoading] = useState(false);
  const [autonomyEnabled, setAutonomyEnabled] = useState(false);
  const [autonomyLoading, setAutonomyLoading] = useState(false);
  const [protocolStatus, setProtocolStatus] = useState(null);
  const mergedEvents = wsEvents?.length ? wsEvents : historyEvents;

  useEffect(() => {
    let mounted = true;
    autonomyApi.getStatus().then((res) => {
      if (mounted && typeof res?.data?.enabled === 'boolean') {
        setAutonomyEnabled(res.data.enabled);
      }
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    if (!stats) return;
    const timestamp = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    setChartData(prev => {
      const next = [
        ...prev,
        {
          time: timestamp,
          cpu: stats.cpu.usage_percent,
          memory: stats.memory.percent,
        },
      ].slice(-40);
      return next;
    });
  }, [stats]);

  const quickStats = [
    { 
      name: 'CPU Usage', 
      value: stats?.cpu?.usage_percent || 0, 
      icon: Cpu, 
      color: 'text-accent-blue',
      chartData: chartData.map(d => ({ value: d.cpu })) 
    },
    { 
      name: 'Memory', 
      value: stats?.memory?.percent || 0, 
      icon: Activity, 
      color: 'text-purple-400',
      chartData: chartData.map(d => ({ value: d.memory }))
    },
    { 
      name: 'Disk Usage', 
      value: stats?.disk?.percent || 0, 
      icon: HardDrive, 
      color: 'text-emerald-400',
      chartData: [] 
    },
    { 
      name: 'Network', 
      value: 'Active', 
      icon: Monitor, 
      color: 'text-cyan-400',
      chartData: [] 
    },
  ];

  useEffect(() => {
    if (!protocolStatus) return;
    const timer = setTimeout(() => setProtocolStatus(null), 5000);
    return () => clearTimeout(timer);
  }, [protocolStatus]);

  const handleModeChange = async (modeId) => {
    if (modeLoading) return;
    setModeLoading(true);
    try {
      const result = await setSystemMode(modeId);
      const effectiveMode = result?.mode || modeId;
      addEvent(`Mode switched to ${modeId.toUpperCase()}`, 'config');
      setProtocolStatus({ type: 'success', message: `Mode set to ${String(effectiveMode).toUpperCase()}` });
    } catch (err) {
      const msg = err?.response?.data?.message || 'Failed to switch mode';
      setProtocolStatus({ type: 'error', message: msg });
    } finally {
      setModeLoading(false);
    }
  };

  const handleSystemBoost = async () => {
    if (boostLoading) return;
    setBoostLoading(true);
    try {
      const res = await optimizerApi.boost({ cpu_threshold: 30, max_processes: 10 });
      setProtocolStatus({ type: 'success', message: `Boost complete: ${res.data.processes?.length || 0} optimized` });
    } catch (err) {
      setProtocolStatus({ type: 'error', message: 'Boost protocol failed' });
    } finally {
      setBoostLoading(false);
    }
  };

  const handleCacheFlush = async () => {
    if (flushLoading) return;
    setFlushLoading(true);
    try {
      const res = await optimizerApi.cleanup({});
      const freedMB = (res.data.total_bytes_freed / (1024 * 1024)).toFixed(2);
      setProtocolStatus({ type: 'success', message: `Cache flushed: ${freedMB} MB recovered` });
    } catch (err) {
      setProtocolStatus({ type: 'error', message: 'Flush failed' });
    } finally {
      setFlushLoading(false);
    }
  };

  const handleFix = async (issue) => {
    if (!issue.best_action) return;
    try {
      const pid = issue.best_action.pid ?? issue.best_action.parameters?.pid ?? issue.evidence?.fix_action?.pid;
      await systemApi.fix(issue.best_action.action_type, issue.best_action.target, pid);
      addEvent(`Applied fix: ${issue.best_action.target}`, 'success');
    } catch (err) {
      addEvent(`Fix failed`, 'error');
    }
  };

  const handleToggleAutonomy = async () => {
    if (autonomyLoading) return;
    setAutonomyLoading(true);
    try {
      const next = !autonomyEnabled;
      const res = next ? await autonomyApi.enable() : await autonomyApi.disable();
      const updated = Boolean(res?.data?.enabled ?? next);
      setAutonomyEnabled(updated);
      addEvent(`Autonomy self-healing ${updated ? 'ENABLED' : 'DISABLED'}`, 'config');
      setProtocolStatus({
        type: 'success',
        message: `Autonomy self-healing ${updated ? 'ENABLED' : 'STANDBY'}`,
      });
    } catch (err) {
      setProtocolStatus({ type: 'error', message: 'Failed to toggle autonomy' });
    } finally {
      setAutonomyLoading(false);
    }
  };

  return (
    <div className="space-y-8 pb-12">
      <Motion.header initial={{ opacity: 0, y: -20 }} animate={{ opacity: 1, y: 0 }}>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-4xl font-bold tracking-tight text-white flex items-center gap-3 uppercase">
              <div className="p-3 rounded-2xl bg-zinc-900 border border-white/5">
                <ShieldCheck className="h-10 w-10 text-accent-blue" />
              </div>
              Intelligence Center
            </h1>
          </div>
          <div className="p-4 rounded-3xl bg-zinc-900 border border-white/5">
            <SystemHealthScore score={health || 100} />
          </div>
        </div>
      </Motion.header>

      <AnimatePresence>
        {protocolStatus && (
          <Motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className={cn(
              'flex items-center gap-4 rounded-2xl px-6 py-4 text-xs font-bold uppercase tracking-widest border',
              protocolStatus.type === 'success' ? 'bg-emerald-950/20 text-emerald-400 border-emerald-900/30' : 'bg-red-950/20 text-red-400 border-red-900/30'
            )}
          >
            {protocolStatus.type === 'success' ? <CheckCircle2 size={20} /> : <AlertTriangle size={20} />}
            <span>{protocolStatus.message}</span>
          </Motion.div>
        )}
      </AnimatePresence>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {quickStats.map((stat, idx) => {
          const value = typeof stat.value === 'number' ? stat.value : 0;
          const radius = 45;
          const circumference = 2 * Math.PI * radius;
          const offset = circumference - (value / 100) * circumference;

          const getStrokeColor = (v) => {
            if (v < 50) return '#10b981';
            if (v < 80) return '#FFB300';
            return '#FF3D57';
          };

          return (
            <Motion.div
              key={stat.name}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: idx * 0.1 }}
              className="relative overflow-hidden rounded-2xl bg-[#0A0D14]/80 border border-white/5 p-6 group cursor-pointer hover:border-cyan-500/30 transition-all"
            >
              <StatCardBg type={stat.name} />
              <div className="relative z-10 flex flex-col items-center">
                <div className="w-full flex justify-between items-start mb-4">
                  <div className="p-2 rounded-lg bg-zinc-900/50 border border-white/5">
                    <stat.icon className={cn("h-4 w-4", stat.color)} />
                  </div>
                  <span className="text-[10px] font-bold text-zinc-500 uppercase tracking-widest">{stat.name}</span>
                </div>
                <div className="relative h-32 w-32 flex items-center justify-center">
                  <svg className="absolute inset-0 h-full w-full -rotate-90">
                    <circle cx="64" cy="64" r={radius} stroke="#1e293b" strokeWidth="6" fill="transparent" />
                    <Motion.circle
                      cx="64" cy="64" r={radius}
                      stroke={getStrokeColor(value)}
                      strokeWidth="6" fill="transparent"
                      strokeDasharray={circumference}
                      animate={{ strokeDashoffset: offset }}
                      strokeLinecap="round"
                    />
                  </svg>
                  <span className="text-4xl font-bold text-white">{Math.round(value)}%</span>
                </div>
                <div className="w-full h-12 mt-4">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={stat.chartData}>
                      <Line type="monotone" dataKey="value" stroke={getStrokeColor(value)} strokeWidth={2} dot={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </Motion.div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <ThermalPanel thermal={thermal} />
        <ThermalPrediction prediction={thermalPrediction} />
      </div>

      <div className="grid grid-cols-1 gap-10 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-10">
          <Card title="Live Telemetry Analysis" description="System resource overhead audit" icon={Activity}>
            <div className="relative h-[400px] w-full mt-6 bg-zinc-950/50 rounded-xl p-6 border border-white/5 overflow-hidden">
              <div className="absolute top-8 right-8 z-20 flex flex-col gap-2 bg-black/60 p-3 border border-white/5 rounded-lg text-[10px] font-bold">
                <div className="flex items-center gap-3 uppercase"><div className="h-2 w-2 rounded-full bg-[#00E5FF]" />CPU Load</div>
                <div className="flex items-center gap-3 uppercase"><div className="h-2 w-2 rounded-full bg-[#BF5FFF]" />Memory Allocation</div>
              </div>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <defs>
                    <linearGradient id="cyberCpu" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#00E5FF" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#00E5FF" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="cyberMem" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#BF5FFF" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#BF5FFF" stopOpacity={0} />
                    </linearGradient>
                    <pattern id="dotGrid" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="0.5" fill="#334155" opacity="0.3" /></pattern>
                  </defs>
                  <rect width="100%" height="100%" fill="url(#dotGrid)" />
                  <XAxis dataKey="time" hide />
                  <YAxis domain={[0, 100]} stroke="#475569" fontSize={10} axisLine={false} tickLine={false} />
                  <Tooltip content={({ active, payload }) => active && payload ? (
                    <div className="bg-[#0D1117] border border-white/10 p-4 rounded-lg shadow-2xl text-[11px] font-bold">
                      <p className="text-[#00E5FF] uppercase">CPU Load: {payload[0].value?.toFixed(1)}%</p>
                      <p className="text-[#BF5FFF] uppercase font-bold mt-1">Memory: {payload[1].value?.toFixed(1)}%</p>
                    </div>
                  ) : null} />
                  <ReferenceLine y={80} stroke="#FFB300" strokeDasharray="4 4" />
                  <ReferenceLine y={95} stroke="#FF3D57" strokeDasharray="4 4" />
                  <Area type="monotone" dataKey="cpu" stroke="#00E5FF" fill="url(#cyberCpu)" strokeWidth={3} isAnimationActive={true} animationDuration={800} />
                  <Area type="monotone" dataKey="memory" stroke="#BF5FFF" fill="url(#cyberMem)" strokeWidth={3} isAnimationActive={true} animationDuration={800} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card title="Anomaly Detection" icon={BrainCircuit}>
            <div className="space-y-4 mt-6">
              <AnimatePresence mode="popLayout">
                {decisions.length > 0 ? decisions.map((issue, idx) => {
                  const severityColor = issue.confidence >= 0.8 ? '#00E676' : issue.confidence >= 0.5 ? '#FFB300' : '#FF3D57';
                  return (
                    <Motion.div
                      key={idx}
                      initial={{ opacity: 0, x: -20 }}
                      animate={{ opacity: 1, x: 0 }}
                      style={{ borderLeft: `4px solid ${severityColor}` }}
                      className="relative rounded-r-xl bg-[#0D1117] p-5 border border-white/5"
                    >
                      <ProtocolBg type="anomaly" />
                      <div className="relative z-10">
                        <div className="flex justify-between items-center mb-3">
                          <h4 className="font-bold text-white text-sm uppercase">{issue.title}</h4>
                          <span className="text-[10px] font-bold" style={{ color: severityColor }}>Confidence Score: {Math.round(issue.confidence * 100)}%</span>
                        </div>
                        <div className="bg-black/40 p-3 text-[11px] text-zinc-400 border border-white/5 rounded">
                           {issue.cause}
                        </div>
                        {issue.best_action && (
                          <button onClick={() => handleFix(issue)} className="mt-4 px-6 py-2 rounded-full text-[10px] font-bold bg-white/5 border border-white/10 hover:bg-white/10 transition-all uppercase tracking-widest">
                            Execute Resolution →
                          </button>
                        )}
                      </div>
                    </Motion.div>
                  );
                }) : (
                  <Motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="py-16 flex flex-col items-center border border-dashed border-white/10 rounded-2xl">
                    <div className="h-2 w-2 rounded-full bg-[#00E676] animate-ping mb-4" />
                    <p className="text-[#00E676] font-bold text-xs uppercase tracking-widest">All Systems Nominal</p>
                  </Motion.div>
                )}
              </AnimatePresence>
            </div>
          </Card>
        </div>

        <div className="space-y-10">
          <ModeControl
            systemMode={systemMode}
            thermal={thermal}
            thermalPrediction={thermalPrediction}
            modeLoading={modeLoading}
            onModeChange={handleModeChange}
            onStatus={setProtocolStatus}
          />

          <Card title="System Protocols" icon={Zap}>
            <div className="grid grid-cols-2 gap-5 mt-6">
              <Button variant="outline" className="flex-col h-28 bg-zinc-900 border-white/5 hover:border-amber-500/50 relative overflow-hidden transition-all" onClick={handleSystemBoost}>
                <ProtocolBg type="boost" />
                <Zap size={24} className="text-amber-500 mb-2" />
                <span className="text-[10px] font-bold uppercase tracking-widest">Performance Boost</span>
              </Button>
              <Button variant="outline" className="flex-col h-28 bg-zinc-900 border-white/5 hover:border-emerald-500/50 relative overflow-hidden transition-all" onClick={handleCacheFlush}>
                <ProtocolBg type="flush" />
                <Trash2 size={24} className="text-emerald-500 mb-2" />
                <span className="text-[10px] font-bold uppercase tracking-widest">Cache Cleanup</span>
              </Button>
              <Button
                variant="outline"
                disabled={autonomyLoading}
                className={cn(
                  "col-span-2 flex-row justify-between px-6 h-16 bg-zinc-900 border-white/5 transition-all",
                  autonomyEnabled ? "border-emerald-500/40 text-emerald-400" : "hover:border-cyan-500/40 text-zinc-400"
                )}
                onClick={handleToggleAutonomy}
              >
                <span className="flex items-center gap-3">
                  <BrainCircuit size={20} className={autonomyEnabled ? "text-emerald-400" : "text-cyan-400"} />
                  <span className="text-[10px] font-bold uppercase tracking-widest">Autonomy Self-Healing</span>
                </span>
                <span className={cn(
                  "px-3 py-1 rounded-full text-[9px] font-bold uppercase tracking-widest border",
                  autonomyEnabled
                    ? "bg-emerald-500/15 border-emerald-500/30 text-emerald-400"
                    : "bg-zinc-800 border-white/10 text-zinc-400"
                )}>
                  {autonomyEnabled ? "Active" : "Standby"}
                </span>
              </Button>
            </div>
          </Card>

          <LogsPanel events={mergedEvents} />
          <EventStream events={mergedEvents} />
        </div>
      </div>
    </div>
  );
}

