# NetPulse AI — Wireless Network System Engineering Review & Lab Experiments

This document evaluates **NetPulse AI** through the lens of a **Wireless Network System Engineer**, maps every 802.11 / networking concept accurately to what the codebase actually measures (versus what it does not), defines **8 reproducible wireless & LAN/WAN experiments**, explains why weak RSSI alone does not explain all latency, and prepares you for wireless/systems interview cross-questioning.

---

## 1. Wireless Network System Engineer Concept Audit (20 Concepts)

> **Honest Boundary:** NetPulse AI operates at **Layer 3 / Layer 4** (OS sockets, ICMP `ping`, `tracert`, ARP cache, and `psutil` NIC stats). It does **not** invoke OS WLAN drivers (`netsh wlan show interfaces`, `iw dev`, radiotap monitor mode) to read 802.11 PHY RF metrics directly. Calling `interface: "wlan0"` in `backend/main.py` topology JSON is a node metadata label, not an RF telemetry collector.

| # | Concept | Classification | What NetPulse AI Actually Does / Code Evidence |
| :--- | :--- | :--- | :--- |
| 1 | **Wi-Fi & IEEE 802.11 fundamentals** | **Indirectly Related** | Runs over whichever NIC (Wi-Fi or Ethernet) holds the OS default route (`get_default_gateway()`), but does not inspect 802.11 frames (beacons, RTS/CTS, ACKs, MCS index). |
| 2 | **RSSI and dBm** | **Not Supported** | No WLAN RF query (`netsh wlan show interfaces` / Windows Native Wi-Fi API) exists; RF signal power (`dBm`) must be recorded alongside NetPulse runs using OS utilities. |
| 3 | **Signal attenuation** | **Indirectly Related** | Physical RF path loss causes retries or MCS rate drops that *manifest downstream* as elevated RTT variance (`jitter_ms`) or `packet_loss_pct` in `execute_ping()`. |
| 4 | **Noise and SNR** | **Not Supported** | NetPulse AI has no RF spectrum or noise-floor measurement; cannot separate thermal noise/non-Wi-Fi interference from upstream ISP congestion alone. |
| 5 | **ICMP and ping** | **Implemented & Measured** | `core/diagnostics.py::execute_ping()` invokes `ping -n -l -w`, parses per-packet `Reply from` / `Request timed out`, and logs min/avg/max RTT & loss to SQLite. |
| 6 | **Network latency and RTT** | **Implemented & Measured** | Measured across ICMP (`execute_ping`), Layer-4 TCP SYN-ACK connect timing (`execute_tcp_probe`), and hop-by-hop `execute_traceroute`. Preserves `None`/`null` on failures. |
| 7 | **Jitter** | **Implemented & Measured** | Computes mean absolute inter-packet RTT difference across consecutive successful replies in `execute_ping`, `execute_tcp_probe`, and `jitter_udp` sweeps (`12` samples). |
| 8 | **Packet loss** | **Implemented & Measured** | Calculated as `((packets_sent - packets_received) / packets_sent) * 100` in ICMP/TCP probes and connection failure ratio in remote multi-stream tests. |
| 9 | **TCP and UDP** | **Partially Implemented** *(TCP Yes, Active UDP No)* | Real TCP 3-way socket timing (`SOCK_STREAM`) in `execute_tcp_probe` & throughput sinks; **does not send active UDP traffic** (`jitter_udp` uses 12-packet ICMP ping; `get_default_gateway` opens a non-transmitting UDP socket only for routing lookup). |
| 10 | **Throughput** | **Partially Implemented** *(Local Loopback Only)* | `_run_local_tcp_throughput()` measures OS socket stack throughput on `127.0.0.1` (~`14.1–14.9 Gbps` observed); external targets return `throughput_mbps: None` with TCP `connections_per_sec` instead of synthetic fake Mbps. |
| 11 | **Channel interference** | **Not Supported** | No neighboring-BSS scan (`BSSID`, overlapping channels `1/6/11`); interference symptoms must be inferred indirectly by comparing Gateway RTT jitter vs. Wired Ethernet baselines. |
| 12 | **Channel utilization** | **Not Supported** | Does not query AP airtime utilization (`QBSS Load` IE) or Wi-Fi adapter airtime counters. |
| 13 | **Frequency bands (2.4 / 5 / 6 GHz)** | **Not Supported** | `psutil.net_if_stats()` reports nominal adapter `speed_mbps` (`Inventory.tsx` / `/api/network-environment`), not RF channel width (`20/40/80/160 MHz`) or band (`2.4` vs `5` vs `6 GHz`). |
| 14 | **Distance and physical obstacles** | **Indirectly Related** | Distance and walls affect RF signal/retries, which NetPulse AI captures end-to-end only via Gateway RTT spikes, jitter inflation, and loss during controlled physical walk experiments. |
| 15 | **Access point behavior** | **Indirectly Related** | Discovers the default gateway IP (`get_default_gateway`) and measures AP-router response latency/retries, but does not query AP SNMP/controller telemetry, roaming, or DTIM power-save state. |
| 16 | **Network monitoring** | **Implemented & Measured** | Continuous `/health` polling, 5-second background `_lifespan` automation runner, `compute_global_health()`, and SQLite `events` alerts. |
| 17 | **Data collection and visualization** | **Implemented** | SQLite (`test_history`, `events`) + Apache ECharts latency/jitter/loss/percentile plots, outage `markArea` bands, React Flow topology, and CSV/JSON export (`Reports.tsx`). |
| 18 | **Wireless performance testing** | **Partially Implemented** *(End-to-End L3/L4 Over Active NIC)* | Can benchmark latency/jitter/loss/MTU over the laptop's active Wi-Fi link, but cannot run true over-the-air RF-to-LAN `iperf3` throughput without an external LAN server endpoint. |
| 19 | **Network troubleshooting** | **Implemented** | Separates Layer-3 reachability (`ICMP`), Layer-4 port state (`TCP` timeout vs `refused`), Layer-3 hop bottlenecks (`Traceroute`), Path MTU fragmentation (`-f`), and LAN-vs-WAN targets. |
| 20 | **Test automation** | **Implemented** | `automation_jobs` SQLite table + `_lifespan` async loop running due ICMP/TCP checks every `15s–86400s` with live countdowns and pass-rate strips. |

