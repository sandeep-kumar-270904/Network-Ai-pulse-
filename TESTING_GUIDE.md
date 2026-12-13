# NetPulse AI — Testing & QA Verification Guide

This document describes how to run, understand, maintain, and troubleshoot the automated tests, frontend build verification, and live UI QA checks in **NetPulse AI**.

---

## 1. Test Inventory Summary

| Suite / Check | Location | Scope | Latest Observed Result |
| :--- | :--- | :--- | :--- |
| **Backend & Integration Suite** | `tests/test_backend.py` | 62 tests across 10 classes (API routes, probes, analytics, health, AI, 520-row scale, HTTP `TestClient` CRUD) | **62 passed** (part of `71 passed`) |
| **Core Introspection Suite** | `tests/test_core.py` | 9 tests across 3 classes (memory byte formatting, NIC discovery, compute stats) | **9 passed** (part of `71 passed`) |
| **Frontend Typecheck & Build** | `frontend/` (`tsc -b && vite build`) | Strict TypeScript compilation, 14 lazy routes, Rollup `manualChunks` bundle check | **Exited 0** (`2,292` modules, `57.52 kB` main JS) |
| **Live Browser Audits (Phases 1–6 & Step 3)** | `http://localhost:5173` | Dark/Light contrast, ECharts, React Flow, `1440x900` & `375x812` layout fits, Undo toasts | **0 console errors** on Step 3 re-audit*(1)* |

*(1) Note: During the later Step 4 follow-up specifically targeting `/settings` & `/reports` browser reload persistence, the headless browser runtime hit `BLOCKED / BROWSER_PERCEPTION_UNAVAILABLE`; HTTP persistence for `/api/settings` and `/api/reports/*` was verified via `TestClient` in `test_http_roundtrip_settings_and_reports`.*

---

## 2. Running Automated Tests

### Full Python Backend & Core Test Suite
```bash
cd netpulse-ai
pytest tests/ -v -p no:asyncio -p no:anyio
```
- **Why `-p no:asyncio -p no:anyio`?** Prevents globally installed `pytest-asyncio` / `anyio` plugins from altering synchronous test collection or event loop assumptions if present in a developer's global Python environment.
- **Configuration (`pyproject.toml`):** `testpaths = ["tests"]`.

### Frontend TypeScript Check & Production Bundle
```bash
cd netpulse-ai/frontend
npm run build
```
- Runs `tsc -b` (TypeScript project build) followed by `vite build`.
- Fails immediately on any type error, broken import, or unresolved Rollup manual chunk.

### Running Both Together (PowerShell)
```powershell
cd "c:\Users\edhub\Desktop\Anti Gravity Projects\netpulse-ai\frontend"; npm run build; if ($LASTEXITCODE -eq 0) { cd ..; pytest tests/ -v -p no:asyncio -p no:anyio }
```

---

## 3. Automated Test Breakdown by Class

### `tests/test_core.py` (9 Tests)
1. `TestMemoryByteFormatting` (3 tests): Verifies `None -> "N/A"`, `1 GiB -> "1.00 GB"`, `16 GiB -> "16.00 GB"`.
2. `TestLocalNetworkEnvironmentCore` (5 tests): Verifies `get_local_network_environment()` returns non-empty `hostname`, `primary_ip`, and `interfaces[]` with `name`, `is_up`, and `ipv4`.
3. `TestHostComputeStatsCore` (1 test): Verifies `cpu_percent`, `memory_percent`, and baseline `None` honesty on `network_health` / `avg_latency`.

