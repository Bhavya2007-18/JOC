import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import { systemApi } from '../api/client';
import useSystemStore from '../store/useSystemStore';

const SystemModeContext = createContext();

export function SystemModeProvider({ children }) {
  const [systemMode, setSystemModeState] = useState('smart');
  const [visualIntensity, setVisualIntensity] = useState(0.5);
  const [targetIntensity, setTargetIntensity] = useState(0.5);
  const [fallbackMetrics, setFallbackMetrics] = useState({ cpu: 0, memory: 0 });

  const connected = useSystemStore((state) => state.connected);
  const wsCpu = useSystemStore((state) => state.cpuUsage);
  const wsRam = useSystemStore((state) => state.ramUsage);
  const intelligence = useSystemStore((state) => state.intelligence);
  const thermal = useSystemStore((state) => state.thermal);
  const thermalPrediction = useSystemStore((state) => state.thermalPrediction);

  const cpuPercent =
    intelligence?.threat?.raw_inputs?.cpu ??
    (wsCpu > 0 ? wsCpu : fallbackMetrics.cpu);
  const memoryPercent =
    intelligence?.threat?.raw_inputs?.ram ??
    (wsRam > 0 ? wsRam : fallbackMetrics.memory);

  // Sync mode with backend on mount
  useEffect(() => {
    systemApi.getMode().then((res) => {
      if (res.data?.mode) {
        setSystemModeState(res.data.mode);
      }
    }).catch(() => {});
  }, []);

  // Lightweight fallback poll only while WebSocket is disconnected
  useEffect(() => {
    if (connected) return;
    let mounted = true;
    const pollStats = () => {
      systemApi.getStats().then((res) => {
        if (!mounted || !res?.data) return;
        setFallbackMetrics({
          cpu: res.data.cpu?.usage_percent || 0,
          memory: res.data.memory?.percent || 0,
        });
      }).catch(() => {});
    };
    pollStats();
    const timer = setInterval(pollStats, 10000);
    return () => {
      mounted = false;
      clearInterval(timer);
    };
  }, [connected]);

  const setSystemMode = useCallback(async (mode) => {
    const previousMode = systemMode;
    setSystemModeState(mode);
    try {
      const res = await systemApi.setMode(mode);
      const effectiveMode = res?.data?.mode || mode;
      if (effectiveMode !== mode) {
        setSystemModeState(effectiveMode);
      }
      return res?.data || { mode: effectiveMode };
    } catch (err) {
      setSystemModeState(previousMode);
      console.error('Failed to update system mode:', err);
      throw err;
    }
  }, [systemMode]);

  useEffect(() => {
    const modeBase = {
      chill: 0.15,
      smart: 0.45,
      beast: 0.85,
    }[systemMode] ?? 0.45;

    const cpuLoad = (cpuPercent || 0) / 100;
    const nextTarget = Math.min(1, Math.max(0, modeBase + cpuLoad * 0.25));
    setTargetIntensity(nextTarget);
  }, [systemMode, cpuPercent]);

  useEffect(() => {
    let frame;
    const lerp = () => {
      setVisualIntensity((prev) => {
        const diff = targetIntensity - prev;
        if (Math.abs(diff) < 0.001) return targetIntensity;
        return prev + diff * 0.05;
      });
      frame = requestAnimationFrame(lerp);
    };
    frame = requestAnimationFrame(lerp);
    return () => cancelAnimationFrame(frame);
  }, [targetIntensity]);

  const value = useMemo(() => ({
    systemMode,
    setSystemMode,
    visualIntensity,
    telemetry: {
      cpu: cpuPercent || 0,
      memory: memoryPercent || 0,
      thermalState: thermal?.state || 'COOL',
      thermalRisk: thermalPrediction?.risk || 'SAFE',
    },
  }), [systemMode, setSystemMode, visualIntensity, cpuPercent, memoryPercent, thermal, thermalPrediction]);

  return (
    <SystemModeContext.Provider value={value}>
      {children}
    </SystemModeContext.Provider>
  );
}

export function useSystemMode() {
  const context = useContext(SystemModeContext);
  if (!context) {
    throw new Error('useSystemMode must be used within a SystemModeProvider');
  }
  return context;
}