---

## 2. RF Physics vs. Real Telemetry: Why Weak Signal Does NOT Always Cause High Latency

A classic junior mistake in wireless engineering is assuming: **"low bars (weak RSSI) = high latency, strong bars = low latency."** In real 802.11 networks—and in NetPulse AI's actual database logs—that assumption fails frequently.

### Observed Evidence in NetPulse AI (`data/netpulse.db`)
Look at actual `test_history` measurements recorded in `data/netpulse.db`:
- `2026-12-13T12:39:58Z` (`1.1.1.1:443` TCP probe): `min = 120.55 ms`, `avg = 180.28 ms`, `max = 240.00 ms`, **`jitter = 119.45 ms`**, **`packet_loss_pct = 0.0%`**.
- Three minutes later (`12:42:58Z`, same host/AP): `min = 52.62 ms`, `avg = 62.63 ms`, `max = 72.64 ms`, **`jitter = 20.02 ms`**, **`packet_loss_pct = 0.0%`**.
- Historical averages across `test_history`:
  - `127.0.0.1` (`icmp_ping`, 18 passed): **`1.0 ms` avg, `0.0 ms` jitter**
  - `8.8.8.8` (`icmp_ping`, 5 passed): **`33.54 ms` avg, `1.13 ms` jitter**
  - `1.1.1.1:443` (`tcp_port_443`, 298 passed): **`50.8 ms` avg, `15.65 ms` jitter**
  - `127.0.0.1` (`throughput_tcp` loopback, 36 passed): **`14,132–14,896 Mbps`, `0.4 ms` RTT** (proves host CPU/loopback is unloaded while external `1.1.1.1:443` still exhibited `119.45 ms` jitter).

### Why Latency Spikes at Strong Signal — And Stays Low at Weak Signal
1. **Weak Signal with Normal Ping Latency (`-78 dBm` RSSI, `4 ms` gateway ping):**
   - Wi-Fi rate control (**MCS downshifting**) drops data rate from e.g. 866 Mbps down to 24 Mbps (BPSK/QPSK). A 32-byte ICMP ping fits in **1 small frame** transmitted at a robust low modulation rate with zero retries, so tiny-packet RTT remains fast (`3–6 ms`) even though bulk file throughput collapses!
