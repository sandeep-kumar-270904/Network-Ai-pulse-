# NetPulse AI

**Full-Stack Network Diagnostics, Synthetic Benchmarking, and Anomaly Detection Workbench**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18%20%2B%20TypeScript-61DAFB?logo=react&logoColor=000)](https://react.dev/)
[![SQLite](https://img.shields.io/badge/SQLite-Local%20Persistence-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Pytest](https://img.shields.io/badge/Pytest-71%20Passing-0A9EDC?logo=pytest&logoColor=white)](./TESTING_GUIDE.md)

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Motivation Behind the Project](#3-motivation-behind-the-project)
4. [Project Objectives](#4-project-objectives)
5. [Real-World Use Cases](#5-real-world-use-cases)
6. [Key Implemented Features](#6-key-implemented-features)
7. [Technology Stack & Selection Rationale](#7-technology-stack--selection-rationale)
8. [System Architecture](#8-system-architecture)
9. [End-to-End Application Workflow](#9-end-to-end-application-workflow)
10. [Project Folder Structure](#10-project-folder-structure)
11. [Prerequisites](#11-prerequisites)
12. [Step-by-Step Installation](#12-step-by-step-installation)
13. [Configuration Instructions](#13-configuration-instructions)
14. [How to Run the Application](#14-how-to-run-the-application)
15. [How to Use the Application](#15-how-to-use-the-application)
16. [Screenshots & Visual Evidence](#16-screenshots--visual-evidence)
17. [Sample Inputs and Outputs](#17-sample-inputs-and-outputs)
18. [Testing Methodology](#18-testing-methodology)
19. [Observed Build & Test Results](#19-observed-build--test-results)
20. [Error Handling and Reliability](#20-error-handling-and-reliability)
21. [Engineering Challenges & Solutions](#21-engineering-challenges--solutions)
22. [Current Limitations](#22-current-limitations)
23. [Future Enhancements](#23-future-enhancements)
24. [Key Technical Learnings](#24-key-technical-learnings)
25. [Deployment Notes](#25-deployment-notes)
26. [Documentation Suite & Author Information](#26-documentation-suite--author-information)

---

## 1. Project Overview

**NetPulse AI** is a single-host network diagnostics, telemetry analytics, and monitoring workbench built with a **FastAPI** backend (`backend/main.py`), an OS-level probing and machine-learning core (`core/`), **SQLite** persistence (`data/netpulse.db`), and a **React 18 + TypeScript + Vite** frontend (`frontend/`).

Rather than displaying static or fabricated metrics, every KPI, latency percentile, outage band, topology edge, alert, and anomaly score in NetPulse AI traces back to real OS network calls (`ping`, `tracert`, `arp -a`, `route print`, raw TCP socket connects, loopback socket sinks, `psutil` adapter enumeration) stored in SQLite.

---

## 2. Problem Statement

Developers, home-lab administrators, and junior network engineers typically troubleshoot connectivity issues using fragmented terminal commands (`ping`, `tracert`, `netstat`, `curl`, `arp`) whose outputs disappear as soon as the terminal closes. Without longitudinal history:

- Intermittent packet loss or latency jitter goes unrecorded between manual checks.
- It is hard to correlate host interface state, gateway reachability, and service port health in one place.
- Failed measurements are often conflated with `0 ms` latency in naive dashboards, hiding outages rather than flagging them.

---

## 3. Motivation Behind the Project

NetPulse AI was engineered to bridge low-level computer networking fundamentals (ICMP, TCP 3-way handshakes, Path MTU fragmentation, ARP tables, RFC 3550 jitter) with full-stack software engineering practices: typed REST contracts, relational persistence, unsupervised ML anomaly scoring, responsive UI design tokens, WCAG AA accessibility, and reproducible automated tests.

---

## 4. Project Objectives

| # | Objective | Status | Implementation Evidence |
| :--- | :--- | :--- | :--- |
| 1 | Passive host hardware & interface inspection without external port sweeps | Implemented | `core/system_metrics.py`, `backend/main.py` (`/api/system`, `/api/network-environment`) |
| 2 | Real ICMP, TCP port handshake, and Layer-3 traceroute execution | Implemented | `core/diagnostics.py` (`execute_ping`, `execute_tcp_probe`, `execute_traceroute`) |
| 3 | Synthetic throughput, RFC 3550 jitter burst, and Path MTU discovery | Implemented | `core/engines.py` (`execute_performance_benchmark`) |
| 4 | Truthful analytics: gap-preserving outages, P50/P95/P99, single pass-rate definition | Implemented | `core/engines.py` (`get_analytics_summary`, `compute_global_health`) |
| 5 | Background cron-like probe scheduling & alert lifecycle management | Implemented | `backend/main.py` (`_lifespan`), `core/engines.py` (`tick_automation_scheduler`, alerts) |
| 6 | Unsupervised ML anomaly scoring with operator false-positive overrides | Implemented | `core/engines.py` (`run_ai_anomaly_analysis`, `IsolationForest`) |
| 7 | Persisted configuration, report exports, privacy masking, and accessible UI | Implemented | SQLite tables `platform_settings`, `report_history`, `report_schedules`; `DemoModeContext` |

---

## 5. Real-World Use Cases

1. **ISP / Wi-Fi Stability Auditing:** Schedule 60-second background ICMP checks against your default gateway and `1.1.1.1` / `8.8.8.8` to distinguish local Wi-Fi drops from upstream WAN packet loss.
2. **Service Reachability Verification:** Use TCP handshake probes (`:443`, `:80`, `:53`, `:8000`, or custom ports) when raw ICMP is blocked by firewalls.
3. **MTU Fragmentation Troubleshooting:** Run Path MTU discovery (`ping -f -l`) across VPN tunnels or PPPoE links to detect sub-1500-byte bottlenecks.
4. **Portfolio & Engineering Demonstration:** Toggle **Demo Mode** to deterministically mask real LAN hostnames, IP addresses, and MAC addresses before capturing screenshots or live-demoing.

---

## 6. Key Implemented Features

### Implemented
- **14 Code-Split Operator Views (`React.lazy` + `Suspense`):** Overview, Network Topology, Inventory, Diagnostics, Synthetic Tests, Automation, Test History, Anomaly Detection, Alerts & Events, Analytics, Reports, System Info, Platform Settings, and UI Component Gallery (`/design-system`).
- **Real Active Probing:** ICMP echo (`ping`), TCP 3-way connect RTT measurement (`socket.connect`), traceroute hop parser (`tracert`), multi-stream TCP loopback throughput sink / external TCP concurrency probe, 12-packet jitter burst, and binary-search Path MTU discovery.
- **Canonical Health & Analytics Engine:** Derives `healthy` / `degraded` / `critical` strictly from recent probe failures and gateway latency (`> 150 ms`), computes linear-interpolated `P50`/`P95`/`P99` percentiles, preserves `null` on failed probes, and shares one `pass_rate_pct` window definition across Overview and Analytics.
- **Anomaly Detection Engine:** Trains `sklearn.ensemble.IsolationForest(contamination=0.15, random_state=42)` (falling back to Z-score baseline when `< 5` samples exist) alongside explicit threshold rules (`packet_loss > 0%`, `jitter > 10.0 ms`, `RTT > mean + 1.5σ`) with SQLite-persisted false-positive suppression.
- **Alert Grouping & Lifecycle:** Persistent `open`, `acknowledged`, and `resolved` states plus timed snooze (`15m`/`1h`/`24h`), bulk actions, de-duplication, and 500+ row pagination.
- **SQLite Storage for Reports & Settings:** Archived report history (latest 25 exports), recurring report schedule definitions, and platform settings revisions stored in `data/netpulse.db` with `localStorage` fallback cache.
- **Accessibility & Dual Theme UI:** Dark and Light palettes (`globals.css`, `chartTheme.ts`), `AccessibleChartFrame` HTML data-table toggle for ECharts, skip link, keyboard shortcuts (`Cmd/Ctrl+K`, `[`, `Cmd/Ctrl+S`), and Undo-capable destructive confirmations.

### Planned / Not Implemented
- Multi-user authentication, RBAC, TLS termination, external remote `iperf3` server coordination, email/Webhook delivery workers for scheduled reports, and Linux/macOS native CLI flags for `ping`/`tracert`/`route`.

---

## 7. Technology Stack & Selection Rationale

| Layer | Choice | Why Selected Over Alternatives |
| :--- | :--- | :--- |
| **API Framework** | **FastAPI + Uvicorn + Pydantic** | Strong type validation at HTTP boundaries, built-in OpenAPI `/docs`, async `lifespan` hook for background probe ticks (simpler than Flask + Celery for a single-host tool). |
| **Networking Core** | **Python `socket`, `subprocess`, `psutil`** | Direct control over TCP connect handshakes and passive NIC enumeration without requiring external packet daemons or C compiler toolchains. |
| **Database** | **SQLite 3 (`data/netpulse.db`)** | Zero-configuration ACID embedded persistence suited for single-node telemetry; easily backupable as one file (unlike PostgreSQL requiring a separate server). |
| **ML Engine** | **`scikit-learn` (`IsolationForest`) + `numpy`/`pandas`** | Lightweight unsupervised outlier detection over 4 numeric telemetry features without heavyweight deep-learning runtimes. |
| **Frontend UI** | **React 18 + TypeScript + Vite 5 + Tailwind CSS** | Fast Vite HMR, compile-time API contract checking, explicit `manualChunks` bundle splitting, and utility-driven CSS variable theming. |
| **Data Visualization** | **Apache ECharts 5 + React Flow (`@xyflow/react`)** | High-density canvas time-series with zoom/outage `markArea` bands (ECharts) paired with interactive zoomable topology node graphs (React Flow). |
| **Testing** | **`pytest` + FastAPI `TestClient` + `tsc -b`** | Isolates DB tests via `monkeypatch` + `tmp_path` without touching production data and verifies TypeScript interfaces before bundling. |

---

## 8. System Architecture

```mermaid
flowchart TB
    Browser["Operator Browser\nReact 18 + TypeScript + Vite (:5173)\n14 Lazy Routes · Dual Dark/Light Tokens · Demo Masking"]
    API["FastAPI REST Gateway (:8000)\nbackend/main.py\nPydantic Schemas · CORS · Global Error Handler"]
    Lifespan["Background Scheduler Loop\n_lifespan() wakes every 5s"]

    subgraph Core ["Core Modules (core/)"]
        SysMetrics["core/system_metrics.py\npsutil adapters, CPU, RAM"]
        Diag["core/diagnostics.py\n_init_db, execute_ping,\nexecute_tcp_probe, execute_traceroute,\ngateway & ARP parser"]
        Engines["core/engines.py\nBenchmarks, Scheduler, Alerts,\nAnalytics, IsolationForest ML,\nInventory, Reports, Settings"]
    end

    DB[("SQLite Database\ndata/netpulse.db\n8 Relational Tables")]
    OS["Local OS & Network\nping / tracert / arp -a /\nsocket connect / NIC tables"]

    Browser <-->|"HTTP JSON (Axios)"| API
    Lifespan -->|"tick_automation_scheduler()"| Engines
    API --> SysMetrics
    API --> Diag
    API --> Engines
    Diag <--> OS
    Engines --> Diag
    SysMetrics --> OS
    Diag <--> DB
    Engines <--> DB
```

For additional sequence, state, and ML pipeline diagrams, see [docs/ARCHITECTURE_DIAGRAMS.md](./docs/ARCHITECTURE_DIAGRAMS.md).

---

## 9. End-to-End Application Workflow

1. **Startup:** Uvicorn boots `backend/main.py`. Importing `core/diagnostics.py` executes `_init_db()`, ensuring all 8 tables and baseline seed rows exist in `data/netpulse.db`. The FastAPI `_lifespan` context logs a startup event and launches a 5-second background scheduler task.
2. **Client Hydration & Polling:** React loads the shell (`index-*.js`, `57.52 kB`), fetches `GET /api/settings` to sync polling cadence (`2–30s`), and starts polling `GET /health`, `GET /api/system`, and `GET /api/network-environment`.
3. **Diagnostic Execution:** When an operator clicks **Run probe** on `/diagnostics`, React dispatches `POST /api/diagnostics/ping` (or `/tcp-probe` / `/traceroute`) with an `AbortController`. The backend sanitizes the target, executes real probes, logs threshold alerts (`packet_loss > 0%` or `avg_rtt > 120 ms`), writes a record to `test_history`, and returns structured metrics + raw replies.
4. **Aggregation & Intelligence:** `/analytics` and Overview query `GET /api/analytics?window=1h` so KPI cards, sparklines, outage `markArea` bands, and `compute_global_health()` always read from the same SQLite rows. `/ai-analysis` triggers `POST /api/ai/analyze` to score telemetry with `IsolationForest`.
5. **Configuration & Exports:** `/settings` writes updates to `PUT /api/settings` (`platform_settings`), while `/reports` previews datasets client-side and saves generated CSV/JSON artifacts (`report_history`) and delivery cadences (`report_schedules`) to SQLite.

---

## 10. Project Folder Structure

```text
netpulse-ai/
├── backend/
│   └── main.py                  # FastAPI application, 34 route handlers, Pydantic schemas, _lifespan loop
├── core/
│   ├── diagnostics.py           # _init_db() (8 SQLite tables), _sanitize_target(), ICMP/TCP/Tracert, ARP/gateway
│   ├── engines.py               # Throughput/Jitter/MTU, Automation runner, Alerts, Analytics, IsolationForest, Reports/Settings CRUD
│   └── system_metrics.py        # OS compute stats, byte formatting, passive NIC/IP enumeration
├── data/                        # Runtime directory holding netpulse.db (SQLite files are git-ignored)
├── docs/
│   ├── ARCHITECTURE_DIAGRAMS.md # Detailed sequence, state, and ML data-flow Mermaid diagrams
│   └── screenshots/             # Verified UI screenshots captured during testing
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── charts/          # PerformanceChart, ResourceGauge, AccessibleChartFrame
│   │   │   ├── dashboard/       # KpiCard, StatusPanel
│   │   │   ├── inventory/       # InventoryTable
│   │   │   ├── layout/          # Sidebar, TopBar
│   │   │   ├── topology/        # TopologyGraph (@xyflow/react)
│   │   │   └── ui/              # 25 shared primitives (Button, DataTable, Dialog, SideDrawer, Switch, Toast, etc.)
│   │   ├── contexts/            # DemoModeContext (privacy masking toggle)
│   │   ├── hooks/               # useSavedViews (localStorage filter presets)
│   │   ├── pages/               # 14 lazy-loaded React route pages
│   │   ├── services/            # api.ts Axios HTTP layer
│   │   ├── styles/              # globals.css (Dark/Light tokens, spacing/type/radius scales)
│   │   ├── types/               # Shared TypeScript interfaces
│   │   ├── utils/               # chartTheme.ts, export.ts, formatters.ts, masking.ts
│   │   └── App.tsx              # Router, Suspense RouteFallback, CommandPalette, global polling & health strip
│   └── vite.config.ts           # Vite dev server (:5173) and manualChunks rollup config
├── reports/                     # Directory placeholder for exported artifacts
├── tests/
│   ├── test_backend.py          # 62 tests (endpoints, integrity, 500+ scale, TestClient HTTP roundtrips)
│   └── test_core.py             # 9 tests (formatting, NIC discovery, compute stats)
├── CHANGELOG.md                 # Engineering changelog across Phases 1–6 & audit remediations
├── INTERVIEW_PREPARATION.md     # Pitches, live demo script, and scenario-based technical interview Q&A
├── PROJECT_REVIEW.md            # Candid 6-persona architectural & QA review with P0–P3 roadmap
├── README.md                    # Main project documentation (this file)
├── TECHNICAL_DOCUMENTATION.md   # Deep code-level walkthrough & operational failure handbook
├── TESTING_GUIDE.md             # Test suite inventory, execution commands, and QA verification guide
├── pyproject.toml               # Pytest discovery settings
└── requirements.txt             # Python package specifications
```

---

## 11. Prerequisites

- **Operating System:** Windows 10/11 recommended for full ICMP/traceroute/gateway CLI compatibility (see [Current Limitations](#22-current-limitations) for Linux/macOS notes).
- **Python:** `3.10+` (verified on Python `3.11.9`).
- **Node.js & npm:** Node `18+` with npm.

---

## 12. Step-by-Step Installation

```bash
# 1. Clone the repository
git clone https://github.com/sandeep-kumar-270904/Network-Ai-pulse-.git
cd Network-Ai-pulse-

# 2. (Recommended) Create and activate a Python virtual environment
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. Install frontend dependencies
cd frontend
npm install
cd ..
```

---

## 13. Configuration Instructions

NetPulse AI requires **no API keys or `.env` files** out of the box. Runtime configuration is managed cleanly through **Platform Settings** (`/settings`), persisted in SQLite table `platform_settings`, and mirrored into browser `localStorage` for instant shell startup:

| Setting | Default | Valid Range | Purpose |
| :--- | :--- | :--- | :--- |
| **Gateway URL** | `http://127.0.0.1:8000` | Valid `http://` or `https://` URL | Target FastAPI server queried by Axios (`api.ts`) |
| **Polling Interval** | `5s` | `2s` – `30s` | Shell refresh cadence for `/health`, `/api/system`, `/api/network-environment` |
| **Passive Enumeration** | Enabled (`true`) | Boolean | Restricts interface inspection strictly to OS tables without network scanning |
| **Manual Target Guardrail** | Enabled (`true`) | Boolean | Requires explicit confirmation before active probing (safety override logged to audit events) |
| **Demo Mask Mode** | Disabled (`false`) | Boolean (`localStorage`) | Masks hostnames, IPs, and MAC addresses deterministically in the UI |

---

## 14. How to Run the Application

Open **two terminal sessions**:

**Terminal 1 — Start FastAPI Backend (`:8000`):**
```bash
cd netpulse-ai
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- REST API: `http://127.0.0.1:8000`
- Swagger OpenAPI docs: `http://127.0.0.1:8000/docs`

**Terminal 2 — Start React Dev Server (`:5173`):**
```bash
cd netpulse-ai/frontend
npm run dev -- --port 5173
```
- Web UI: `http://localhost:5173`

*(Note: Running `npm run dev` on port `5173` avoids modifying CORS origin allowlists during local development.)*

---

## 15. How to Use the Application

1. **Inspect Baseline Health (`/`):** Check the top health status banner, 4 KPI cards (`Gateway API latency`, `Monitored nodes`, `Probe pass rate`, `Host RAM utilization`), and any active issues. Switch time windows (`15m`–`7d`) in the top bar.
2. **Run Targeted Diagnostics (`/diagnostics`):** Enter a host (`8.8.8.8`, `127.0.0.1`, or pick a preset/recent target), choose `ICMP Ping`, `TCP Probe` (`:443`, `:80`, `:53`, `:22`), or `Traceroute`, optionally expand Step 3 advanced options, and click **Run probe**. Cancel mid-flight anytime or copy the console transcript.
3. **Run Synthetic Benchmarks (`/performance`):** Select `Throughput` (pushes real concurrent TCP sockets on `127.0.0.1` loopback sink or concurrent SYN-ACK checks remotely), `Jitter Burst` (12 pings), or `Path MTU Sweep` (`ping -f`), then compare against your previous run.
4. **Automate & Review Alerts (`/automation`, `/alerts`):** Toggle schedules on/off, create custom intervals, click **Inspect alerts** from the global status banner, group recurring failures, acknowledge/snooze/resolve incidents, and view root probe history in the drawer.
5. **Detect Anomalies (`/ai-analysis`):** Trigger an `IsolationForest` scan, inspect flagged metrics with exact threshold rules, or suppress known maintenance spikes via **Mark false positive**.
6. **Export Reports (`/reports`):** Choose `Operational Executive Summary`, `Telemetry & Latency Dataset`, or `Infrastructure & Topology Snapshot` in `CSV` or `JSON`, preview the output and estimated size, click **Export**, or create recurring schedule entries.

---

## 16. Screenshots & Visual Evidence

> Captures below were recorded directly from the running NetPulse AI build during automated browser QA passes.

### Overview — Light Theme (Degraded Probe Health & Outage Bands)
![Overview Light Mode](./docs/screenshots/overview-light.png)

### Test Automation — Dark Theme (Schedule Telemetry, On/Off Switch & Mini Strips)
![Automation Dark Mode](./docs/screenshots/automation-dark.png)

### Network Topology — Mobile Responsive Viewport (Light Theme)
![Network Topology Mobile](./docs/screenshots/topology-mobile-light.png)

### Additional Screenshots (Placeholders — Optional Operator Capture)
- `[Placeholder: docs/screenshots/diagnostics-console.png]` — 4-step probe builder with Min/Avg/Max/Loss/Hops summary above timestamped terminal output.
- `[Placeholder: docs/screenshots/analytics-compare.png]` — Multi-target ECharts comparison chart with P50/P95/P99 percentile cards and zoom brush.
- `[Placeholder: docs/screenshots/reports-builder.png]` — Live JSON/CSV preview alongside SQLite report history and delivery schedules.

---

## 17. Sample Inputs and Outputs

### `POST /api/diagnostics/ping`
**Request:**
```json
{
  "target": "127.0.0.1",
  "count": 4,
  "packet_size": 32,
  "timeout_ms": 2000
}
```
**Response (Sample):**
```json
{
  "status": "ok",
  "timestamp": "2026-11-26T05:57:00+00:00",
  "data": {
    "id": "test-1795672620000",
    "test_type": "icmp_ping",
    "target": "127.0.0.1",
    "resolved_ip": "127.0.0.1",
    "status": "passed",
    "packets_sent": 4,
    "packets_received": 4,
    "packet_loss_pct": 0.0,
    "min_rtt_ms": 1.0,
    "avg_rtt_ms": 1.0,
    "max_rtt_ms": 1.0,
    "jitter_ms": 0.0,
    "summary": "4/4 packets received (0.0% loss). Avg RTT: 1.0 ms, Jitter: 0.00 ms"
  }
}
```

### `GET /api/analytics?window=1h&limit=500`
Returns unified `pass_rate_pct`, `p50_ms`, `p95_ms`, `p99_ms`, `outages[]`, `series` (with `null` latency on failed runs), and `per_target[]` sorted problems-first.

---

## 18. Testing Methodology

NetPulse AI verifies correctness across four layers (see [TESTING_GUIDE.md](./TESTING_GUIDE.md) for full details):

1. **Core Introspection Tests (`tests/test_core.py`):** Validates memory formatting (`N/A`, GB decimals), OS NIC enumeration, and safe defaults.
2. **Backend & Data Integrity Tests (`tests/test_backend.py`):** Tests API constants, schemas, real ping/TCP closed-port/benchmark execution, canonical window pass rates, `null` latency preservation, alert lifecycle & 520-row scale queries, and HTTP `TestClient` round-trips against isolated `tmp_path` SQLite files.
3. **Frontend Type & Bundle Verification:** `tsc -b` strict TypeScript checking + `vite build` verifying lazy route chunks and bundle sizes.
4. **Live Browser End-to-End QA:** Desktop (`1440x900`), tablet, and mobile (`375x812`) checks across Dark and Light themes verifying ECharts rendering, React Flow nodes, zero horizontal overflow, and Undo workflows.

---

## 19. Observed Build & Test Results

- **Pytest Execution (`pytest tests/ -v -p no:asyncio -p no:anyio`):** **`71 passed`** (`1` Starlette `httpx` deprecation warning from `TestClient`) in `18.70s` (`62` tests in `tests/test_backend.py`, `9` tests in `tests/test_core.py`).
- **Frontend Production Build (`npm run build`):** `tsc -b && vite build` exited `0` (`2,292` modules transformed in `18.44s`), **zero build warnings**:
  - Main entry (`index-*.js`): `57.52 kB` (`16.34 kB` gzip)
  - Lazy page chunks (`Overview`, `Diagnostics`, `Analytics`, `Reports`, `Settings`, etc.): `4.01 kB` – `27.05 kB` each
  - Isolated vendor chunks (`vendor-react` `164.58 kB`, `vendor-xyflow` `190.06 kB`, `vendor-zrender` `219.88 kB`, `vendor-echarts` `834.81 kB`)
- **UI Re-Audit Telemetry (Desktop `1440x900` & Mobile `375x812`):** Overview, Diagnostics Light Mode, Analytics, Topology, Inventory custom-row table (`939.20px <= 946.40px` wrapper), Automation queued table (`944.80px <= 946.40px` wrapper), and mobile viewport (`369.60px <= 375px`, zero horizontal scroll) all passed with `0` console errors. *(Follow-up automated headless verification for the newly added `/settings` and `/reports` UI reload persistence stopped at host `BROWSER_PERCEPTION_UNAVAILABLE`; HTTP/SQLite persistence for both endpoints was verified end-to-end via `TestClient` pytest tests.)*

---

## 20. Error Handling and Reliability

- **Backend Guardrails:** Global `@app.exception_handler(Exception)` returns structured `500` JSON instead of tracebacks; route handlers validate inputs via Pydantic (`Field(ge=..., le=...)`) and `_sanitize_target()` (`^[a-zA-Z0-9.-]+$`) before `subprocess` calls.
- **Socket & Timeout Safety:** `execute_tcp_probe`, `_run_remote_tcp_stream_test`, and `run_mtu_discovery` enforce explicit timeouts (`0.2s–5.0s`) and `try...finally: sock.close()` cleanup.
- **Frontend Resilience:** When the backend goes offline (`pollTelemetry`), `App.tsx` retains cached telemetry and displays a persistent disconnected banner with the last synced UTC timestamp; long diagnostics support cancellation via `AbortController`; empty metrics render `No data` rather than synthetic zeroes.

---

## 21. Engineering Challenges & Solutions

| Challenge | Root Cause Discovered | Solution Implemented |
| :--- | :--- | :--- |
| **Contradictory Pass Rates & Fake `0.0 ms` Outages** | Overview and Analytics used different windows, and failed probes coerced `avg_rtt_ms` to `0.0`. | Unified `/api/analytics?window=...` SQL filtering, preserved Python `None` -> JSON `null`, and rendered ECharts `connectNulls: false` + outage `markArea` bands. |
| **Single `1.85 MB` Monolithic JS Bundle** | Static imports bundled ECharts, React Flow, and all 14 pages upfront. | Converted all routes to `React.lazy` + `Suspense` and configured `vite.config.ts` `manualChunks`, dropping main entry size by **~96.9%** (`1,856 kB` -> `57.5 kB`). |
| **Table Horizontal Overflow on Actions Column** | Custom row delete buttons and long `"Queued next tick"` strings exceeded the `946.4px` desktop table wrapper. | Shortened next-run badge to `"Queued"` with UTC tooltip context, tuned cell padding (`px-2`), and truncated schedule titles (`max-w-[175px]`). |
| **Stale `localStorage`-Only Settings & Reports** | Settings revisions and report history didn't survive clearing browser cache or switching browsers. | Added SQLite tables (`platform_settings`, `report_history`, `report_schedules`) and FastAPI CRUD routes backed by a `localStorage` mirror. |

---

## 22. Current Limitations

1. **Windows-Centric Subprocess Commands:** `execute_ping` (`ping -n -l -w`), `_run_mtu_discovery` (`ping -f -l`), `execute_traceroute` (`tracert -d -h`), and `get_default_gateway` (`route print 0.0.0.0`) use Windows CLI flags. Running on Linux/macOS requires OS branching (see `PROJECT_REVIEW.md` P0 backlog).
2. **Single-User Local Trust Model:** No authentication, user sessions, HTTPS termination, or API rate limiting; `CORSMiddleware` currently includes `allow_origins=["*"]` for dev flexibility.
3. **Synchronous Subprocess / SQLite Concurrency:** Probes run synchronously inside FastAPI worker threads; SQLite `sqlite3.connect` without WAL mode may encounter lock contention under concurrent high-frequency writes.
4. **No Native `iperf3` Remote Bandwidth Server:** External hosts without an open sink fallback to HTTP/TCP SYN-ACK concurrency rates (`throughput_mbps: null`), while true multi-stream byte throughput is measured on `127.0.0.1` loopback sink.

---

## 23. Future Enhancements

*(Not yet implemented — planned roadmap items)*
- Cross-platform OS probe abstraction (`platform.system()` dispatch for Linux/macOS `ping -c`, `traceroute`, `ip route`).
- Replace `shell=True` subprocess invocations with `shell=False` argument lists (`shlex`/array args) and async execution (`asyncio.create_subprocess_exec`).
- Enable SQLite WAL mode (`PRAGMA journal_mode=WAL`) + server-side SMTP/Webhook dispatcher for `report_schedules`.
- Containerization (`Dockerfile`, `docker-compose.yml`), GitHub Actions CI (`pytest` + `tsc` + `vite build`), and reverse proxy TLS (`nginx` / Caddy).

---

## 24. Key Technical Learnings

- **Data Truthfulness Matters More Than UI Polish:** Keeping `null` distinct from `0.0` at both SQLite and ECharts layers prevented false "fast 0ms latency" displays during outages.
- **Isolation in Database Testing:** Monkeypatching module-level `DB_PATH` attributes across `core.diagnostics` and `core.engines` enables realistic end-to-end `TestClient` tests without corrupting developer SQLite state.
- **Bundle Architecture:** Isolating charting (`echarts`, `zrender`) and graph (`@xyflow/react`) libraries alongside route-level `React.lazy` ensures sub-60 KB initial JS delivery even for telemetry-heavy apps.

---

## 25. Deployment Notes

No Dockerfile, Kubernetes manifest, or cloud CI workflow is currently included. To run a local/LAN production-style preview on a host:

```bash
# Build static frontend bundle -> frontend/dist/
cd netpulse-ai/frontend
npm run build

# Serve backend API on port 8000 (use a reverse proxy like Nginx/Caddy to serve frontend/dist/ & proxy /api)
cd ..
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
```
*(Run Uvicorn with `--workers 1` so `_lifespan` does not spawn duplicate automation schedulers across multiple worker processes.)*

---

## 26. Documentation Suite & Author Information

- **Author:** Sandeep Kumar ([`sandeep-kumar-270904`](https://github.com/sandeep-kumar-270904/Network-Ai-pulse-))
- **License:** No `LICENSE` file is currently present in the repository root. All original work belongs to the repository author; if publishing openly, adding an MIT or Apache-2.0 `LICENSE` file is recommended.
- **Companion Engineering Documentation:**
  - [TECHNICAL_DOCUMENTATION.md](./TECHNICAL_DOCUMENTATION.md) — Internal mechanics, algorithms, failure analysis, and component deep-dives
  - [INTERVIEW_PREPARATION.md](./INTERVIEW_PREPARATION.md) — Technical pitches, demo script, and deep scenario/cross-question Q&A
  - [TESTING_GUIDE.md](./TESTING_GUIDE.md) — Automated test suite breakdown, QA procedures, and troubleshooting
  - [PROJECT_REVIEW.md](./PROJECT_REVIEW.md) — 6-perspective architectural critique, scoring, and prioritized backlog
  - [WIRELESS_ENGINEERING_AND_EXPERIMENTS.md](./WIRELESS_ENGINEERING_AND_EXPERIMENTS.md) — Wireless Network System Engineer concept audit, 8 reproducible experiments, and RF/telemetry interview Q&A
  - [CHANGELOG.md](./CHANGELOG.md) — Phase-by-phase engineering record