### `tests/test_backend.py` (62 Tests across 10 Classes)
1. `TestAppConstants` (3), `TestUtcNow` (3), `TestSystemInfo` (9), `TestNetworkEnvironmentHelper` (4): Core helpers & ISO-8601 UTC formatting.
2. `TestRootEndpoint` (6), `TestHealthEndpoint` (7), `TestSystemEndpoint` (3), `TestNetworkEnvironmentEndpoint` (2), `TestModulesEndpoint` (4), `TestConsistency` (2): Direct endpoint schema and JSON serializability validation.
3. `TestDiagnosticsAndTopologyEndpoints` (3): Validates `/api/network-topology` nodes/edges, `/api/diagnostics/history`, and `POST /api/diagnostics/ping` (`127.0.0.1`).
4. `TestEnterpriseEngines` (7): Tests `_run_local_tcp_throughput`, automation list, alerts list, analytics summary, AI anomaly scan, inventory list, and `execute_tcp_probe` against closed port (`127.0.0.1:65432`).
5. `TestPhase2DataIntegrity` (4): Tests SQLite DB reporting (`get_database_info`), empty DB returning `None` (never `0` or `100`), outage `null` series, health state derivation (`degraded`/`critical`), alert deduplication, anomaly reason agreement, and false-positive toggles.
6. `TestPhase4ListScalabilityAndAlerts` (2): Tests alert lifecycle (`open`, `acknowledged`, `resolved`, `snooze_minutes`, `bulk_update_event_state`) and **520-row** synthetic SQLite load verifying history, events, AI scan (`>= 450` analyzed), and inventory enrichment stay accurate.
7. `TestPlatformSettingsAndReportsPersistence` (3): Tests `platform_settings` CRUD/validation/reset, `report_history` & `report_schedules` CRUD, and end-to-end HTTP `TestClient(app)` status codes (`200`, `422`).

---

## 4. Database Isolation Mechanism in Tests

Database-mutating tests **never** touch `data/netpulse.db`:
```python
temp_db = tmp_path / "settings_persist.db"
monkeypatch.setattr(diag, "DB_PATH", temp_db)
monkeypatch.setattr(eng, "DB_PATH", temp_db)
diag._init_db()
```
Both `core.diagnostics` (`diag`) and `core.engines` (`eng`) hold module-level `DB_PATH` references; patching **both** ensures SQL writes from diagnostics and reads/writes from engines point cleanly to the ephemeral pytest directory.

---

## 5. Manual & UI QA Checklist

When verifying changes manually at `http://localhost:5173`:

1. **Shell & Navigation:** Toggle sidebar collapse (`[`), open Command Palette (`Cmd/Ctrl+K`), verify active route highlight and breadcrumb updates.
2. **Theme Parity:** Switch Dark ↔ Light via TopBar moon/sun toggle; inspect `/overview`, `/diagnostics`, `/analytics`, and `/topology` for readable contrast and live ECharts palette updates.
3. **Diagnostic Cancellation & Empty States:** Start a 15-packet ping on `/diagnostics` and click **Cancel probe** mid-run; verify status updates to `Cancelled` without orphaned errors.
4. **Undoable Destructive Flows:** Create a temporary node in `/inventory` or schedule in `/automation`, delete it, verify the **Undo** toast restores it with singular/plural grammar (`"Restored 1 custom node"`), then remove it cleanly.
5. **SQLite Persistence Across Reloads:**
   - Change polling interval on `/settings` (`5s -> 10s`), save (`PUT /api/settings`), reload browser (`F5`), verify `10s` and incremented `revision` remain.
   - Add a schedule and export a report on `/reports`, reload browser, verify both remain hydrated from `data/netpulse.db`.
6. **Responsive & Privacy Checks:** Resize browser to `375px` width (no horizontal page scroll) and toggle **Demo Mode** (`Demo` button) to verify hostnames, IPs, and MACs mask across cards and tables.

---

## 6. Troubleshooting Test Failures

- **`test_ping_endpoint_returns_metrics` fails on Linux/CI containers:** `execute_ping` uses Windows flags (`ping -n 4 -l 32 -w 2000`) and restricted containers may block raw ICMP sockets.
- **`TestClient` warning (`install httpx2`):** Upstream Starlette deprecation notice printed alongside `71 passed`; does not indicate a test failure.
- **`npm run build` fails with `Could not resolve entry module`:** Check `frontend/vite.config.ts` `manualChunks(id)` matches package paths installed in `frontend/package.json` (e.g., `@xyflow/react`, not `reactflow`).
- **PowerShell script syntax error with `&&`:** Use `;` (`npm run build; if ($LASTEXITCODE -eq 0) { pytest ... }`).