2. **Strong Signal with Severe Latency Spikes (`-48 dBm` RSSI, `120+ ms` jitter):**
   - **Co-channel CSMA/CA Contention:** Wi-Fi is half-duplex shared medium. If neighboring APs or IoT devices transmit heavily on Channel 1/6/11 (2.4 GHz) or DFS channels, your laptop backs off (`DIFS + random slot CW`) waiting for airtime even right next to the AP.
   - **Bufferbloat (Queuing Delay):** An active upload/backup saturates the router WAN queue, inflating RTT by `100–300 ms` with **0% packet loss** (matching our exact `180.28 ms / 0.0% loss` DB observation).
   - **802.11 Power Save (`DTIM` / `U-APSD` sleep cycles):** Sleeping client radios buffer downlink packets until the next beacon interval (~`100 ms`), spiking jitter dramatically at idle/light ping rates.
   - **Hidden Node Collisions:** Another distant client unseen by your adapter collides at the AP receiver, causing Layer-2 MAC retransmissions without weak AP-to-laptop RSSI.

---

## 3. Pre-Experiment Companion Script (Recording Real RSSI Alongside NetPulse AI)

Because NetPulse AI reads Layer-3/4 OS sockets and not RF drivers, capture the Windows WLAN signal snapshot right before each experiment run using PowerShell:

```powershell
# Capture live SSID, BSSID, Band/Radio, Channel, Signal %, Tx/Rx Rate (Mbps)
netsh wlan show interfaces
```
*(In Windows, Signal `%` maps roughly as $\text{RSSI (dBm)} \approx (\text{Signal\%} / 2) - 100$; for example `90% ≈ -55 dBm`, `40% ≈ -80 dBm`.)*

---

## 4. Reproducible Wireless & Network Experiments (8 Labs)

> **Experimental Status Transparency:** Experiments 5, 6, and 7 contain **actual observed baseline measurements** from `data/netpulse.db`. Physical RF experiments (1, 2, 3, 4, 8) are **fully specified reproducible lab protocols** whose controlled RF variable rows are awaiting field execution with `netsh wlan show interfaces` + NetPulse AI running live.

---

### Experiment 1: Strong vs. Weak Wi-Fi Signal
- **Objective:** Quantify how reduced RF signal level impacts Gateway RTT, jitter (`jitter_ms`), packet loss, and Path MTU over an active Wi-Fi link.
- **Required Setup:** Laptop running NetPulse AI (`:8000` + `:5173`), Wi-Fi router/AP whose IP is detected automatically on Overview (`Gateway: <ip>`), PowerShell open for `netsh wlan show interfaces`.
- **Variables:**
  - *Independent:* Client-to-AP RF signal strength (`Signal >= 85% / ~-57 dBm` vs `Signal <= 45% / ~-77 dBm`).
  - *Dependent:* Gateway ICMP `avg_rtt_ms`, `jitter_ms`, `packet_loss_pct`, and `p95_ms` in Analytics.
- **Controlled Conditions:** Same SSID and radio band (`5 GHz` or `2.4 GHz` fixed if router allows), no background downloads/backups running on any LAN device (`cpu_percent < 15%`), identical ping parameters (`count=10, packet_size=64B, timeout=2000ms` via `/diagnostics`).
- **Testing Procedure:**
  1. Stand 2 m from AP with direct line of sight. Run `netsh wlan show interfaces` and record Signal %, Channel, Receive/Transmit rate.
  2. In NetPulse `/diagnostics`, ping gateway (`count=10`, size `64B`). Repeat 3 times; then run **Synthetic Tests -> Jitter Burst (`12` samples)** against gateway.
  3. Move to edge of apartment/building until `netsh wlan` Signal % drops below `45%` (remaining on same AP/band). Repeat step 1–2.
  4. Open `/analytics?window=15m` and export CSV from `/reports`.
- **Expected Observations:** Strong signal yields low, tight gateway RTT (`1–4 ms`), low jitter (`< 2 ms`), `0%` loss. Weak signal causes MCS Tx/Rx rate drop, occasional L2 MAC retries, higher `p95_ms`/jitter (`10–50 ms+`), and possible packet loss near `-82 dBm`, while **small-packet `min_rtt_ms` may stay low** between retries!
- **Actual Results Status:** *Controlled physical RF pairs pending field capture (baseline Gateway/loopback healthy `1.0 ms` in DB; see Exp 5–7 for observed DB captures).*
- **Possible Unexpected Results:** Weak signal shows normal `3 ms` ping latency because small 64B probes transmit reliably at low MCS when airtime is idle — test `packet_size=1400B` to expose airtime/fragmentation degradation!
- **Troubleshooting Procedure:** If ping fails completely while `Signal > 60%`, run `/diagnostics -> TCP Probe` on router admin port (`:80` or `:443`) to check if router blocks ICMP on LAN or switched bands mid-test (`2.4 GHz` roam).
- **Limitations:** NetPulse AI relies on OS `netsh` externally for `dBm` and does not log Layer-2 retry counts (`802.11 Retry bit`).
- **Related Interview Questions:** *Why might small 32-byte ICMP pings stay fast at `-78 dBm` while large video downloads stall?*

