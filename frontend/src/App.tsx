import React, { useState, useEffect, useCallback, Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AlertTriangle, RefreshCw, Activity, CheckCircle2, ArrowUpRight } from 'lucide-react';
import { Sidebar } from './components/layout/Sidebar';
import { TopBar, TimeRangeOption } from './components/layout/TopBar';
import { CommandPalette } from './components/ui/CommandPalette';
import { Skeleton } from './components/ui/Skeleton';
import { ToastProvider } from './components/ui/Toast';
import { ThemeMode } from './components/ui/ThemeToggle';
import { DemoModeProvider, useDemoMode } from './contexts/DemoModeContext';
import { formatTimestampUtc } from './utils/formatters';
import type { PlatformConfig } from './pages/Settings';
import {
  fetchHealth,
  fetchNetworkEnv,
  fetchPlatformSettings,
  fetchSystemInfo,
  getStoredGatewayUrl,
  setApiBaseUrl,
} from './services/api';
import { HealthResponse, GlobalHealthLevel } from './types';

const Overview = lazy(() => import('./pages/Overview').then((m) => ({ default: m.Overview })));
const Diagnostics = lazy(() => import('./pages/Diagnostics').then((m) => ({ default: m.Diagnostics })));
const Topology = lazy(() => import('./pages/Topology').then((m) => ({ default: m.Topology })));
const Inventory = lazy(() => import('./pages/Inventory').then((m) => ({ default: m.Inventory })));
const Performance = lazy(() => import('./pages/Performance').then((m) => ({ default: m.Performance })));
const Automation = lazy(() => import('./pages/Automation').then((m) => ({ default: m.Automation })));
const AIAnalysis = lazy(() => import('./pages/AIAnalysis').then((m) => ({ default: m.AIAnalysis })));
const Alerts = lazy(() => import('./pages/Alerts').then((m) => ({ default: m.Alerts })));
const TestHistory = lazy(() => import('./pages/History').then((m) => ({ default: m.TestHistory })));
const Analytics = lazy(() => import('./pages/Analytics').then((m) => ({ default: m.Analytics })));
const Reports = lazy(() => import('./pages/Reports').then((m) => ({ default: m.Reports })));
const SystemInfoPage = lazy(() => import('./pages/SystemInfo').then((m) => ({ default: m.SystemInfoPage })));
const SettingsPage = lazy(() => import('./pages/Settings').then((m) => ({ default: m.SettingsPage })));
const DesignSystemPage = lazy(() => import('./pages/DesignSystem').then((m) => ({ default: m.DesignSystemPage })));

const RouteFallback: React.FC = () => (
  <div className="space-y-6" aria-busy="true" aria-label="Loading view">
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-24 w-full" />
    </div>
    <Skeleton className="h-64 w-full" />
  </div>
);

const SIDEBAR_STORAGE_KEY = 'netpulse_sidebar_collapsed';
const THEME_STORAGE_KEY = 'netpulse_theme';
const TIMERANGE_STORAGE_KEY = 'netpulse_time_range';

