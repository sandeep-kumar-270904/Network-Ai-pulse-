# NetPulse AI — Technical Documentation

This document explains how **NetPulse AI** works internally from end to end. Each major subsystem is broken down in **simple English first**, followed by **function-level code mechanics, failure modes, troubleshooting steps, alternatives, and improvement paths** anchored directly to the repository source files.

---

## Table of Contents

1. [System Architecture & Runtime Lifecycle](#1-system-architecture--runtime-lifecycle)
2. [Database Schema & Persistence (`core/diagnostics.py`)](#2-database-schema--persistence-corediagnosticspy)
3. [System & Network Introspection (`core/system_metrics.py`, `backend/main.py`)](#3-system--network-introspection-coresystem_metricspy-backendmainpy)
4. [Active Diagnostics Engine (`core/diagnostics.py`)](#4-active-diagnostics-engine-corediagnosticspy)
5. [Synthetic Performance Engine (`core/engines.py`)](#5-synthetic-performance-engine-coreenginespy)
6. [Background Automation Scheduler (`backend/main.py`, `core/engines.py`)](#6-background-automation-scheduler-backendmainpy-coreenginespy)
7. [Analytics & Global Health Derivation (`core/engines.py`)](#7-analytics--global-health-derivation-coreenginespy)
8. [AI Anomaly Detection Engine (`core/engines.py`)](#8-ai-anomaly-detection-engine-coreenginespy)
9. [Alerts Lifecycle & Inventory Merge (`core/engines.py`)](#9-alerts-lifecycle--inventory-merge-coreenginespy)
10. [Platform Settings & Reports Persistence (`core/engines.py`, `backend/main.py`)](#10-platform-settings--reports-persistence-coreenginespy-backendmainpy)
11. [Frontend Architecture, Polling & Bundle Splitting (`frontend/src/`)](#11-frontend-architecture-polling--bundle-splitting-frontendsrc)
12. [Security, Performance & Scalability Analysis](#12-security-performance--scalability-analysis)

---

## 1. System Architecture & Runtime Lifecycle

### Simple Explanation
NetPulse AI runs as two decoupled processes during development: a Python **FastAPI** server on port `8000` that executes network tests and manages the SQLite database (`data/netpulse.db`), and a **React 18** single-page application served by Vite on port `5173` that polls health data, renders charts, and sends commands over HTTP.

### How It Starts Step-by-Step
1. `uvicorn backend.main:app --reload` imports `backend/main.py`.
2. Importing `core.diagnostics` immediately triggers module-level `_init_db()` (`core/diagnostics.py`), creating `data/` if missing, creating all 8 SQLite tables, applying additive column migrations on `events`, and seeding default automation jobs, settings, and report schedule templates if empty.
3. FastAPI enters `_lifespan(app)` (`backend/main.py`), writes a `"Uvicorn REST gateway online"` startup record via `log_event()`, and starts an asynchronous `asyncio.create_task(_scheduler_loop())` polling `tick_automation_scheduler()` via `asyncio.to_thread()` every 5 seconds.
4. On shutdown, `stop_event.set()` cleanly signals the background task to stop and awaits cancellation cleanly.

- **What happens without `_lifespan`:** Scheduled automation jobs would never fire automatically; operators would have to click **Run** manually every time.
- **If it fails:** If `_init_db()` cannot write `data/netpulse.db` (read-only mount or permissions), startup raises an `OperationalError` before accepting traffic.
- **Improvement:** Extract `_scheduler_loop()` out of multi-worker risk by moving it behind a file lock or single coordinator flag if scaled beyond `--workers 1`.

---

## 2. Database Schema & Persistence (`core/diagnostics.py`)

- **WHAT it is:** Embedded SQLite 3 database stored at `data/netpulse.db` (`DB_PATH` computed dynamically via `os.path.dirname`).
- **WHY it is required:** Replaces volatile in-memory Python/browser state so test history, operational alerts, custom nodes, anomaly overrides, settings, and reports survive server restarts.
- **WHERE it is used:** `core/diagnostics.py` (writes probe runs & events) and `core/engines.py` (reads/writes analytics, alerts, schedules, inventory, anomaly feedback, settings, and reports).
- **HOW it works internally:**
  1. `_init_db()` executes `CREATE TABLE IF NOT EXISTS` for 8 tables (`test_history`, `events`, `automation_jobs`, `inventory_nodes`, `anomaly_feedback`, `platform_settings`, `report_history`, `report_schedules`).
  2. Additive schema migration inspects `PRAGMA table_info(events)` and adds `status` (`'open'`) and `snoozed_until` (`NULL`) safely if upgrading an older database without dropping user data.
  3. Functions open short-lived `with sqlite3.connect(DB_PATH) as conn:` connections per call.
- **WHAT happens without it / IF IT FAILS:** Passing probes still return immediate JSON telemetry, but `_save_test_record()` and `log_event()` print errors and drop historical persistence, causing Overview/Analytics/History to appear empty on refresh.
- **Troubleshooting:** Check `get_database_info()` inside `/health` (`database_info.status` should be `"connected"`). Inspect locks or corruption using Python `sqlite3.connect('data/netpulse.db')`.
- **Testing & Isolation:** All automated tests use `monkeypatch.setattr(diag, "DB_PATH", temp_db)` and `monkeypatch.setattr(eng, "DB_PATH", temp_db)` against pytest `tmp_path` directories.
- **Alternatives & Why SQLite was selected:** PostgreSQL offers superior multi-writer concurrency but adds external service installation and credential management overhead. SQLite gives zero-setup ACID durability for a single-host developer/student workstation.
- **How to improve:** Enable Write-Ahead Logging (`PRAGMA journal_mode=WAL;`) in `_init_db()` and introduce a shared context-managed connection helper so concurrent background ticks and HTTP reads never hit `"database is locked"`.

---

## 3. System & Network Introspection (`core/system_metrics.py`, `backend/main.py`)

- **WHAT it is:** Read-only OS hardware, Python runtime, and passive local interface enumeration (`_system_info()`, `_network_environment()`, `get_local_network_environment()`, `get_host_compute_stats()`, `format_memory_bytes()`).
- **WHY it is required:** Establishes local host context (CPU, RAM, OS version, NIC speeds, IPv4/IPv6 bindings, MACs, default gateway, ARP cache) without sending unsolicited scan traffic onto external networks.
- **HOW it works:**
  1. `psutil` collects physical/logical CPU cores (`psutil.cpu_count`), memory percentages (`psutil.virtual_memory`), interface flags (`net_if_stats`), and address families (`net_if_addrs`: `AF_INET`, `AF_INET6` with `%scope` stripped, `AF_LINK` MACs).
  2. `get_default_gateway()` opens an unbound UDP socket `connect(("8.8.8.8", 80))` purely to inspect the kernel's chosen outbound source IP (`getsockname()[0]`) — **no UDP packet is transmitted** — and parses `route print 0.0.0.0` for the gateway IP, falling back to `<subnet>.1`.
  3. `get_arp_neighbors()` parses OS `arp -a` output and filters out multicast (`224.*`, `239.*`) and broadcast (`*.255`, `255.255.255.255`) rows.
- **WHAT IF `psutil` is missing or fails:** Both `_system_info()` and `get_local_network_environment()` catch `ImportError` and return safe fallbacks (`None` memory metrics, `"default"` interface bound to `socket.gethostbyname(hostname)`).
- **Alternatives & Improvement:** Replacing `route print` and `arp -a` regex parsing with `netifaces` or `scapy`/`ip route` per OS (`platform.system()`) would make gateway/neighbor discovery portable across Linux and macOS.

---

## 4. Active Diagnostics Engine (`core/diagnostics.py`)

### Target Sanitization (`_sanitize_target`)
- **WHAT / WHY:** Rejects empty targets or characters outside `^[a-zA-Z0-9.-]+$` (`ValueError`) before building shell commands in `ping`/`tracert`.
- **HOW it works if omitted:** Passing `8.8.8.8 && calc.exe` into `subprocess.run(cmd, shell=True)` would allow OS command injection!
- **Trade-off & Improvement:** Regex whitelist mitigates shell injection reliably for hostnames/IPv4, but **blocks valid IPv6 colons (`:`) and still runs with `shell=True`**. Replacing `shell=True` with `subprocess.run(["ping", ...], shell=False)` eliminates shell interpolation altogether and unlocks safe IPv6 probing.

### `execute_ping(target, count, packet_size, timeout_ms)`
1. Clamps arguments safely (`count: 1..15`, `packet_size: 16..1472`, `timeout_ms: 200..5000`).
2. Resolves hostname via `socket.gethostbyname()` (falling back silently if offline or already an IP).
3. Runs Windows `ping -n {count} -l {packet_size} -w {timeout_ms} {clean_target}`.
4. Parses `Reply from ... bytes=... time[=<]... TTL=...` and `Request timed out`. On timeout, records `"rtt_ms": None` (critical invariant: never `0.0`).
5. Computes `packet_loss_pct`, `min_rtt`, `max_rtt`, `avg_rtt`, and **RFC 3550-style inter-packet jitter** (`mean(|RTT[i] - RTT[i-1]|)` for consecutive successful replies).
6. Persists to `test_history` (`_save_test_record`), and fires alerts (`log_event`) on partial loss (`warning`), 100% loss (`critical`), or `avg_rtt > 120 ms` (`warning`).

### `execute_tcp_probe(target, port, count, timeout_ms)`
- Opens `socket.AF_INET, socket.SOCK_STREAM` sockets per sequence iteration, times `sock.connect((resolved_ip, port))` with `time.perf_counter()`, distinguishes `socket.timeout` (`"timed_out"`) from `ConnectionRefusedError` / OS errors (`"refused (<Type>)"`), closes sockets in `finally`, sleeps `0.15s` between probes, and calculates loss & jitter identically to ICMP ping.
- **Why needed:** Many cloud endpoints and firewalls drop ICMP echo packets while keeping TCP `:443`/`:80` open.

### `execute_traceroute(target, max_hops)`
- Clamps `max_hops` (`3..20`), invokes `tracert -d -h {max_hops} -w 500 {clean_target}` (`timeout=25s`), extracts hop numbers, IPs (`*` on timeout), and up to 3 RTT samples (`<1 ms` normalized to `1.0`), and records hop list + `reached` status.

---

## 5. Synthetic Performance Engine (`core/engines.py`)

### `_run_local_tcp_throughput(duration_sec, streams)`
- **WHY:** External public hosts cannot act as unbounded raw bandwidth sinks without an `iperf3` server.
- **HOW it works:**
  1. Binds an ephemeral TCP server socket on `("127.0.0.1", 0)` (`port = server_sock.getsockname()[1]`).
  2. Launches background accept thread + per-client handler threads (`conn.recv(65536)` accumulating byte counts safely under `bytes_lock`).
  3. Launches `streams` sender threads pushing `64 KB` buffers (`b"N" * 65536`) until `start_ts + duration_sec`.
  4. Joins threads cleanly, closes server socket, computes `megabits / elapsed` (`Mbps`) and returns `"throughput_mbps"`.
- **Important Interview Honest Note:** Because both sender and sink run on loopback `127.0.0.1`, this measures **OS kernel TCP stack / multi-stream concurrency capacity**, not physical ISP bandwidth!

### `_run_remote_tcp_stream_test(target, duration_sec, streams)`
- Probes `(443, 80, 53, 8000)` via `connect_ex` (`0.8s` timeout).
- If none respond (e.g., local router blocking TCP ports), executes large-frame `1024B` ICMP capacity ping (`throughput_mbps: None`).
- If a port is open, runs `streams` worker threads measuring concurrent TCP SYN-ACK connection rate (`connections_per_sec`), sending `HEAD / HTTP/1.0` when port is `80`, and computing loss/RTT/jitter honestly with `"throughput_mbps": None`.

### `_run_mtu_discovery(target)`
- Uses Windows `ping -n 1 -f -l <payload>` (DF **Don't Fragment** bit set) across anchor payloads `[1472, 1464, 1400, 1280, 548]`. If `1472` fails but a smaller payload succeeds, performs binary search (`while low <= high`, stopping when `abs(high - low) <= 8`) to pinpoint the largest unfragmented payload, adding `28` bytes (`20B` IPv4 + `8B` ICMP header) to report `discovered_mtu`.

---

## 6. Background Automation Scheduler (`backend/main.py`, `core/engines.py`)

- **WHAT / HOW:** `tick_automation_scheduler()` loads all rows from `automation_jobs`, skips disabled jobs, checks whether `last_run` is missing or `(now - last_dt).total_seconds() >= interval_seconds`, and calls `run_automation_job_now(job["id"])`.
- **How `run_automation_job_now` works:** Executes `execute_tcp_probe(..., port=443, count=2)` or `execute_ping(..., count=3)`, increments `run_count`, updates `last_run` and `last_status`, and logs an event (`"Automation Runner"`).
- **Failure Scenario & Limitation:** Notice interval checks execute sequentially inside a 5-second loop. If 10 enabled jobs timeout concurrently (~8–10s each), one tick takes > 60s and triggers drift. Replacing sequential execution with per-job `ThreadPoolExecutor` / async futures solves drift.

---

## 7. Analytics & Global Health Derivation (`core/engines.py`)

### Canonical Metric Invariant (`get_analytics_summary`)
- Accepts `window` (`"15m"`, `"1h"`, `"6h"`, `"24h"`, `"7d"`, `"all"`) and `limit`.
- Computes UTC `cutoff_iso = datetime.now(timezone.utc) - delta` and queries `test_history`.
- **Empty DB:** Returns `pass_rate_pct: None`, `p50_ms: None`, `p95_ms: None`, `p99_ms: None` (never fake `100.0%` or `0.0 ms`).
- **Failed runs (`status != "passed"` or `avg_rtt_ms is None`):** Emits `None` in `series["latency"]` and `series["jitter"]`, appends an entry to `outages[]`, and increments per-target failure counters. Frontend ECharts uses `connectNulls: false` and renders shaded outage `markArea` pins.
- **Percentile Math (`_percentile`):** Uses linear interpolation over sorted passing RTTs: `idx = (N - 1) * (p / 100.0)`, interpolating between `floor(idx)` and `ceil(idx)`.

### Global Health State Machine (`compute_global_health`)
Evaluates the **last 10** runs from `test_history` + `gateway_latency_ms`:
- `critical`: `consecutive_failures >= 3` OR `fail_ratio >= 0.5`
- `degraded`: `failed > 0` OR (`gateway_latency_ms is not None and gateway_latency_ms > 150`)
- `healthy`: all recent probes passed (`failed == 0`) or no probes recorded (`total == 0`)
When `degraded` or `critical`, inserts a deduplicated alert (`source = 'Health Monitor'`) only if level or message differs from the latest `Health Monitor` event.

---

## 8. AI Anomaly Detection Engine (`core/engines.py`)

- **WHAT / HOW (`run_ai_anomaly_analysis`):**
  1. Queries up to `limit` runs (`avg_rtt_ms IS NOT NULL`) plus operator overrides from `anomaly_feedback`.
  2. Returns `"need_more_samples"` if `< 3` samples exist.
  3. Extracts 4 numeric features per sample: `[avg_rtt_ms, jitter_ms, packet_loss_pct, max_rtt_ms]`.
  4. Computes `mean_rtt`, `std_rtt` (floor `1.0`), and `rtt_upper_threshold = mean_rtt + 1.5 * std_rtt`.
  5. If `>= 5` samples: fits `IsolationForest(contamination=0.15, random_state=42)` and extracts binary predictions (`-1` outlier, `1` inlier) + `decision_function()` margins. If `3–4` samples: uses Z-score fallback (`|z| > 1.8`).
  6. **Strict Label-Reason Agreement:** Evaluates explicit rules (`loss > 0.0%`, `avg_rtt > mean + 1.5σ`, `jitter > 10.0 ms`, `prediction == -1`). A sample is flagged if and only if `len(breached) > 0`, ensuring `"Normal"` never coexists with breached metrics!
  7. Checks `anomaly_feedback`: overrides flagged items to `classification = "false_positive"` with preserved rationale.
- **Trade-off & Improvement:** Fitting `IsolationForest` dynamically on the latest 500 samples requires zero offline training files and adapts to local baselines, but re-fits on every `POST /api/ai/analyze` call (`random_state=42` keeps outputs reproducible). For high-volume telemetry, persisting serialized baselines (`joblib`) on a schedule would reduce CPU overhead.

---

## 9. Alerts Lifecycle & Inventory Merge (`core/engines.py`)

- **Alerts (`get_events`, `update_event_state`, `bulk_update_event_state`):** Reads up to `500` events newest-first, normalizes `state` (`open | acknowledged | resolved`), evaluates dynamic snooze (`bool(snoozed_until and snoozed_until > now_iso)`), and preserves audit integrity during bulk actions.
- **Unified Inventory (`get_inventory_nodes`):** Combines 3 real sources into one list:
  1. Default gateway (`node-gw`)
  2. Live ARP neighbors (`get_arp_neighbors()`)
  3. Custom SQLite rows (`inventory_nodes`)
  Enriches every node inline with its latest `last_seen`, `avg_rtt_ms`, and `probe_status` from the most recent `500` `test_history` rows (matching bare IPs, `ip:port`, and `resolved_ip`).

---

## 10. Platform Settings & Reports Persistence (`core/engines.py`, `backend/main.py`)

- **Platform Settings (`GET/PUT /api/settings`, `POST /api/settings/reset`):**
  - `_validate_gateway_url()` rejects non-`http://`/`https://` URLs with HTTP `400`.
  - `save_platform_settings()` clamps `polling_interval_sec` (`2..30`), increments `revision`, sets UTC `updated_at`, logs an audit event, and updates row `id = 1` in `platform_settings`.
  - `Settings.tsx` keeps `localStorage` synchronized as a fast-boot mirror while respecting active unsaved form drafts.
- **Reports (`GET/POST/DELETE /api/reports/history`, `GET/POST/PATCH/DELETE /api/reports/schedules`):**
  - `save_report_entry()` stores CSV/JSON payloads up to `250,000` characters and prunes older records cleanly beyond the newest `25` entries (`DELETE ... WHERE id NOT IN (...)`).
  - `Reports.tsx` compiles previews client-side from live snapshot queries, calculates exact `Blob` byte sizes, triggers browser file download, and persists metadata/content to SQLite.

---

## 11. Frontend Architecture, Polling & Bundle Splitting (`frontend/src/`)

- **Code Splitting (`App.tsx`, `vite.config.ts`):** All 14 page modules are imported with `React.lazy` + `<Suspense fallback={<RouteFallback />}>`. Vite `manualChunks(id)` separates `react`/`react-router`/`react-dom`/`scheduler`, `echarts`, `zrender`, `@xyflow`, `lucide-react`, and `axios`. Result: initial entry JS (`index-*.js`) is **`57.52 kB`** (`16.34 kB` gzip) down from `1,856.23 kB`.
- **Dual-Theme Token System (`globals.css`, `chartTheme.ts`):** CSS custom properties define surface ladders (`--bg`, `--surface-1`, `--surface-2`, `--surface-3`), single brand accent (`--accent`), and semantic tokens (`--ok`, `--warn`, `--danger`, `--info`) for `[data-theme='dark']` and `[data-theme='light']`. ECharts and React Flow components read live computed tokens via `getChartPalette(theme)`.
- **Demo Mode (`DemoModeContext.tsx`, `utils/masking.ts`):** Deterministically masks IPv4, IPv6, `ip:port`, hostnames, and MAC addresses (`02:DE:MO:...`) without altering backend storage.
- **Chart Accessibility (`AccessibleChartFrame.tsx`):** Wraps ECharts instances with an interactive toggle to inspect raw tabular chart rows in semantic HTML `<table>` markup plus screen-reader live summaries.

---

## 12. Security, Performance & Scalability Analysis

| Area | Current State | Strength | Production Hardening Needed |
| :--- | :--- | :--- | :--- |
| **Input Validation** | Pydantic field bounds + `_sanitize_target()` regex | Prevents arbitrary shell characters & out-of-range parameters | Replace `shell=True` subprocess strings with argument arrays (`shell=False`) |
| **Network Safety** | Passive interface read (`scan_performed: false`); no default port sweeps | Safe for academic/enterprise LAN inspection | Add domain allowlists / SSRF IP blocklists for shared multi-user deployments |
| **Transport & Auth** | HTTP localhost (`127.0.0.1`), `allow_origins=["*"]` | Zero-friction local setup | Restrict CORS origins, add HTTPS reverse proxy, add JWT/API key auth |
| **Frontend Performance** | Code-split `57.52 kB` entry, client pagination (`25–250` rows), memoized grouping | Smooth UI at 500+ alert & history rows | Move pagination/filtering to SQL `LIMIT/OFFSET` if dataset grows past 10k+ rows |
| **Backend Concurrency** | Synchronous `sqlite3.connect` + single-worker uvicorn | Simple, deterministic, zero external infra | Enable SQLite WAL mode or migrate to PostgreSQL + async task queue |