---

### Experiment 2: Different Distances from the Access Point
- **Objective:** Measure Free-Space Path Loss (FSPL) degradation curves across stepped physical distances from the AP.
- **Required Setup:** Measuring tape/paced markers (`1 m`, `5 m`, `10 m`, `15 m`), laptop on battery (keep OS Wi-Fi power-saving set to *Maximum Performance*), NetPulse AI Automation or Diagnostics.
- **Variables:** *Independent:* Distance (`1 m`, `5 m`, `10 m`, `15 m`). *Dependent:* Gateway `min/avg/max RTT`, `jitter_ms`, `packet_loss_pct`, adapter link `speed_mbps` on `/inventory`.
- **Controlled Conditions:** Direct line-of-sight corridor if possible, stationary client during each 15-second probe window, single SSID/band.
- **Testing Procedure:** At each marker: wait 10s for rate control stabilization, record `netsh wlan` link speed & Signal %, run NetPulse `ICMP Ping` (`count=10, 1024B`) + `Path MTU Sweep` (`/performance`), and inspect `/inventory` for reported adapter link speed.
- **Expected Observations:** Adapter `speed_mbps` steps down as distance increases (`e.g. 866 -> 433 -> 144 -> 54 Mbps`); latency tail (`max_rtt_ms` & `jitter_ms`) widens noticeably beyond `10 m`, especially on `5 GHz` compared to `2.4 GHz` due to higher frequency attenuation ($\text{FSPL} \propto 20 \log_{10}(f)$).
- **Actual Results Status:** *Protocol ready; pending field execution across distance markers.*
- **Unexpected Results:** Sudden jump in speed or drop in latency at `12 m` -> laptop likely roamed to a closer mesh node or dropped from `5 GHz` to congested `2.4 GHz` (verify `BSSID` in `netsh`).
- **Troubleshooting:** Check `/inventory` adapter speed and `arp -a` gateway stability if latency suddenly resets.
- **Limitations:** Indoor multipath reflections cause non-monotonic RF fading rather than smooth textbook FSPL curves.
- **Related Interview Questions:** *Why does 5 GHz attenuate faster than 2.4 GHz over distance, and how does FSPL work?*

---

### Experiment 3: Physical Obstacles (Drywall, Brick/Concrete, Metal, Glass)
- **Objective:** Compare RF attenuation impact across distinct building materials at constant straight-line distance from the AP.
- **Required Setup:** Laptop placed at fixed radius (~`6 m`) across: (A) open doorway/LOS, (B) single drywall partition, (C) reinforced brick/concrete wall or closed metal appliance/door.
- **Variables:** *Independent:* Obstacle material type. *Dependent:* Gateway `avg_rtt_ms`, `jitter_ms`, `packet_loss_pct`, and `anomaly_score` in `/ai-analysis`.
- **Controlled Conditions:** Equal straight-line distance from AP across all 3 placements, `1024B` ping payloads, constant AP channel.
- **Testing Procedure:** Run 3 consecutive `10`-packet pings (`1024B`) + 1 `jitter_udp` burst at each position; after completing all positions, open `/ai-analysis` and click **Run Scan** to verify whether obstacle-induced jitter spikes flag `Jitter > 10.0 ms` or `RTT > mean + 1.5σ`.
- **Expected Observations:** Open LOS (`~0–2 dB` extra loss) stays `< 3 ms`; drywall (`~3–6 dB`) shows mild jitter growth; reinforced concrete/metal (`12–30+ dB` attenuation + multipath) triggers sharp `max_rtt_ms` spikes, MCS drops, and IsolationForest anomaly flags.
- **Actual Results Status:** *Protocol ready; `/ai-analysis` dual-gate threshold verified on synthetic/DB runs (`test_outage_null_latency_health_alert_and_anomaly_agreement`).*
- **Unexpected Results:** Severe delay behind low-attenuation glass -> modern low-emissivity (**Low-E**) tinted glass contains metallic coating that strongly reflects RF!
- **Troubleshooting:** Use NetPulse `/ai-analysis` reason strings (`Jitter X > 10.0 ms`) alongside `netsh` Receive/Transmit rate drops.
- **Limitations:** Cannot isolate reflection vs. absorption physically without spectrum/RSSI logs.
- **Related Interview Questions:** *Which construction materials attenuate 5 GHz worst, and how do multipath reflections affect RTT variance?*