const ROUTE_META: Record<string, { section: string; page: string; title: string; subtitle: string }> = {
  '/': {
    section: 'Observability',
    page: 'Overview',
    title: 'Network overview',
    subtitle: 'Host telemetry, gateway latency, and active interface status.',
  },
  '/topology': {
    section: 'Observability',
    page: 'Network Topology',
    title: 'Network topology',
    subtitle: 'Device map resolved from your default gateway and local ARP table.',
  },
  '/inventory': {
    section: 'Observability',
    page: 'Inventory',
    title: 'Infrastructure inventory',
    subtitle: 'Discovered local network peers, host adapters, and monitored targets.',
  },
  '/diagnostics': {
    section: 'Active Testing',
    page: 'Diagnostics',
    title: 'Network diagnostics',
    subtitle: 'ICMP echo probes, TCP port handshakes, and Layer-3 path traceroutes.',
  },
  '/performance': {
    section: 'Active Testing',
    page: 'Synthetic Tests',
    title: 'Synthetic tests',
    subtitle: 'Multi-stream TCP throughput, jitter stability bursts, and Path MTU checks.',
  },
  '/automation': {
    section: 'Active Testing',
    page: 'Automation',
    title: 'Test automation',
    subtitle: 'Scheduled background probe jobs and execution intervals.',
  },
  '/history': {
    section: 'Active Testing',
    page: 'Test History',
    title: 'Test history',
    subtitle: 'Execution log stored in the local telemetry database.',
  },
  '/ai-analysis': {
    section: 'Intelligence',
    page: 'Anomaly Detection',
    title: 'Anomaly detection',
    subtitle: 'IsolationForest scoring across recorded latency and packet loss telemetry.',
  },
  '/alerts': {
    section: 'Intelligence',
    page: 'Alerts & Events',
    title: 'Alerts and events',
    subtitle: 'Event stream for packet loss, latency thresholds, and scheduled runs.',
  },
  '/analytics': {
    section: 'Intelligence',
    page: 'Analytics',
    title: 'Performance analytics',
    subtitle: 'P50, P95, and P99 latency percentiles and longitudinal stability trends.',
  },
  '/reports': {
    section: 'Intelligence',
    page: 'Reports',
    title: 'Technical reports',
    subtitle: 'Export CSV latency datasets and JSON infrastructure audits.',
  },
  '/system': {
    section: 'System',
    page: 'System Info',
    title: 'System information',
    subtitle: 'Host hardware, operating system environment, and network interfaces.',
  },
  '/settings': {
    section: 'Settings',
    page: 'Platform',
    title: 'Platform settings',
    subtitle: 'Configure the API gateway connection, polling cadence, and safety policies.',
  },
  '/design-system': {
    section: 'System',
    page: 'UI Components',
    title: 'Component gallery',
    subtitle: 'Shared design tokens, interactive states, and accessible primitives in dark and light themes.',
  },
};

