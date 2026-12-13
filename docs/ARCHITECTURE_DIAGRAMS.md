# NetPulse AI — Architecture & Flow Diagrams

This file holds reusable Mermaid diagrams supporting [README.md](../README.md) and [TECHNICAL_DOCUMENTATION.md](../TECHNICAL_DOCUMENTATION.md).

## 1. High-Level System Architecture

```mermaid
flowchart LR
    subgraph Client ["Frontend SPA (Vite + React 18 :5173)"]
        Shell["App.tsx Shell\n(Sidebar, TopBar, CommandPalette,\nDemoModeContext, Polling Loop)"]
        Routes["14 Lazy Routes\nOverview · Diagnostics · Topology ·\nInventory · Performance · Automation ·\nHistory · AI · Alerts · Analytics · Reports ·\nSystem · Settings · DesignSystem"]
        Viz["Charts & Graphs\nApache ECharts + chartTheme.ts\nReact Flow + AccessibleChartFrame"]
        ClientAPI["services/api.ts (Axios)"]
        Shell --> Routes --> Viz
        Routes --> ClientAPI
    end

    subgraph Server ["Backend Gateway (FastAPI :8000)"]
        HTTP["34 REST Endpoints\nbackend/main.py"]
        Worker["_lifespan() Scheduler\n5s Async Tick Loop"]
    end

    subgraph Core ["Core Logic (core/)"]
        Sys["core/system_metrics.py"]
        Diag["core/diagnostics.py"]
        Eng["core/engines.py"]
    end

    DB[("data/netpulse.db\nSQLite 8 Tables")]
    OS["Windows OS Networking\nping · tracert · arp -a · route print · TCP sockets · psutil"]

    ClientAPI <-->|"JSON / HTTP"| HTTP
    Worker -->|"tick_automation_scheduler()"| Eng
    HTTP --> Sys
    HTTP --> Diag
    HTTP --> Eng
    Sys <--> OS
    Diag <--> OS
    Eng --> Diag
    Diag <--> DB
    Eng <--> DB
```

## 2. Diagnostic Probe -> Health Derivation -> Alert Flow

```mermaid
sequenceDiagram
    actor Operator
    participant UI as Diagnostics.tsx (React)
    participant API as backend/main.py
    participant Diag as core/diagnostics.py
    participant OS as OS Ping / Socket
    participant DB as SQLite (netpulse.db)
    participant Health as compute_global_health()

    Operator->>UI: Click "Run probe" (8.8.8.8, ICMP, count=4)
    UI->>API: POST /api/diagnostics/ping (with AbortSignal)
    API->>Diag: execute_ping(target, count, size, timeout)
    Diag->>Diag: _sanitize_target() regex check
    Diag->>OS: subprocess.run("ping -n 4 -l 32 -w 2000 8.8.8.8")
    OS-->>Diag: Reply lines / Request timed out
    Diag->>Diag: Compute min/avg/max RTT & RFC 3550 jitter (None if 0 replies)
    Diag->>DB: INSERT INTO test_history
    alt packet_loss_pct > 0 or avg_rtt > 120
        Diag->>DB: log_event() -> INSERT INTO events (status='open')
    end
    Diag-->>API: Structured PingResult + raw stdout
    API-->>UI: 200 OK JSON
    UI-->>Operator: Structured RTT cards + console output

    loop Every 2-30s (default 5s)
        UI->>API: GET /health
        API->>Health: Evaluate last 10 runs + gateway latency
        Health->>DB: SELECT last 10 from test_history
        alt >=3 consecutive failures OR fail_ratio >= 0.5
            Health->>DB: Deduplicated critical alert in events
        end
        Health-->>API: { status: healthy|degraded|critical, reason }
        API-->>UI: TopBar & Global Status Banner update
    end
```

## 3. Alert Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> open: Alert logged (ICMP/Health Monitor/Automation)
    open --> acknowledged: Operator clicks Acknowledge
    open --> resolved: Operator clicks Resolve
    acknowledged --> resolved: Operator clicks Resolve
    resolved --> open: Operator clicks Reopen
    acknowledged --> open: Operator clicks Reopen

    note right of open
        Optional snooze_minutes (15 / 60 / 1440)
        sets snoozed_until > now_iso
    end note
```

## 4. Dual-Gate AI Anomaly Detection Pipeline

```mermaid
flowchart TD
    Read["Fetch up to 500 runs from test_history\n+ anomaly_feedback overrides"]
    Filter["Keep runs where avg_rtt_ms IS NOT NULL"]
    Check{valid count >= 3?}
    NeedMore["Return status: need_more_samples"]
    SampleSplit{valid >= 5?}
    Iso["Train IsolationForest\n(contamination=0.15, random_state=42)\nFeatures: avg_rtt, jitter, loss, max_rtt"]
    ZScore["Fallback Statistical Z-Score\n(|z| > 1.8 or loss > 0 or jitter > 10)"]
    Rules["Check Explicit Rule Breaches:\n1. loss > 0.0%\n2. avg_rtt > mean + 1.5*std\n3. jitter > 10.0 ms\n4. IsolationForest score < 0 & prediction == -1"]
    FPCheck{Marked in anomaly_feedback?}
    ClassifyFP["classification = false_positive"]
    ClassifyAnom["classification = anomaly"]
    ClassifyNorm["classification = normal"]

    Read --> Filter --> Check
    Check -- No --> NeedMore
    Check -- Yes --> SampleSplit
    SampleSplit -- Yes --> Iso --> Rules
    SampleSplit -- No --> ZScore --> Rules
    Rules -- Flagged --> FPCheck
    Rules -- Not Flagged --> ClassifyNorm
    FPCheck -- Yes --> ClassifyFP
    FPCheck -- No --> ClassifyAnom
```

## 5. Settings & Reports Persistence Synchronization

```mermaid
sequenceDiagram
    participant App as App.tsx / Settings.tsx / Reports.tsx
    participant LS as Browser localStorage
    participant API as FastAPI (/api/settings, /api/reports/*)
    participant DB as SQLite (netpulse.db)

    App->>LS: Fast-boot read (gatewayUrl, pollingSec)
    App->>API: GET /api/settings (on mount)
    API->>DB: SELECT * FROM platform_settings WHERE id = 1
    DB-->>API: Row (revision, updated_at, config)
    API-->>App: Authoritative settings
    App->>LS: Sync local mirror (unless active draft exists)

    Note over App,DB: Operator updates Polling -> 10s and clicks Save changes
    App->>API: PUT /api/settings
    API->>API: Validate http/https + clamp polling 2..30
    API->>DB: UPDATE platform_settings (revision + 1) + log_event()
    DB-->>API: Updated row
    API-->>App: 200 OK (revision v2)
    App->>LS: Mirror saved config + clear draft
```
