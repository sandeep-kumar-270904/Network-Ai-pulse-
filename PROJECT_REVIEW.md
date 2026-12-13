# NetPulse AI — Honest Engineering Review & Backlog

This document provides a candid, multi-perspective engineering audit of **NetPulse AI** grounded directly in the current repository (`README.md`, `backend/main.py`, `core/`, `frontend/`, `tests/`), highlighting strengths, genuine flaws, interview risks, and a realistic **P0–P3** improvement roadmap.

---

## 1. Multi-Perspective Evaluation Scorecard

| Dimension | Score | Evidence-Based Justification |
| :--- | :---: | :--- |
| **Problem-Solving Value** | **8.5 / 10** | Solves real workstation network diagnostics with persistent history, TCP fallback when ICMP is blocked, MTU discovery, and false-positive tuning—rather than static mock charts. |
| **Technical Depth** | **8.5 / 10** | Combines OS subprocess parsing (`ping`, `tracert`, `arp`, `route`), TCP sockets, RFC 3550 jitter, loopback sink throughput, SQLite migrations, `IsolationForest` + Z-score anomaly pipeline, and code-split React 18. |
| **Code Quality** | **7.5 / 10** | Clean module split (`system_metrics.py`, `diagnostics.py`, `engines.py`, `main.py`, UI primitives), strong TypeScript typing, and CSS token architecture; slightly dense functions in `core/engines.py` (1,394 lines) and `Settings.tsx` / `Reports.tsx`. |
| **Architecture** | **8.0 / 10** | Well-separated API/core/UI layers with shared canonical metrics (`pass_rate_pct`), clean SQLite persistence, and `57.52 kB` lazy entry bundle; single-process scheduler coupling limits horizontal scaling. |
| **Reliability & Data Integrity** | **8.5 / 10** | Preserves `None`/`null` latency on failures, derives health strictly from last 10 runs, catches disconnected backend cleanly, and prevents double-submit/cancellation bugs via `AbortController`. |
| **Testing** | **8.0 / 10** | `71` fast pytest tests (`18.7s`) covering unit logic, 520-row load, outage `null` invariants, and HTTP `TestClient` CRUD via `tmp_path` isolation. Lacks automated React component tests (Vitest/Testing Library) or automated Playwright CI. |
| **Documentation** | **9.0 / 10** | Complete suite (`README.md`, `TECHNICAL_DOCUMENTATION.md`, `INTERVIEW_PREPARATION.md`, `TESTING_GUIDE.md`, `CHANGELOG.md`, `docs/ARCHITECTURE_DIAGRAMS.md`) anchored to observed files and verified outputs. |
| **Reproducibility** | **8.5 / 10** | Zero API keys or external DB daemons required; `_init_db()` auto-creates and seeds `data/netpulse.db` on first boot; pinned requirements and `package.json` cleanly install dependencies. |
| **Deployment Readiness** | **4.5 / 10** | Honest gap: dev-only configuration (`allow_origins=["*"]`, HTTP localhost, no `Dockerfile`, no CI/CD workflow, Windows CLI dependency inside `ping`/`tracert`/`route`). |
| **Resume Relevance** | **9.0 / 10** | Demonstrates genuine systems networking, REST backend design, relational SQL, applied scikit-learn, bundle optimization, and WCAG AA frontend craft without fluff. |
| **Interview Readiness** | **9.0 / 10** | Clear metrics (`71 passed`, `1,856 kB -> 57.5 kB`), defensible architecture trade-offs, and explicit awareness of Windows/concurrency/security boundaries. |

**Overall Weighted Engineering Score:** **8.0 / 10** (Strong portfolio project for student/junior-to-mid roles once P0 cross-platform & security hardening items are addressed before cloud deployment).

---

## 2. Role-by-Role Critique

- **Technical Recruiter:** Immediately sees full-stack ownership (Python/FastAPI + React/TypeScript + SQLite + scikit-learn) and clear measurable engineering wins (`96.9%` entry bundle reduction, `71` tests, 500+ row handling). Must avoid phrasing loopback benchmarks as ISP bandwidth tests.
- **Software Engineer:** Appreciates strict TypeScript builds (`tsc -b`), clean UI primitive reuse (`DataTable`, `Dialog`, `SideDrawer`, `Switch`), and consistent `globals.css` tokens. Would recommend splitting `core/engines.py` (`~1,400` lines) into focused sub-modules (`benchmarks.py`, `scheduler.py`, `analytics.py`, `anomaly.py`).
- **System / Network Engineer:** Respects true TCP SYN-ACK fallback, DF-bit Path MTU binary search, and passive NIC enumeration (`scan_performed: false`). Will immediately challenge Windows-only CLI flags (`ping -n`, `tracert -d`, `route print`) and synchronous `subprocess.run(..., shell=True)`.
- **QA & Testing Engineer:** Praises `tmp_path` + `monkeypatch` isolation across 71 pytest cases and `TestPhase2DataIntegrity` guarding against `0 ms` lies. Flags missing frontend Vitest unit tests and missing GitHub Actions CI enforcing `npm run build` + `pytest` on PRs.
- **System Architect:** Notes `/health` calling `compute_global_health()` on every 5-second poll performs an inline SQLite query and potential `INSERT` alert write on read; under multi-worker deployment `--workers > 1`, `_lifespan` would duplicate background jobs.
- **Technical Interviewer:** Will probe `_sanitize_target` + `shell=True`, `IsolationForest` runtime re-fitting cost, SQLite lock contention, and whether `"Throughput"` over localhost tests real WAN links.