---

### Experiment 4: Idle vs. Busy Network Conditions (Bufferbloat & Airtime Contention)
- **Objective:** Demonstrate how network congestion creates `100+ ms` latency & severe jitter **even at `-50 dBm` strong Wi-Fi signal with `0%` packet loss**.
- **Required Setup:** Laptop right next to AP (`strong signal`), NetPulse AI (`automation` 15s job or repeated `/diagnostics` pings), plus a controlled congestion load (e.g., running a large upload/download or NetPulse `/performance` concurrent streams on a second LAN device).
- **Variables:** *Independent:* Background airtime/WAN saturation (`Idle` vs `Saturated upload/download`). *Dependent:* Gateway RTT, external (`1.1.1.1:443`) RTT, jitter, `P95/P99` in `/analytics`.
- **Controlled Conditions:** Laptop stationary (`< 3 m` from AP, strong RSSI), identical target (`Gateway` & `1.1.1.1`), identical ping payload (`64B`).
- **Testing Procedure:**
  1. Run 5 baseline pings to Gateway and `1.1.1.1` when LAN is completely idle.
  2. Start heavy upstream transfer (e.g. cloud backup / file upload on WAN, or local file copy over Wi-Fi on a second wireless client).
  3. Repeat Gateway and `1.1.1.1` probes and inspect `/analytics` `P50` vs `P99` spread.
- **Expected Observations & Actual DB Parallel:**
  - *Wireless Airtime Contention:* Both **Gateway RTT** and **Internet RTT** spike together under CSMA/CA queuing even at strong signal.
  - *WAN Bufferbloat:* **Gateway RTT stays low (`2–5 ms`)** while **Internet RTT (`1.1.1.1`) spikes (`100–250 ms`, high jitter, `0%` loss)**! Compare directly to real logged `1.1.1.1:443` DB runs on `2026-12-13`: `12:39:58Z` jumped to **`180.28 ms` avg / `119.45 ms` jitter (0% loss)** versus `33–62 ms` calm baseline.
- **Unexpected Results:** Zero RTT spike during a massive download -> AP/router likely enables **SQM / Smart Queue Management (FQ-CoDel / CAKE)** limiting queue bloat!
- **Troubleshooting:** Compare Gateway RTT vs Internet RTT side-by-side (`Exp 5`) to prove whether the bottleneck is over the Wi-Fi airlink or the ISP WAN queue.
- **Limitations:** `_run_local_tcp_throughput` uses `127.0.0.1` loopback and does not put real traffic on the Wi-Fi radio; external load requires a second LAN device or real WAN transfer.
- **Related Interview Questions:** *What is bufferbloat, why does packet loss often stay `0%` during early queue saturation, and how do SQM/CoDel fix it?*

---

### Experiment 5: Gateway Latency vs. Internet Latency (Hop Isolation)
- **Objective:** Separate local Wi-Fi/LAN hop delay from ISP transit and remote server latency using NetPulse AI probes + Traceroute.
- **Required Setup:** NetPulse AI `/diagnostics`, `/analytics`, `/automation`. Default gateway IP from Overview KPI card, external targets (`1.1.1.1`, `8.8.8.8`).
- **Variables:** *Independent:* Target hop (`Default Gateway` vs `1.1.1.1` / `8.8.8.8`). *Dependent:* RTT, jitter, hop-by-hop latency in `execute_traceroute`.
- **Controlled Conditions:** Simultaneous/back-to-back testing on the same active Wi-Fi connection without moving the client.
- **Testing Procedure:**
  1. Ping Gateway (`count=4`), then ping `8.8.8.8` (`count=4`) and TCP Probe `1.1.1.1:443`.
  2. Run `Traceroute` (`/diagnostics`) targeting `8.8.8.8` (`max_hops=12`).
  3. Subtract Hop 1 (Gateway) average RTT from total `8.8.8.8` RTT to isolate Wi-Fi vs WAN latency budget.
- **Actual Observed Measurements (`data/netpulse.db`):**
  - Loopback host stack (`127.0.0.1` `icmp_ping`, n=18): `1.0 ms` avg, `0.0 ms` jitter
  - External DNS ICMP (`8.8.8.8`, n=5): **`33.54 ms` avg, `1.13 ms` jitter**
  - External Cloudflare ICMP (`1.1.1.1`, n=3): **`36.83 ms` avg, `3.67 ms` jitter**
  - External TLS handshake (`1.1.1.1:443`, n=298): **`50.80 ms` avg, `15.65 ms` jitter** (includes TCP SYN-ACK scheduling overhead; bursty runs hit `180.28 ms` avg / `119.45 ms` jitter).
