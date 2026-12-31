import React, { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { autonomyApi, intelligenceApi, systemApi } from './api/client';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { connectWebSocket, disconnectWebSocket } from './lib/websocket';
import { History } from './pages/History';
import { Insights } from './pages/Insights';
import { Overview } from './pages/Overview';
import { Processes } from './pages/Processes';
import { Security } from './pages/Security';
import { Storage } from './pages/Storage';
import { StressTest } from './pages/StressTest';
import { Tweaks } from './pages/Tweaks';
import useSystemStore from './store/useSystemStore';

/** Fill the screen from one request each, without waiting for the first live update. */
function loadInitialState() {
  const { setState, setIntelligence, setRecent } = useSystemStore.getState();
  const ignore = () => {}; // the live connection brings the same data
  intelligenceApi.getFull().then(({ data }) => setIntelligence(data)).catch(ignore);
  systemApi.getUsage(5).then(({ data }) => setRecent(data.points)).catch(ignore);
  autonomyApi.getStatus().then(({ data }) => setState({ autopilot: Boolean(data.enabled), autopilotPractice: data.practice !== false })).catch(ignore);
  systemApi.getMode().then(({ data }) => data.mode && setState({ mode: String(data.mode).toLowerCase() })).catch(ignore);
}

export default function App() {
  useEffect(() => {
    loadInitialState();
    connectWebSocket();
    return disconnectWebSocket;
  }, []);

  return (
    <BrowserRouter>
      <ErrorBoundary>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Overview />} />
            <Route path="processes" element={<Processes />} />
            <Route path="tweaks" element={<Tweaks />} />
            <Route path="storage" element={<Storage />} />
            <Route path="security" element={<Security />} />
            <Route path="insights" element={<Insights />} />
            <Route path="stress-test" element={<StressTest />} />
            <Route path="history" element={<History />} />
            {/* Addresses from before the redesign */}
            <Route path="system" element={<Navigate to="/processes" replace />} />
            <Route path="intelligence" element={<Navigate to="/insights" replace />} />
            <Route path="session-report" element={<Navigate to="/insights" replace />} />
            <Route path="report" element={<Navigate to="/tweaks" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ErrorBoundary>
    </BrowserRouter>
  );
}