---

## 3. Specific Weaknesses & Interview Risks

1. **`shell=True` with Windows CLI flags (`core/diagnostics.py`, `core/engines.py`):**
   - *Risk:* Although `_sanitize_target()` rejects shell metacharacters, `shell=True` triggers static security scanner warnings (Bandit `B602`) and breaks IPv6 colons + Linux/macOS execution.
2. **Legacy Inline Node Styling in `backend/main.py` (`/api/network-topology`):**
   - *Risk:* Notice lines 451–556 in `backend/main.py` still return hardcoded hex `style` colors (`#13243A`, `#22D3EE`) even though `TopologyGraph.tsx` overrides rendering via custom `TopologyNodeCard` components using CSS tokens. Dead payload fields add minor noise.
3. **Synchronous `subprocess` & `IsolationForest` Fit on Request Threads:**
   - *Risk:* A slow 20-hop `tracert` takes up to `25s`, and `run_ai_anomaly_analysis` re-fits `IsolationForest` on every call; concurrent requests could exhaust default FastAPI AnyIO threadpool limits under load.
4. **Wildcard CORS (`allow_origins=["*"]`) + Missing `LICENSE` File:**
   - *Risk:* `CORSMiddleware` allows `*` with `allow_credentials=True`, which browsers restrict or security linters flag; missing `LICENSE` makes open-source reuse legally ambiguous.
5. **`GET /health` Has Write Side Effects (`compute_global_health` -> `log_event`):**
   - *Risk:* REST `GET` endpoints should ideally remain side-effect-free; currently `/health` triggers deduplicated `INSERT INTO events` when probe health crosses thresholds.

---

## 4. Prioritized Engineering Backlog (Realistic for a Student Developer)

### P0 — Essential Fixes (High Impact, Low-to-Moderate Effort)
1. **Eliminate `shell=True` in `subprocess.run`:** Pass argument lists (`["ping", ...]`, `["tracert", ...]`) with `shell=False` and extend `_sanitize_target` / `ipaddress.ip_address()` validation to support IPv6 safely.
2. **Add Cross-Platform (`Linux`/`macOS`/`Windows`) Flag Dispatch:** Check `platform.system()` so `ping` (`-c`/`-W`), MTU discovery (`-M do`), traceroute (`traceroute -n`), and default gateway (`ip route` / `netstat -rn`) work inside Linux Docker containers and macOS laptops.
3. **Enable SQLite WAL Mode (`PRAGMA journal_mode=WAL`) + Context Helper:** Eliminates reader/writer lock errors between `_scheduler_loop()` and FastAPI routes.
4. **Add an Open-Source `LICENSE` File (e.g., MIT) & Restrict CORS Origins via Env Var (`NETPULSE_CORS_ORIGINS`).**

### P1 — High-Value Improvements
1. **GitHub Actions CI Workflow (`.github/workflows/ci.yml`):** Automatically run `pytest tests/ -v -p no:asyncio -p no:anyio` and `cd frontend && npm ci && npm run build` on every push/PR, and capture a live browser smoke badge.
2. **Split `core/engines.py` into Focused Modules:** Break `engines.py` (`1,394` lines) into `core/benchmarks.py`, `core/scheduler.py`, `core/analytics.py`, and `core/anomaly.py` cleanly re-exported.
3. **Move List Pagination/Filtering to SQL:** Upgrade `/api/alerts` and `/api/diagnostics/history` to accept `offset`, `status`, and `search` SQL parameters for 10,000+ row scalability.
4. **Decouple Alert Evaluation from `GET /health`:** Evaluate `compute_global_health()` inside the `_lifespan` background tick or after diagnostic writes so `GET /health` stays purely read-only.

### P2 — Advanced Enhancements
1. **Containerization (`Dockerfile` + `docker-compose.yml`):** Multi-stage Node build (`npm run build`) served via Nginx/Caddy proxying `/api` to single-worker Uvicorn with a named volume for `/app/data`.
2. **Real `report_schedules` Background Worker + Webhook/Email Export:** Extend `_lifespan` (or a dedicated dispatcher) to actually generate and save scheduled reports when their `cron`/cadence arrives.
3. **Frontend Component & E2E Tests:** Add **Vitest + React Testing Library** unit specs for `masking.ts`, `formatters.ts`, `KpiCard`, and `Settings`, plus headless **Playwright** CI tests covering `/diagnostics`, `/inventory`, and `/reports`.

### P3 — Optional Future Features
- Optional **Prometheus `/metrics` endpoint** for scraping NetPulse probe telemetry into Grafana.
- Optional **RBAC / API Key middleware** for team LAN deployments.
- Asynchronous **WebSocket live stream** for traceroute hop-by-hop updates instead of waiting for `tracert` completion.