- **Unexpected Results:** Hop 2 or Hop 3 in `traceroute` shows `* * *` or higher RTT than Hop 8 -> routers deprioritize ICMP TTL-exceeded generation in control-plane CPU; only **end-to-end RTT growth persisting to the final hop** proves real path congestion!
- **Troubleshooting:** If Hop 1 (`Gateway`) jumps above `30 ms` while LAN is quiet, diagnose Wi-Fi interference/power-save; if Hop 1 is `2 ms` and final hop jumps, issue is ISP/WAN.
- **Limitations:** Windows `tracert` runs serially and measures ICMP control-plane replies rather than TCP flow paths.
- **Related Interview Questions:** *A traceroute shows `120 ms` at Hop 3 (`* * *` or high latency) but `35 ms` at Hop 9. Is Hop 3 dropping packets?*

---

### Experiment 6: Stable vs. Unstable Connectivity (Anomaly & Alert Triggering)
- **Objective:** Verify NetPulse AI's telemetry integrity (`null` failures, health state transitions, alert grouping, and anomaly scoring) under stable vs. unstable paths.
- **Required Setup:** Clean Automation schedule targeting a stable endpoint (`1.1.1.1:443`) vs. an intermittent/unreachable target (`127.0.0.1:65432` or throttled host), `/alerts`, `/analytics`, `/ai-analysis`.
- **Variables:** *Independent:* Target stability (`0%` failure vs `>= 3` consecutive probe failures / `>= 50%` failure ratio). *Dependent:* `compute_global_health()` status (`healthy` vs `degraded` vs `critical`), outage `markArea` bands, `IsolationForest` classification.
- **Controlled Conditions:** Equal polling/probe intervals (`60s`), consistent window (`1h`).
- **Testing Procedure:** Execute 5 passing checks on `1.1.1.1`, then execute 3 failing TCP checks (`127.0.0.1:65432`). Observe TopBar transition (`Healthy -> Degraded -> Critical`), inspect `/alerts` deduplicated `Health Monitor` alert, check `/analytics` red outage bands, and run `/ai-analysis` on mixed jitter runs.
- **Actual Observed Evidence (`data/netpulse.db` & `pytest`):**
  - `27` failed `1.1.1.1:443` runs and `28` failed `127.0.0.1:65432` runs in `data/netpulse.db` stored **`mean_rtt: null`** (verified non-zero).
  - Automated test `test_outage_null_latency_health_alert_and_anomaly_agreement` confirmed `consecutive_failures >= 3` switches `compute_global_health()` to `critical`, raises deduplicated `Health Monitor` events, and flags `Jitter > 10.0 ms` in `IsolationForest` (`classification: "anomaly"`).
- **Unexpected Results:** An intentionally noisy but valid wireless link triggers unwanted anomaly alerts -> click **Mark false positive** in `/ai-analysis` to persist suppression in SQLite (`anomaly_feedback`).
- **Troubleshooting:** Inspect `/history` pass/fail strip to distinguish single transient glitches from sustained multi-run failures.
- **Limitations:** `compute_global_health()` inspects the latest `10` probes globally regardless of target; mixing failing test targets with healthy prod targets in `test_history` shifts global health status!
- **Related Interview Questions:** *Why should failed probe latency NEVER be recorded as `0 ms`, and how does false-positive persistence keep ML actionable?*

---

### Experiment 7: Temporary Network Disconnection (Disconnect & Auto-Recovery)
- **Objective:** Evaluate both RF link-drop resilience (disabling Wi-Fi / toggling Airplane mode for `30s`) and backend-disconnect UX resilience in NetPulse AI.
- **Required Setup:** Laptop connected to Wi-Fi, running NetPulse Overview (`/`) or `/automation`, plus backend `:8000`.
- **Variables:** *Independent:* Network state (`Online` -> `30s Wi-Fi Disabled` -> `Reconnected`; and `Backend Stopped` -> `Restarted`). *Dependent:* Probe failures logged, `events` alert stream, frontend cached telemetry + disconnected banner.
- **Controlled Conditions:** `5s` polling cadence active in `Settings`.
- **Testing Procedure:**
  1. Disable laptop Wi-Fi for 30s while an enabled Automation schedule (`60s` or manual probe) attempts `1.1.1.1`; verify ICMP/TCP logs `100%` loss / `timeout` with `null` RTT, raising a `critical` alert in `/alerts`. Re-enable Wi-Fi and verify automatic probe recovery.
  2. Next, stop Uvicorn (`Ctrl+C`) for 15s while keeping browser open on `/`; confirm persistent `"Gateway disconnected — showing last known data from ..."` banner appears without wiping existing KPIs/charts, then restart Uvicorn and verify automatic reconnection (`Updated just now`).