const AppLayout: React.FC = () => {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark') return saved;
    } catch {
      // Ignore storage restrictions
    }
    return 'dark';
  });

  const [timeRange, setTimeRange] = useState<TimeRangeOption>(() => {
    try {
      const saved = window.localStorage.getItem(TIMERANGE_STORAGE_KEY) as TimeRangeOption | null;
      if (saved && ['15m', '1h', '6h', '24h', '7d'].includes(saved)) return saved;
    } catch {
      // Ignore
    }
    return '1h';
  });

  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true';
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const [paletteOpen, setPaletteOpen] = useState<boolean>(false);

  const [gatewayUrl, setGatewayUrl] = useState<string>(() => getStoredGatewayUrl());
  const [pollingSec, setPollingSec] = useState<number>(() => {
    try {
      const val = Number(window.localStorage.getItem('netpulse_polling_sec'));
      return val >= 2 && val <= 30 ? val : 5;
    } catch {
      return 5;
    }
  });

  const [backendOnline, setBackendOnline] = useState<boolean>(true);
  const [gatewayLatencyMs, setGatewayLatencyMs] = useState<number | undefined>(undefined);
  const [lastSyncAt, setLastSyncAt] = useState<Date | null>(null);
  const [healthData, setHealthData] = useState<HealthResponse | null>(null);
  const [systemData, setSystemData] = useState<any | null>(null);
  const [networkEnvData, setNetworkEnvData] = useState<any | null>(null);
  const [isSyncing, setIsSyncing] = useState<boolean>(false);

  const location = useLocation();
  const navigate = useNavigate();

  const currentMeta = ROUTE_META[location.pathname] || {
    section: 'NetPulse AI',
    page: 'Workspace',
    title: 'NetPulse AI',
    subtitle: 'Network performance intelligence platform.',
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.classList.toggle('dark', theme === 'dark');
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage errors
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  const handleTimeRangeChange = useCallback((range: TimeRangeOption) => {
    setTimeRange(range);
    try {
      window.localStorage.setItem(TIMERANGE_STORAGE_KEY, range);
    } catch {
      // Ignore
    }
  }, []);

  const toggleSidebar = useCallback(() => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  const pollTelemetry = useCallback(async () => {
    const healthRes = await fetchHealth();

    if (healthRes.data) {
      setLastSyncAt(new Date());
      setBackendOnline(true);
      setGatewayLatencyMs(healthRes.latencyMs);
      setHealthData(healthRes.data);
    } else {
      setBackendOnline(false);
      setGatewayLatencyMs(undefined);
    }

    const [sysRes, netRes] = await Promise.all([fetchSystemInfo(), fetchNetworkEnv()]);
    if (sysRes.data) setSystemData(sysRes.data);
    if (netRes.data) setNetworkEnvData(netRes.data);
  }, []);

  const handleManualRefresh = useCallback(async () => {
    setIsSyncing(true);
    await pollTelemetry();
    setIsSyncing(false);
  }, [pollTelemetry]);

  useEffect(() => {
    let active = true;
    fetchPlatformSettings().then(({ settings }) => {
      if (!active || !settings) return;
      const poll = Math.max(2, Math.min(30, Number(settings.polling_interval_sec || 5)));
      setPollingSec(poll);
      try {
        window.localStorage.setItem('netpulse_polling_sec', String(poll));
        window.localStorage.setItem('netpulse_passive_only', String(settings.passive_enumeration));
        window.localStorage.setItem('netpulse_confirm_probes', String(settings.manual_target_selection));
        window.localStorage.setItem('netpulse_settings_rev', String(settings.revision));
        if (settings.updated_at) {
          window.localStorage.setItem('netpulse_settings_saved_at', settings.updated_at);
        }
      } catch {
        // Ignore storage restrictions
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    pollTelemetry();
    const interval = window.setInterval(pollTelemetry, pollingSec * 1000);
    return () => window.clearInterval(interval);
  }, [pollTelemetry, pollingSec]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen((prev) => !prev);
        return;
      }

      const target = e.target as HTMLElement | null;
      const isTyping =
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable);

      if (!isTyping && e.key === '[' && !e.metaKey && !e.ctrlKey && !e.altKey) {
        e.preventDefault();
        toggleSidebar();
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [toggleSidebar]);

  const handleSettingsSaved = useCallback(
    (cfg: PlatformConfig) => {
      setGatewayUrl(cfg.gatewayUrl);
      setPollingSec(cfg.pollingIntervalSec);
      setApiBaseUrl(cfg.gatewayUrl);
      handleManualRefresh();
    },
    [handleManualRefresh]
  );

  const { demoMode, toggleDemoMode, maskText } = useDemoMode();
  const maskedGateway = maskText(gatewayUrl);
  const isSettingsPage = location.pathname === '/settings';

  const probeStatus = healthData?.probe_health?.status;
  const globalHealth: GlobalHealthLevel = !backendOnline
    ? 'critical'
    : probeStatus === 'critical'
    ? 'critical'
    : probeStatus === 'degraded' || (gatewayLatencyMs !== undefined && gatewayLatencyMs > 150)
    ? 'degraded'
    : 'healthy';

  const globalHealthReason = !backendOnline
    ? `Gateway unreachable at ${maskedGateway}`
    : healthData?.probe_health?.reason ||
      (gatewayLatencyMs !== undefined && gatewayLatencyMs > 150
        ? `Gateway latency elevated (${gatewayLatencyMs} ms)`
        : 'All recent probes passed.');

  return (
    <div className="min-h-screen np-canvas text-[var(--text)] flex">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-[100] focus:px-4 focus:py-2 focus:rounded-[var(--radius-control)] focus:bg-[var(--accent)] focus:text-[var(--accent-ink)] focus:text-[13px] focus:font-semibold focus:shadow-lg"
      >
        Skip to main content
      </a>

      <Sidebar
        collapsed={collapsed}
        onToggle={toggleSidebar}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onOpenPalette={() => setPaletteOpen(true)}
        backendOnline={backendOnline}
        globalHealth={globalHealth}
        globalHealthReason={globalHealthReason}
        version="v1.0.0"
      />

      <div
        className={`flex-1 flex flex-col min-h-screen min-w-0 transition-[margin-left] duration-[var(--dur-layout)] ease-[var(--ease-out)] ${
          collapsed ? 'lg:ml-[72px]' : 'lg:ml-[264px]'
        }`}
      >
        <TopBar
          breadcrumbSection={currentMeta.section}
          breadcrumbPage={currentMeta.page}
          gatewayUrl={maskedGateway}
          gatewayLatencyMs={gatewayLatencyMs}
          backendOnline={backendOnline}
          globalHealth={globalHealth}
          globalHealthReason={globalHealthReason}
          lastSyncAt={lastSyncAt}
          pollingSec={pollingSec}
          timeRange={timeRange}
          onTimeRangeChange={handleTimeRangeChange}
          onSyncNow={handleManualRefresh}
          isSyncing={isSyncing}
          onOpenMobileMenu={() => setMobileOpen(true)}
          theme={theme}
          onToggleTheme={toggleTheme}
          demoMode={demoMode}
          onToggleDemoMode={toggleDemoMode}
        />

        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 w-full max-w-[1200px] min-w-0 mx-auto px-4 py-6 sm:px-6 lg:px-8 focus:outline-none"
        >
          {!backendOnline && (
            <div
              role="alert"
              className="mb-6 p-4 rounded-[var(--radius-card)] bg-[var(--danger-soft)] border border-[var(--danger)]/35 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="flex items-start gap-3 min-w-0">
                <AlertTriangle className="w-5 h-5 text-[var(--danger)] shrink-0 mt-1" aria-hidden="true" />
                <div className="space-y-0.5 min-w-0">
                  <p className="text-[14px] font-semibold text-[var(--text)]">
                    Gateway disconnected — {lastSyncAt ? `showing last known data from ${formatTimestampUtc(lastSyncAt)}` : 'no cached snapshot yet'}
                  </p>
                  <p className="text-[13px] text-[var(--text-secondary)]">
                    <span className="font-mono">{maskedGateway}</span> did not respond. Verify the FastAPI service is running or update your Gateway URL in Settings.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleManualRefresh}
                  className="h-10 px-3 rounded-[var(--radius-control)] bg-[var(--surface-1)] border border-[var(--border-strong)] text-[13px] font-medium text-[var(--text)] hover:bg-[var(--surface-3)] inline-flex items-center gap-2"
                >
                  <RefreshCw className={`w-4 h-4 ${isSyncing ? 'animate-spin' : ''}`} />
                  <span>Retry</span>
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/settings')}
                  className="h-10 px-3 rounded-[var(--radius-control)] text-[13px] font-medium text-[var(--accent)] hover:bg-[var(--accent-soft)] inline-flex items-center gap-2"
                >
                  <Activity className="w-4 h-4" />
                  <span>Check settings</span>
                </button>
              </div>
            </div>
          )}

          {backendOnline && location.pathname !== '/' && (
            <button
              type="button"
              onClick={() => navigate(globalHealth !== 'healthy' ? '/alerts' : '/analytics')}
              className={`mb-6 w-full p-3 rounded-[var(--radius-card)] border text-left flex flex-wrap items-center justify-between gap-2 transition-colors ${
                globalHealth === 'critical'
                  ? 'bg-[var(--danger-soft)] border-[var(--danger)]/35 hover:border-[var(--danger)]'
                  : globalHealth === 'degraded'
                  ? 'bg-[var(--warn-soft)] border-[var(--warn)]/35 hover:border-[var(--warn)]'
                  : 'bg-[var(--surface-1)] border-[var(--border)] hover:border-[var(--border-strong)]'
              }`}
            >
              <div className="flex items-center gap-2 min-w-0">
                {globalHealth === 'healthy' ? (
                  <CheckCircle2 className="w-4 h-4 text-[var(--ok)] shrink-0" aria-hidden="true" />
                ) : (
                  <AlertTriangle
                    className={`w-4 h-4 shrink-0 ${
                      globalHealth === 'critical' ? 'text-[var(--danger)]' : 'text-[var(--warn)]'
                    }`}
                    aria-hidden="true"
                  />
                )}
                <span className="text-[13px] font-medium text-[var(--text)] truncate">
                  {globalHealth === 'critical'
                    ? `Critical: ${globalHealthReason}`
                    : globalHealth === 'degraded'
                    ? `Degraded: ${globalHealthReason}`
                    : `Healthy: ${globalHealthReason}`}
                </span>
              </div>
              <span className="text-[12px] font-medium text-[var(--accent)] inline-flex items-center gap-1 shrink-0">
                <span>{globalHealth !== 'healthy' ? 'Inspect alerts' : 'View analytics'}</span>
                <ArrowUpRight className="w-4 h-4" aria-hidden="true" />
              </span>
            </button>
          )}

          {!isSettingsPage && (
            <div className="mb-6 space-y-1">
              <h1 className="np-page-title">{currentMeta.title}</h1>
              <p className="np-helper">{currentMeta.subtitle}</p>
            </div>
          )}

          <Suspense fallback={<RouteFallback />}>
            <Routes>
              <Route
                path="/"
                element={
                  <Overview
                    backendOnline={backendOnline}
                    gatewayLatencyMs={gatewayLatencyMs}
                    health={healthData}
                    system={systemData}
                    networkEnv={networkEnvData}
                    timeRange={timeRange}
                    theme={theme}
                  />
                }
              />
              <Route path="/diagnostics" element={<Diagnostics />} />
              <Route path="/topology" element={<Topology theme={theme} timeRange={timeRange} />} />
              <Route path="/inventory" element={<Inventory networkEnv={networkEnvData} />} />
              <Route path="/performance" element={<Performance theme={theme} />} />
              <Route path="/automation" element={<Automation />} />
              <Route path="/ai-analysis" element={<AIAnalysis theme={theme} />} />
              <Route path="/alerts" element={<Alerts />} />
              <Route path="/history" element={<TestHistory />} />
              <Route path="/analytics" element={<Analytics timeRange={timeRange} theme={theme} />} />
              <Route path="/reports" element={<Reports timeRange={timeRange} />} />
              <Route
                path="/system"
                element={
                  <SystemInfoPage
                    system={systemData}
                    networkEnv={networkEnvData}
                    backendOnline={backendOnline}
                  />
                }
              />
              <Route
                path="/settings"
                element={
                  <SettingsPage
                    backendOnline={backendOnline}
                    gatewayLatencyMs={gatewayLatencyMs}
                    sidebarCollapsed={collapsed}
                    onConfigSaved={handleSettingsSaved}
                    onRetryGateway={handleManualRefresh}
                  />
                }
              />
              <Route
                path="/design-system"
                element={<DesignSystemPage theme={theme} onToggleTheme={toggleTheme} />}
              />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onSyncNow={handleManualRefresh}
        onToggleSidebar={toggleSidebar}
        onToggleTheme={toggleTheme}
        demoMode={demoMode}
        onToggleDemoMode={toggleDemoMode}
      />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <DemoModeProvider>
      <ToastProvider>
        <BrowserRouter>
          <AppLayout />
        </BrowserRouter>
      </ToastProvider>
    </DemoModeProvider>
  );
};

export default App;
