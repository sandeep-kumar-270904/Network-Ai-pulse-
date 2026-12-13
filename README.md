# NetPulse AI — Network Performance Intelligence & Diagnostics Platform

**NetPulse AI** is a full-stack network diagnostics, synthetic testing, anomaly detection, and infrastructure monitoring platform built with **FastAPI**, **SQLite**, **scikit-learn**, and a **React 18 + TypeScript + Vite** operator interface.

It combines active OS-level network probing (ICMP ping, TCP handshakes, Layer-3 traceroute, multi-stream throughput, Path MTU discovery) with longitudinal telemetry storage, automated probe scheduling, IsolationForest anomaly detection, interactive network topology mapping, and exportable technical reports.

---

## Table of Contents

1. [Key Capabilities](#key-capabilities)
2. [Architecture](#architecture)
3. [Application Routes](#application-routes)
4. [Technology Stack](#technology-stack)
5. [Project Structure](#project-structure)
6. [Quick Start (Development)](#quick-start-development)
7. [Production Build & Automated Tests](#production-build--automated-tests)
8. [SQLite Persistence Schema](#sqlite-persistence-schema)
9. [REST API Reference](#rest-api-reference)
10. [Design System, Accessibility & Keyboard Shortcuts](#design-system-accessibility--keyboard-shortcuts)
11. [Operations, Backup & Troubleshooting](#operations-backup--troubleshooting)
12. [Changelog](#changelog)

---

## Key Capabilities

- **Live Network Diagnostics:** Execute ICMP echo pings, TCP port handshake probes, and `tracert` Layer-3 hop traces with cancellable runs (`AbortController`), structured Min/Avg/Max RTT & loss summaries, and color-coded console transcripts.
- **Synthetic Benchmarks:** Multi-stream local/remote TCP throughput benchmarks, 12-packet RFC 3550 jitter sweeps, Path MTU discovery, and side-by-side previous-run comparisons.
- **Automated Background Scheduler:** FastAPI lifespan worker (`5s` tick loop) running recurring ICMP/TCP checks persisted in SQLite with per-schedule pass rates, next-run countdowns, 12-run history strips, and Undo-safe deletion.
- **Honest Telemetry & Outage Representation:** Failed probes record `null` latency (never `0.0 ms`), rendered with chart gaps, shaded red outage bands, and `No data` states. Overview and Analytics share one canonical time-windowed `pass_rate_pct` metric.
- **ML Anomaly Detection & Trust Controls:** `scikit-learn` `IsolationForest` scoring combined with deterministic thresholds (packet loss, jitter > `10 ms`, mean + `1.5σ` RTT spikes), plain-language explanations, and persisted false-positive feedback.
- **Alerts Lifecycle & Grouping:** Open, acknowledged, resolved, and timed snooze states (`15m` / `1h` / `24h`) persisted in SQLite, bulk updates, repeated-event de-duplication, and detail inspection drawers tested at 500+ rows.
- **Interactive Network Topology:** React Flow (`@xyflow/react`) map derived from default gateway, ARP neighbors, and live probe health with search, minimap, zoom/fit controls, and node detail drawer.
- **Reports & Platform Settings Persistence:** CSV/JSON report builder with live preview, size estimation, SQLite report history, recurring delivery rules, plus SQLite-persisted gateway/polling/safety configuration.
- **Operator Privacy (Demo Mode):** Deterministic IPv4/IPv6, hostname, and MAC address masking (`masking.ts`) toggleable from the top bar, `Cmd/Ctrl+K` Command Palette, or Settings.

---

## Architecture

```
┌────────────────────────────────────────────────────────────────────────────┐
│                             Operator Browser                               │
│     React 18 + TypeScript + Vite SPA (http://localhost:5173)               │
│     • Code-split React.lazy routes + Dual Dark/Light CSS tokens            │
│     • Apache ECharts + React Flow (@xyflow/react) + Accessible Data Tables │
└─────────────────────────────────────┬──────────────────────────────────────┘
                                      │ HTTP / JSON (Axios, Gateway URL)
┌─────────────────────────────────────▼──────────────────────────────────────┐
│                   FastAPI REST Gateway (backend/main.py :8000)             │
│     • Pydantic validation, CORS middleware, OpenAPI (/docs, /redoc)        │
│     • Lifespan async loop triggering tick_automation_scheduler()           │
└───────────────┬─────────────────────────────────────────┬──────────────────┘
                │                                         │
┌───────────────▼─────────────────────────┐ ┌─────────────▼──────────────────┐
│        Core Engines (core/)             │ │   SQLite Database              │
│  • core/diagnostics.py: ICMP/TCP/Trace  │ │   (data/netpulse.db)           │
│  • core/engines.py: Benchmarks, ML,     │◄┤  • test_history                │
│    Analytics, Alerts, Reports, Settings │ │  • events & automation_jobs    │
│  • core/system_metrics.py: Host/NIC OS  │ │  • inventory_nodes             │
│    enumeration via psutil & socket      │ │  • anomaly_feedback            │
└─────────────────────────────────────────┘ │  • platform_settings           │
                                            │  • report_history & schedules  │
                                            └────────────────────────────────┘
```

---

## Application Routes

| Section | Route | Page | Purpose |
| :--- | :--- | :--- | :--- |
| **Observability** | `/` | Overview | Health summary, KPI cards with sparklines, latency/outage chart, active issues, topology preview |
| | `/topology` | Network Topology | Interactive gateway, ARP peer, and custom node graph with link health states |
| | `/inventory` | Inventory | Searchable/sortable table merging monitored targets and OS adapters with bulk probe/delete |
| **Active Testing** | `/diagnostics` | Diagnostics | 4-step ICMP ping, TCP port handshake, and traceroute workflow + console |
| | `/performance` | Synthetic Tests | Multi-stream throughput, jitter bursts, Path MTU discovery, and baseline comparison |
| | `/automation` | Automation | Background scheduled probe jobs, templates, live countdowns, and Undo delete |
| | `/history` | Test History | Chronological pass/fail strip, grouped failure bursts, pagination, and export |
| **Intelligence** | `/ai-analysis` | Anomaly Detection | IsolationForest & baseline anomaly review with false-positive marking |
| | `/alerts` | Alerts & Events | Open/acknowledged/resolved/snoozed lifecycle, bulk actions, de-duplication |
| | `/analytics` | Analytics | P50/P95/P99 latency percentiles, zoomable ECharts, multi-target comparison |
| | `/reports` | Reports | Live CSV/JSON builder, report history, and scheduled delivery rules (SQLite) |
| **System** | `/system` | System Info | Host CPU, RAM, OS, Python runtime, and storage diagnostics |
| | `/design-system` | UI Components | Live interactive gallery of shared tokens and UI primitives |
| **Settings** | `/settings` | Platform Settings | Gateway URL, connection latency test, polling interval, safety policies, Demo Mode |

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.10+, FastAPI (`>=0.104.0`), Uvicorn (`>=0.24.0`), Pydantic |
| **Networking & OS Introspection** | `socket`, `subprocess` (`ping`, `tracert`), `psutil` (`>=5.9.0`) |
| **Analytics & ML** | `pandas` (`>=2.1.0`), `numpy` (`>=1.26.0`), `scikit-learn` (`>=1.3.0`) |
| **Persistence** | SQLite 3 (`data/netpulse.db`) |
| **Frontend UI** | React 18, TypeScript 5, Vite 5, React Router 6, Tailwind CSS 3 |
| **Visualization & Icons** | Apache ECharts 5 (`echarts`, `echarts-for-react`), React Flow (`@xyflow/react`), Lucide React (`lucide-react`), Axios |
| **Testing** | `pytest` (`>=7.4.0`), `httpx` (`>=0.25.0`), FastAPI `TestClient`, `tsc -b` |

---

## Project Structure

```text
netpulse-ai/
├── backend/
│   ├── __init__.py
│   └── main.py                  # FastAPI routes, lifespan scheduler, Pydantic schemas
├── core/
│   ├── __init__.py
│   ├── diagnostics.py           # SQLite schema (_init_db), ICMP ping, TCP probe, traceroute, ARP/gateway
│   ├── engines.py               # Benchmarks, scheduler, alerts, analytics, ML anomalies, reports, settings
│   └── system_metrics.py        # OS CPU, memory, and passive network interface enumeration
├── data/
│   └── netpulse.db              # Auto-created SQLite database (git-ignored at runtime)
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── charts/          # PerformanceChart, ResourceGauge, AccessibleChartFrame
│   │   │   ├── dashboard/       # KpiCard, StatusPanel
│   │   │   ├── inventory/       # InventoryTable
│   │   │   ├── layout/          # Sidebar, TopBar
│   │   │   ├── topology/        # TopologyGraph (React Flow)
│   │   │   └── ui/              # Shared primitives (Button, DataTable, Dialog, SideDrawer, Toast, etc.)
│   │   ├── contexts/            # DemoModeContext
│   │   ├── hooks/               # useSavedViews
│   │   ├── pages/               # 14 lazy-loaded route components
│   │   ├── services/            # api.ts Axios gateway client & helpers
│   │   ├── styles/              # globals.css (Dark/Light tokens & layout scales)
│   │   ├── types/               # Shared TypeScript interfaces
│   │   ├── utils/               # chartTheme.ts, export.ts, formatters.ts, masking.ts
│   │   ├── App.tsx              # App shell, Suspense routing, global polling, Cmd/Ctrl+K palette
│   │   └── main.tsx             # React mount
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts           # Proxy/dev server (:5173) & rollup manualChunks
├── tests/
│   ├── test_backend.py          # API endpoints, data integrity, 500+ row scale, persistence tests
│   └── test_core.py             # Core introspection & formatting tests
├── CHANGELOG.md                 # Detailed phase-by-phase engineering changelog
├── pyproject.toml               # Pytest discovery settings
└── requirements.txt             # Python dependencies
```

---

## Quick Start (Development)

### Prerequisites
- **Python 3.10+** (tested on Python 3.11.9)
- **Node.js 18+** & **npm**

### 1. Install Dependencies
```bash
# From netpulse-ai/
pip install -r requirements.txt

cd frontend
npm install
```

### 2. Run Backend & Frontend (Two Terminals)

**Terminal 1 — FastAPI Backend (`:8000`):**
```bash
cd netpulse-ai
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
- API Root: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

**Terminal 2 — React + Vite Frontend (`:5173`):**
```bash
cd netpulse-ai/frontend
npm run dev -- --port 5173
```
- Dashboard UI: `http://localhost:5173`

> **Windows Tip (PowerShell):** When chaining commands in PowerShell, use `;` rather than `&&` (e.g., `npm run build; pytest`).

---

## Production Build & Automated Tests

### Frontend Typecheck & Code-Split Production Build
```bash
cd netpulse-ai/frontend
npm run build
```
- Runs `tsc -b && vite build`.
- All 14 pages build as separate lazy-loaded route chunks alongside split vendor bundles (`vendor-react`, `vendor-echarts`, `vendor-zrender`, `vendor-xyflow`, `vendor-icons`, `vendor-http`), keeping the initial entry bundle compact (~`57.5 kB` raw / `16.3 kB` gzip).

### Backend & Integration Test Suite
```bash
cd netpulse-ai
pytest tests/ -v -p no:asyncio -p no:anyio
```
- All database tests isolate into temporary `pytest` `tmp_path` SQLite files so `data/netpulse.db` is never polluted during test runs.
- Covers `71` tests across core OS metrics, passive network discovery, data honesty (`null` latency on failures, zero contradictory health/anomaly states), 500+ row scale/pagination queries, alert lifecycle, and Settings/Reports HTTP CRUD persistence.

---

## SQLite Persistence Schema

On startup (`core/diagnostics.py::_init_db()`), NetPulse AI automatically initializes and migrates `data/netpulse.db` with 8 tables:

| Table | Purpose | Notes |
| :--- | :--- | :--- |
| `test_history` | All ping, TCP probe, traceroute, and benchmark records | Stores `NULL` for `min/avg/max_rtt_ms` when probes fail |
| `events` | Operational alerts and system lifecycle logs | Tracks `status` (`open`/`acknowledged`/`resolved`) & `snoozed_until` |
| `automation_jobs` | Scheduled background probe definitions | Seeded with 3 disabled templates if empty (`gateway`, `8.8.8.8`, `1.1.1.1`) |
| `inventory_nodes` | Operator-added custom infrastructure nodes | Combined dynamically with ARP/gateway discovery on read |
| `anomaly_feedback` | Operator false-positive overrides keyed by `test_id` | Persists rationale notes across re-scans |
| `platform_settings` | Singleton configuration (`id = 1`) | Stores `gateway_url`, `polling_interval_sec`, safety flags, `revision`, `updated_at` |
| `report_history` | Exported CSV/JSON report archive (latest 25 entries) | Retains content up to 250 KB per report for one-click re-download |
| `report_schedules` | Recurring report delivery rules | Seeded with `Daily Executive Digest` if empty |

---

## REST API Reference

### Health, System & Network Environment
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Application metadata & version |
| `GET` | `/health` | Gateway health, uptime, SQLite info, and derived `probe_health` status |
| `GET` | `/api/system` | Host OS, CPU counts, Python runtime, and memory stats |
| `GET` | `/api/network-environment` | Passive OS adapter, IPv4/IPv6, MAC, default gateway, and ARP neighbor enumeration |
| `GET` | `/api/modules` | Core module capability status |

### Diagnostics, Topology & Synthetic Performance
| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/diagnostics/ping` | Execute ICMP echo probes (`target`, `count`, `packet_size`, `timeout_ms`) |
| `POST` | `/api/diagnostics/tcp-probe` | Execute TCP socket handshake probes (`target`, `port`, `count`, `timeout_ms`) |
| `POST` | `/api/diagnostics/traceroute` | Run Layer-3 `tracert` hop discovery (`target`, `max_hops`) |
| `GET` | `/api/diagnostics/history` | Retrieve persisted probe runs (`limit`) |
| `GET` | `/api/network-topology` | Build live graph nodes and status-colored edges |
| `POST` | `/api/performance/benchmark` | Run `throughput_tcp`, `jitter_udp`, or `mtu_sweep` benchmarks |

### Automation, Alerts, Analytics & Inventory
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` / `POST` | `/api/automation/jobs` | List or create scheduled background checks |
| `PATCH` / `DELETE` | `/api/automation/jobs/{job_id}` | Toggle `enabled` state or remove schedule |
| `POST` | `/api/automation/jobs/{job_id}/run` | Execute a scheduled job immediately |
| `GET` / `DELETE` | `/api/alerts` | Fetch event stream (with `snoozed` flags) or clear non-active events |
| `POST` | `/api/alerts/{event_id}/state` | Set alert state (`open`, `acknowledged`, `resolved`) and optional snooze |
| `POST` | `/api/alerts/bulk-state` | Apply lifecycle state changes across multiple alerts |
| `GET` | `/api/analytics` | Time-windowed percentiles (`P50`, `P95`, `P99`), canonical `pass_rate_pct`, and series |
| `POST` | `/api/ai/analyze` | Run `IsolationForest` + baseline anomaly scan over telemetry history |
| `POST` | `/api/ai/false-positive/{test_id}` | Toggle operator false-positive override and re-score |
| `GET` / `POST` | `/api/inventory` | List unified targets + live RTT/last-seen or add custom node |
| `DELETE` | `/api/inventory/{node_id}` | Remove custom inventory node |

### Platform Settings & Reports
| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` / `PUT` | `/api/settings` | Fetch or update SQLite-persisted gateway URL, polling cadence (`2–30s`), and safety guardrails |
| `POST` | `/api/settings/reset` | Reset persisted settings back to factory defaults |
| `GET` / `POST` | `/api/reports/history` | List or archive exported CSV/JSON reports in SQLite |
| `DELETE` | `/api/reports/history/{report_id}` | Remove an archived report entry |
| `GET` / `POST` | `/api/reports/schedules` | List or create scheduled report delivery rules |
| `PATCH` / `DELETE` | `/api/reports/schedules/{schedule_id}` | Toggle or remove a scheduled report rule |

---

## Design System, Accessibility & Keyboard Shortcuts

- **Dual Theme Tokens (`frontend/src/styles/globals.css` & `utils/chartTheme.ts`):**
  - Dark canvas ladder: `--bg: #090c12` -> `--surface-1: #10151f` -> `--surface-2: #171e2c` -> `--surface-3: #1f283a`
  - Light canvas ladder: `--bg: #f6f8fb` -> `--surface-1: #ffffff` -> `--surface-2: #edf1f7` -> `--surface-3: #e2e8f2`
  - Single Cyan brand accent (`--accent`), semantic colors restricted to operational status (`--ok`, `--warn`, `--danger`, `--info`), paired with icons and explicit text labels.
- **Typography & Geometry:** Inter (`--font-ui`) for interface copy and JetBrains Mono (`--font-mono`, `tabular-nums`) exclusively for telemetry values, IPs, MACs, IDs, and logs (`>= 12px` minimum everywhere); strict 4px spacing scale; `8px` control / `12px` card / `999px` pill radii; `>= 40px` interactive hit targets.
- **Accessibility:** Skip-to-content link, `:focus-visible` outlines, focus-trapped modals/drawers, and `AccessibleChartFrame` allowing keyboard/screen-reader toggling between ECharts visuals and structured HTML data tables.
- **Keyboard Shortcuts:**
  - `Cmd/Ctrl + K`: Open Command Palette (jump to pages, targets, sync, toggle theme, toggle Demo Mode)
  - `[`: Collapse / expand navigation sidebar
  - `Cmd/Ctrl + S`: Save pending changes on Platform Settings

---

## Operations, Backup & Troubleshooting

- **Backing up state:** Stop Uvicorn and copy `data/netpulse.db` — all probe history, alerts, custom nodes, automation jobs, report archives, and settings live inside that single SQLite file.
- **Frontend shows "Gateway disconnected":**
  1. Ensure `uvicorn backend.main:app --host 127.0.0.1 --port 8000` is running.
  2. Check **Settings -> Gateway URL** (default `http://127.0.0.1:8000`) and run **Test connection**.
- **ICMP ping or traceroute fails on Windows/Linux:** Verify OS permissions/firewall for `ping` / `tracert` (on restricted containers without raw ICMP privileges, use TCP Handshake probes in `/diagnostics`).
- **Safety Guardrails:** Network environment enumeration (`core/system_metrics.py`) reads only local OS interfaces and ARP tables (`scan_performed: false`); active probes only run against explicit targets entered by the operator or enabled automation jobs.

---

## Changelog

See [CHANGELOG.md](./CHANGELOG.md) for the complete history of Phases 1–6, full audit remediations, SQLite persistence additions, and bundle splitting improvements.