- **Actual Observed Evidence:** Browser disconnect state verified during Phase 6 (`App.tsx` retains `healthData`/`systemData` across failed `/health` polls); SQLite `127.0.0.1` & `1.1.1.1` failed runs confirm `null` RTT retention.
- **Unexpected Results:** After Wi-Fi reconnects, DHCP leases a new IP and `/topology` still shows cached node layout until refreshed -> click **Sync** or reload `/topology` to trigger fresh `get_default_gateway()` + `arp -a`.
- **Troubleshooting:** Check `/alerts` filter `Open` and `/history` gaps to measure exact outage duration (`first fail timestamp` -> `first pass timestamp`).
- **Limitations:** Browser tab cannot capture live telemetry when the *backend process itself* is stopped because probes execute server-side.
- **Related Interview Questions:** *How should a monitoring dashboard behave when its own telemetry API becomes unreachable?*

---

### Experiment 8: Wired Ethernet vs. Wireless Wi-Fi Baseline Comparison
- **Objective:** Isolate wireless PHY/MAC overhead (CSMA/CA contention, half-duplex ACK timing, RF noise) from local switch/router & ISP performance by comparing **Wired Ethernet (`RJ45`)** vs. **Wi-Fi (`5 GHz` / `2.4 GHz`)** on the exact same machine.
- **Required Setup:** Laptop with Ethernet port or USB-C Gigabit adapter plugged directly into the same router/AP, NetPulse AI `/diagnostics`, `/performance`, `/analytics`, `/inventory`.
- **Variables:** *Independent:* Medium (`1 Gbps Full-Duplex Ethernet` vs `Wi-Fi 5 GHz` vs `Wi-Fi 2.4 GHz`, ensuring only one interface is active at a time). *Dependent:* Gateway `min/avg/max RTT`, `jitter_ms`, `P95/P99`, `Path MTU`, and `1.1.1.1:443` jitter.
- **Controlled Conditions:** Identical targets (`Gateway` & `1.1.1.1`), identical laptop, Wi-Fi adapter disabled during Ethernet test (and cable unplugged during Wi-Fi test) so OS routing avoids dual-NIC ambiguity.
- **Testing Procedure:**
  1. Connect Ethernet (disable Wi-Fi). Verify `/inventory` shows Ethernet `UP`, `1000 Mbps`. Run 10-packet gateway ping, `jitter_udp` (12 samples), and `1.1.1.1:443` probe.
  2. Unplug Ethernet, enable `5 GHz` Wi-Fi (`~3 m` LOS). Repeat exact tests.
  3. Switch to `2.4 GHz` Wi-Fi (`~3 m` LOS). Repeat exact tests.
  4. Compare `P50`, `P95`, `P99`, and `avg_jitter_ms` across `/analytics` or exported `/reports` CSV.
- **Expected Observations:**
  - **Ethernet:** Sub-1 ms gateway RTT (`< 1 ms`), near-zero LAN jitter (`< 0.2 ms`), zero MAC contention.
  - **5 GHz Wi-Fi:** Slightly higher base RTT (`1.5–4 ms`), small jitter (`0.5–3 ms`) when idle due to CSMA/CA backoff and frame aggregation.
  - **2.4 GHz Wi-Fi:** Similar or slightly higher base RTT (`2–8 ms`) with much wider `P95/P99` jitter spikes (`10–50 ms+`) in apartments/campuses due to overlapping channels (`1/6/11`), Bluetooth, and legacy `802.11g/n` beacons.
- **Actual Results Status:** *Experimental protocol ready for two-interface execution; host loopback baseline (`0.4 ms`, `0.05 ms` jitter) and active NIC WAN `1.1.1.1` measurements (`36.83 ms` ICMP / `50.80 ms` TLS avg) recorded in DB.*
- **Unexpected Results:** Wired Ethernet shows identical `180 ms` spikes to Wi-Fi -> immediately clears Wi-Fi of blame and proves congestion sits on the router WAN uplink or ISP!
- **Troubleshooting:** Check Windows interface metric (`Get-NetIPInterface` / `route print`) if both Ethernet and Wi-Fi were left connected simultaneously.
- **Limitations:** Cannot run real RF airtime vs. Ethernet cross-layer `iperf3` throughput without an external LAN `iperf3` server; NetPulse measures RTT, jitter, loss, and Path MTU cleanly across both media.
- **Related Interview Questions:** *If a user complains of Zoom/gaming lag spikes on Wi-Fi, how does testing Ethernet vs. Wi-Fi to both the gateway and internet systematically pinpoint the fault?*

---

## 5. Wireless, Systems & Python Automation Interview Q&A

### Q1. *A wireless user has `-54 dBm` RSSI (excellent signal), zero packet loss, yet SSH feels laggy and video calls stutter (`jitter = 115 ms`). How do you prove it's not weak signal, and what could be happening?*
- **Answer:** "In fact, we observed a matching pattern right in NetPulse AI's SQLite logs on `1.1.1.1:443`: RTT swung from `62.6 ms` to `180.3 ms` with `119.45 ms` jitter while `packet_loss_pct` stayed `0.0%`. High latency with zero drops and strong RSSI usually points to queuing or contention rather than RF attenuation. Using NetPulse AI, I first ping the **Default Gateway** over Wi-Fi vs **Wired Ethernet** (Exp 8 & Exp 5):
  - If Gateway RTT spikes only over Wi-Fi, it's **802.11 airtime contention** (co-channel overlap, CSMA/CA backoffs, hidden nodes, or AP client power-save DTIM buffering).
  - If Gateway RTT stays `2 ms` on Wi-Fi while `1.1.1.1` spikes, it's **WAN bufferbloat** or upstream ISP queuing—zero packet loss simply means buffers are huge and filling instead of dropping."

### Q2. *What wireless KPIs would you add to NetPulse AI next so it becomes a true cross-layer Wi-Fi diagnostics tool?*
- **Answer:** "Because NetPulse currently captures Layer-3/4 metrics (`ping`, TCP connect, jitter, MTU), the highest-value Phase-next feature is an OS WLAN adapter module parsing `netsh wlan show interfaces` (Windows) or `iw dev <iface> link` (Linux) into a `wlan_telemetry` table alongside every probe: RSSI (`dBm`), band (`2.4`/`5`/`6 GHz`), channel & channel width, BSSID (to catch silent AP roaming!), and PHY Tx/Rx rate. Correlating `avg_rtt_ms` and `jitter_ms` against RSSI + Tx PHY rate lets `IsolationForest` distinguish an RF distance/obstacle drop from WAN congestion automatically."

### Q3. *In your Python automation scheduler (`tick_automation_scheduler`), what happens if a target stops responding on an unstable wireless link every 15 seconds?*
- **Answer:** "In `core/engines.py`, `_lifespan` wakes every 5 seconds and calls `tick_automation_scheduler()` in a worker thread (`asyncio.to_thread`). Notice each `run_automation_job_now()` executes sequentially inside the `for job in jobs:` loop: if 3 wireless jobs time out (`timeout_ms=2000 * 3 pings = ~6s` each), the tick itself takes ~`18s`, causing timer drift on other schedules. In production, dispatching due jobs via a bounded `ThreadPoolExecutor` or async tasks isolates slow/unreachable hosts from delaying healthy schedules."

### Q4. *How does Path MTU (`_run_mtu_discovery`) help debug VPNs over Wi-Fi?*
- **Answer:** "Standard Ethernet/Wi-Fi MTU is `1500` bytes (`1472B` ICMP payload + `28B` IP/ICMP headers). When a client connects over a corporate WireGuard/IPsec VPN or PPPoE DSL link, encapsulation eats `20–80` bytes. If PMTUD ICMP `"Fragmentation Needed"` packets are blocked upstream, large TCP TLS payloads hang silently even though small pings work! NetPulse's `-f` Don't-Fragment binary search catches that reduced path MTU (`e.g. 1420` or `1280` bytes) immediately."

### Q5. *Why did you build an ephemeral loopback TCP server instead of measuring Wi-Fi speed directly to `8.8.8.8`?*
- **Answer:** "Accurate bulk TCP throughput measurement requires cooperative receiver software (`iperf3` or HTTP chunked payload endpoints) on the remote host—sending unbounded byte floods at public DNS (`8.8.8.8`) is both abusive and blocked. So `_run_local_tcp_throughput()` explicitly targets `127.0.0.1` to stress kernel socket buffers across threads, while `_run_remote_tcp_stream_test()` measures concurrent SYN-ACK connection rate (`connections_per_sec`) and leaves `throughput_mbps` as `None` unless connected to a controlled sink."
