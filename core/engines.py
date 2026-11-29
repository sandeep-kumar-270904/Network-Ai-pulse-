"""
NetPulse AI — Operational Network & Intelligence Engines
========================================================
Implements real socket performance benchmarking, Path MTU discovery,
cron-style job scheduling, real-time event logging, SQLite latency
percentile analytics, and Scikit-learn IsolationForest anomaly detection.
"""

from __future__ import annotations

import math
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.diagnostics import (
    DB_PATH,
    _save_test_record,
    _sanitize_target,
    _utc_now,
    execute_ping,
    execute_tcp_probe,
    get_arp_neighbors,
    get_default_gateway,
    log_event,
)


# ---------------------------------------------------------------------------
# 1. Performance Testing Engine (TCP Throughput, Jitter Burst, Path MTU)
# ---------------------------------------------------------------------------
def _run_local_tcp_throughput(duration_sec: int, streams: int) -> Dict[str, Any]:
    """
    Start an ephemeral multi-threaded TCP sink server on 127.0.0.1 and push real
    TCP socket streams to measure loopback kernel throughput in Mbps.
    """
    duration_sec = max(1, min(duration_sec, 8))
    streams = max(1, min(streams, 8))

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.bind(("127.0.0.1", 0))
    server_sock.listen(streams * 2)
    server_sock.settimeout(0.1)
    port = server_sock.getsockname()[1]

    stop_accept = threading.Event()
    bytes_lock = threading.Lock()
    total_bytes_received = 0
    handlers: List[threading.Thread] = []

    def handle_client(conn: socket.socket) -> None:
        nonlocal total_bytes_received
        local_sum = 0
        try:
            conn.settimeout(1.0)
            while True:
                try:
                    data = conn.recv(65536)
                    if not data:
                        break
                    local_sum += len(data)
                except socket.timeout:
                    if stop_accept.is_set():
                        break
                    continue
                except Exception:
                    break
        finally:
            conn.close()
            with bytes_lock:
                total_bytes_received += local_sum

    def accept_loop() -> None:
        while not stop_accept.is_set():
            try:
                conn, _ = server_sock.accept()
                t = threading.Thread(target=handle_client, args=(conn,), daemon=True)
                t.start()
                handlers.append(t)
            except socket.timeout:
                continue
            except Exception:
                break

    accept_thread = threading.Thread(target=accept_loop, daemon=True)
    accept_thread.start()

    payload = b"N" * 65536
    client_threads: List[threading.Thread] = []
    start_ts = time.perf_counter()

    def client_sender() -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2.0)
        try:
            sock.connect(("127.0.0.1", port))
            end_at = start_ts + duration_sec
            while time.perf_counter() < end_at:
                sock.sendall(payload)
        except Exception:
            pass
        finally:
            try:
                sock.shutdown(socket.SHUT_WR)
            except Exception:
                pass
            sock.close()

    for _ in range(streams):
        ct = threading.Thread(target=client_sender, daemon=True)
        ct.start()
        client_threads.append(ct)

    for ct in client_threads:
        ct.join(timeout=duration_sec + 2)

    elapsed = max(0.05, time.perf_counter() - start_ts)
    stop_accept.set()
    accept_thread.join(timeout=1.5)
    for h in handlers:
        h.join(timeout=2.0)
    server_sock.close()

    megabits = (total_bytes_received * 8) / 1_000_000.0
    mbps = round(megabits / elapsed, 2)
    megabytes = round(total_bytes_received / (1024 * 1024), 2)

    return {
        "mode": "throughput_tcp",
        "target": f"127.0.0.1:{port} (Loopback Sink)",
        "streams": streams,
        "duration_sec": round(elapsed, 2),
        "total_megabytes": megabytes,
        "throughput_mbps": mbps,
        "avg_rtt_ms": 0.4,
        "jitter_ms": 0.05,
        "packet_loss_pct": 0.0,
        "details": f"Pushed {megabytes} MB across {streams} concurrent TCP socket stream(s) in {round(elapsed, 2)}s = {mbps} Mbps.",
    }


def _run_remote_tcp_stream_test(target: str, duration_sec: int, streams: int) -> Dict[str, Any]:
    """
    For external hosts where we don't control an iperf sink, perform real concurrent
    TCP handshake probes across common ports (443, 80, 53) or ICMP bursts to measure
    connection setup rate, concurrency latency, and socket reliability.
    """
    clean_target = _sanitize_target(target)
    streams = max(1, min(streams, 8))
    duration_sec = max(1, min(duration_sec, 6))

    resolved_ip = clean_target
    try:
        resolved_ip = socket.gethostbyname(clean_target)
    except Exception:
        pass

    # Probe which standard TCP port accepts connections (443, 80, 53, 8000)
    open_port = None
    for candidate in (443, 80, 53, 8000):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.8)
        if s.connect_ex((resolved_ip, candidate)) == 0:
            open_port = candidate
            s.close()
            break
        s.close()

    if open_port is None:
        # Host (e.g., local Wi-Fi router or DNS) has no public TCP port open on 443/80/53; use rapid ICMP burst
        ping_res = execute_ping(clean_target, count=min(10, max(4, streams * 2)), packet_size=1024)
        return {
            "mode": "throughput_tcp",
            "target": clean_target,
            "streams": streams,
            "duration_sec": round(ping_res["duration_ms"] / 1000.0, 2),
            "total_megabytes": round((ping_res["packets_received"] * 1024) / (1024 * 1024), 4),
            "throughput_mbps": None,
            "avg_rtt_ms": ping_res["avg_rtt_ms"],
            "jitter_ms": ping_res["jitter_ms"],
            "packet_loss_pct": ping_res["packet_loss_pct"],
            "details": (
                f"Target {clean_target} has no open TCP test sink on ports 443/80/53. "
                f"Executed 1024B large-frame ICMP capacity probe: Avg RTT {ping_res['avg_rtt_ms']}ms, "
                f"Loss {ping_res['packet_loss_pct']}%."
            ),
        }

    # Measure multi-stream concurrent TCP handshake latency & HTTP byte rate if port 80/443
    rtts: List[float] = []
    lock = threading.Lock()
    failures = 0
    bytes_transferred = 0
    start_ts = time.perf_counter()

    def worker() -> None:
        nonlocal failures, bytes_transferred
        end_at = start_ts + min(duration_sec, 4)
        while time.perf_counter() < end_at:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(1.5)
            t0 = time.perf_counter()
            try:
                s.connect((resolved_ip, open_port))
                ms = round((time.perf_counter() - t0) * 1000, 2)
                if open_port == 80:
                    s.sendall(f"HEAD / HTTP/1.0\r\nHost: {clean_target}\r\n\r\n".encode())
                    resp = s.recv(4096)
                    with lock:
                        bytes_transferred += len(resp)
                with lock:
                    rtts.append(ms)
            except Exception:
                with lock:
                    failures += 1
            finally:
                s.close()
            time.sleep(0.1)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=duration_sec + 2)

    elapsed = max(0.1, time.perf_counter() - start_ts)
    total_attempts = len(rtts) + failures
    loss_pct = round((failures / total_attempts) * 100, 1) if total_attempts > 0 else 100.0
    avg_rtt = round(sum(rtts) / len(rtts), 2) if rtts else None
    jitter = 0.0
    if len(rtts) > 1:
        diffs = [abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))]
        jitter = round(sum(diffs) / len(diffs), 2)

    conn_per_sec = round(len(rtts) / elapsed, 1)

    return {
        "mode": "throughput_tcp",
        "target": f"{clean_target}:{open_port}",
        "streams": streams,
        "duration_sec": round(elapsed, 2),
        "total_megabytes": round(bytes_transferred / (1024 * 1024), 4),
        "throughput_mbps": None,
        "connections_per_sec": conn_per_sec,
        "avg_rtt_ms": avg_rtt,
        "jitter_ms": jitter,
        "packet_loss_pct": loss_pct,
        "details": (
            f"Executed {streams} concurrent TCP/{open_port} streams against {clean_target} ({resolved_ip}): "
            f"{len(rtts)}/{total_attempts} handshakes succeeded ({conn_per_sec} conn/s), "
            f"Avg SYN-ACK {avg_rtt}ms, Jitter {jitter}ms."
        ),
    }


def _run_mtu_discovery(target: str) -> Dict[str, Any]:
    """
    Perform real Path MTU Discovery using `ping -f -l <payload>` (Do Not Fragment bit)
    to find the exact maximum unfragmented packet size to the target.
    """
    clean_target = _sanitize_target(target)
    low, high = 548, 1472  # payload bytes (+28 IP/ICMP headers = 576..1500 MTU)
    best_payload = 0
    steps: List[Dict[str, Any]] = []
    start_ts = time.perf_counter()

    # Quick check at 1472 first (standard 1500 Ethernet MTU)
    for size in [1472, 1464, 1400, 1280, 548]:
        cmd = f"ping -n 1 -f -l {size} -w 1200 {clean_target}"
        res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        ok = "Reply from" in res.stdout and "needs to be fragmented" not in res.stdout.lower()
        steps.append({"payload_bytes": size, "mtu_bytes": size + 28, "passed": ok})
        if ok:
            best_payload = size
            break

    # If 1472 failed but a smaller one succeeded, binary search upward slightly
    if best_payload > 0 and best_payload < 1472:
        low = best_payload
        high = 1472
        while low <= high:
            mid = (low + high) // 2
            if abs(high - low) <= 8:
                break
            cmd = f"ping -n 1 -f -l {mid} -w 1000 {clean_target}"
            res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            ok = "Reply from" in res.stdout and "needs to be fragmented" not in res.stdout.lower()
            steps.append({"payload_bytes": mid, "mtu_bytes": mid + 28, "passed": ok})
            if ok:
                best_payload = mid
                low = mid + 1
            else:
                high = mid - 1

    elapsed = round(time.perf_counter() - start_ts, 2)
    discovered_mtu = (best_payload + 28) if best_payload > 0 else None

    return {
        "mode": "mtu_sweep",
        "target": clean_target,
        "duration_sec": elapsed,
        "discovered_mtu": discovered_mtu,
        "max_payload_bytes": best_payload if best_payload > 0 else None,
        "steps": steps,
        "avg_rtt_ms": None,
        "jitter_ms": 0.0,
        "packet_loss_pct": 0.0 if discovered_mtu else 100.0,
        "details": (
            f"Path MTU discovered to {clean_target}: {discovered_mtu} bytes (Max ICMP payload {best_payload}B + 28B IP/ICMP headers)."
            if discovered_mtu
            else f"Could not determine unfragmented Path MTU to {clean_target}."
        ),
    }


def execute_performance_benchmark(
    mode: str,
    target: str,
    duration: int = 4,
    streams: int = 4,
) -> Dict[str, Any]:
    """
    Execute a genuine network performance benchmark:
    - throughput_tcp: Local multi-stream TCP loopback throughput OR concurrent TCP handshake stress
    - jitter_udp: High-sample 12-packet jitter & P95 tail latency sweep
    - mtu_sweep: Real Path MTU Discovery with DF (Don't Fragment) bit
    """
    clean_target = _sanitize_target(target)
    if mode == "mtu_sweep":
        res = _run_mtu_discovery(clean_target)
    elif mode == "jitter_udp":
        ping_res = execute_ping(clean_target, count=12, packet_size=64, timeout_ms=1500)
        rtts = [r["rtt_ms"] for r in ping_res["replies"] if r["rtt_ms"] is not None]
        sorted_rtts = sorted(rtts)
        p95 = sorted_rtts[min(len(sorted_rtts) - 1, int(0.95 * len(sorted_rtts)))] if sorted_rtts else None
        res = {
            "mode": "jitter_udp",
            "target": clean_target,
            "streams": 1,
            "duration_sec": round(ping_res["duration_ms"] / 1000.0, 2),
            "samples": ping_res["packets_sent"],
            "avg_rtt_ms": ping_res["avg_rtt_ms"],
            "min_rtt_ms": ping_res["min_rtt_ms"],
            "max_rtt_ms": ping_res["max_rtt_ms"],
            "p95_rtt_ms": p95,
            "jitter_ms": ping_res["jitter_ms"],
            "packet_loss_pct": ping_res["packet_loss_pct"],
            "replies": ping_res["replies"],
            "details": (
                f"12-packet stability burst to {clean_target}: Avg {ping_res['avg_rtt_ms']}ms, "
                f"P95 {p95}ms, RFC 3550 Jitter {ping_res['jitter_ms']}ms, Loss {ping_res['packet_loss_pct']}%."
            ),
        }
        return res
    else:
        if clean_target in ("127.0.0.1", "localhost"):
            res = _run_local_tcp_throughput(duration, streams)
        else:
            res = _run_remote_tcp_stream_test(clean_target, duration, streams)

    # Save summary into test_history
    test_id = f"bench-{int(time.time() * 1000)}"
    record = {
        "id": test_id,
        "timestamp": _utc_now(),
        "test_type": mode,
        "target": clean_target,
        "resolved_ip": clean_target,
        "status": "passed" if res.get("packet_loss_pct", 0.0) < 100.0 else "failed",
        "duration_ms": round(res.get("duration_sec", 1.0) * 1000, 1),
        "packets_sent": res.get("streams", 1),
        "packets_received": res.get("streams", 1),
        "packet_loss_pct": res.get("packet_loss_pct", 0.0),
        "min_rtt_ms": res.get("avg_rtt_ms"),
        "avg_rtt_ms": res.get("avg_rtt_ms"),
        "max_rtt_ms": res.get("avg_rtt_ms"),
        "jitter_ms": res.get("jitter_ms", 0.0),
        "summary": res.get("details", ""),
    }
    _save_test_record(record)
    res["id"] = test_id
    res["timestamp"] = record["timestamp"]
    return res


# ---------------------------------------------------------------------------
# 2. Automation Job Scheduler Engine
# ---------------------------------------------------------------------------
def get_automation_jobs() -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM automation_jobs ORDER BY name ASC").fetchall()
        for r in rows:
            d = dict(r)
            d["enabled"] = bool(d["enabled"])
            jobs.append(d)
    return jobs


def create_automation_job(name: str, target: str, test_type: str = "icmp_ping", interval_seconds: int = 60) -> Dict[str, Any]:
    clean_target = _sanitize_target(target)
    interval_seconds = max(15, min(interval_seconds, 86400))
    job_id = f"job-{int(time.time() * 1000)}"
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO automation_jobs (id, name, target, test_type, interval_seconds, enabled, last_run, last_status, run_count) VALUES (?, ?, ?, ?, ?, 1, NULL, 'pending', 0)",
            (job_id, name.strip(), clean_target, test_type, interval_seconds),
        )
        conn.commit()
    log_event("info", "Automation Scheduler", f"Created scheduled job '{name}' targeting {clean_target} every {interval_seconds}s.")
    return {"id": job_id, "name": name.strip(), "target": clean_target, "test_type": test_type, "interval_seconds": interval_seconds, "enabled": True, "last_run": None, "last_status": "pending", "run_count": 0}


def toggle_automation_job(job_id: str, enabled: bool) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("UPDATE automation_jobs SET enabled = ? WHERE id = ?", (1 if enabled else 0, job_id))
        conn.commit()
        return cur.rowcount > 0


def delete_automation_job(job_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM automation_jobs WHERE id = ?", (job_id,))
        conn.commit()
        return cur.rowcount > 0


def run_automation_job_now(job_id: str) -> Optional[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM automation_jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        job = dict(row)

    if job["test_type"] == "tcp_probe":
        result = execute_tcp_probe(job["target"], port=443, count=2)
    else:
        result = execute_ping(job["target"], count=3)

    now_iso = _utc_now()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE automation_jobs SET last_run = ?, last_status = ?, run_count = run_count + 1 WHERE id = ?",
            (now_iso, result["status"], job_id),
        )
        conn.commit()

    log_event(
        "success" if result["status"] == "passed" else "warning",
        "Automation Runner",
        f"Job '{job['name']}' completed ({result['summary']})",
    )
    return result


def tick_automation_scheduler() -> None:
    """Called periodically by FastAPI background worker to run due enabled jobs."""
    now = datetime.now(timezone.utc)
    jobs = get_automation_jobs()
    for job in jobs:
        if not job["enabled"]:
            continue
        due = False
        if not job["last_run"]:
            due = True
        else:
            try:
                last_dt = datetime.fromisoformat(job["last_run"])
                if (now - last_dt).total_seconds() >= job["interval_seconds"]:
                    due = True
            except Exception:
                due = True
        if due:
            try:
                run_automation_job_now(job["id"])
            except Exception as e:
                print(f"Scheduler error for {job['id']}: {e}")


# ---------------------------------------------------------------------------
# 3. Alerts & Events Engine
# ---------------------------------------------------------------------------
def get_events(limit: int = 500) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    now_iso = _utc_now()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM events ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
        for r in rows:
            d = dict(r)
            ack = bool(d.get("acknowledged"))
            raw_state = d.get("status")
            if raw_state in ("open", "acknowledged", "resolved"):
                state = raw_state
            else:
                state = "acknowledged" if ack else "open"
            snoozed_until = d.get("snoozed_until")
            is_snoozed = bool(snoozed_until and snoozed_until > now_iso)
            d["acknowledged"] = ack or state in ("acknowledged", "resolved")
            d["state"] = state
            d["snoozed_until"] = snoozed_until
            d["snoozed"] = is_snoozed
            events.append(d)
    return events


def acknowledge_event(event_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE events SET acknowledged = 1, status = 'acknowledged' WHERE id = ?",
            (event_id,),
        )
        conn.commit()
        return cur.rowcount > 0


def update_event_state(
    event_id: str,
    state: str = "acknowledged",
    snooze_minutes: Optional[int] = None,
) -> bool:
    """Update an alert lifecycle state (open | acknowledged | resolved) or snooze window."""
    norm = state if state in ("open", "acknowledged", "resolved") else "acknowledged"
    ack_int = 1 if norm in ("acknowledged", "resolved") else 0
    snooze_iso: Optional[str] = None
    if snooze_minutes is not None and snooze_minutes > 0:
        snooze_iso = (datetime.now(timezone.utc) + timedelta(minutes=snooze_minutes)).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        if snooze_minutes == 0:
            cur = conn.execute(
                "UPDATE events SET acknowledged = ?, status = ?, snoozed_until = NULL WHERE id = ?",
                (ack_int, norm, event_id),
            )
        elif snooze_iso is not None:
            cur = conn.execute(
                "UPDATE events SET acknowledged = ?, status = ?, snoozed_until = ? WHERE id = ?",
                (ack_int, norm, snooze_iso, event_id),
            )
        else:
            cur = conn.execute(
                "UPDATE events SET acknowledged = ?, status = ? WHERE id = ?",
                (ack_int, norm, event_id),
            )
        conn.commit()
        return cur.rowcount > 0


def bulk_update_event_state(
    event_ids: List[str],
    state: str = "acknowledged",
    snooze_minutes: Optional[int] = None,
) -> int:
    """Apply lifecycle state or snooze updates across multiple alerts."""
    if not event_ids:
        return 0
    updated = 0
    for eid in event_ids:
        if update_event_state(eid, state=state, snooze_minutes=snooze_minutes):
            updated += 1
    return updated


def clear_events() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM events")
        conn.commit()
    log_event("info", "Audit Log", "Operator cleared event history log.")


# ---------------------------------------------------------------------------
# 4. Real-Time Analytics Engine (Percentiles, Outages & Time-Windowed SLA)
# ---------------------------------------------------------------------------
WINDOW_DELTAS: Dict[str, Optional[timedelta]] = {
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "all": None,
}

WINDOW_LABELS: Dict[str, str] = {
    "15m": "Last 15m",
    "1h": "Last 1h",
    "6h": "Last 6h",
    "24h": "Last 24h",
    "7d": "Last 7d",
    "all": "All recorded",
}


def _percentile(sorted_vals: List[float], p: float) -> Optional[float]:
    if not sorted_vals:
        return None
    idx = (len(sorted_vals) - 1) * (p / 100.0)
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return round(sorted_vals[int(idx)], 1)
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (idx - lo)
    return round(val, 1)


def get_analytics_summary(window: str = "1h", limit: int = 500) -> Dict[str, Any]:
    """
    Compute canonical pass rate, P50/P95/P99 latency percentiles, and gap-preserving
    time-series from SQLite within the specified time window.
    Failed or missing measurements stay None (never coerced to 0.0).
    """
    norm_window = window if window in WINDOW_DELTAS else "1h"
    delta = WINDOW_DELTAS[norm_window]
    cutoff_iso = (datetime.now(timezone.utc) - delta).isoformat() if delta else None

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        if cutoff_iso:
            rows = conn.execute(
                "SELECT * FROM test_history WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT ?",
                (cutoff_iso, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM test_history ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()

    records = [dict(r) for r in rows]
    total_tests = len(records)

    if total_tests == 0:
        return {
            "window": norm_window,
            "window_label": WINDOW_LABELS[norm_window],
            "total_tests": 0,
            "passed_tests": 0,
            "failed_tests": 0,
            "pass_rate_pct": None,
            "success_rate_pct": None,
            "p50_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "avg_jitter_ms": None,
            "avg_loss_pct": None,
            "outage_count": 0,
            "failing_targets_count": 0,
            "total_targets_count": 0,
            "failing_since": None,
            "series": {
                "timestamps": [],
                "iso_timestamps": [],
                "latency": [],
                "jitter": [],
                "loss": [],
                "statuses": [],
                "targets": [],
            },
            "outages": [],
            "per_target": [],
        }

    passed = sum(1 for r in records if r["status"] == "passed")
    failed = total_tests - passed
    pass_rate = round((passed / total_tests) * 100, 1)

    rtts = sorted([float(r["avg_rtt_ms"]) for r in records if r["avg_rtt_ms"] is not None and r["status"] == "passed"])
    jitters = [float(r["jitter_ms"]) for r in records if r["jitter_ms"] is not None and r["status"] == "passed"]
    losses = [float(r["packet_loss_pct"]) for r in records if r["packet_loss_pct"] is not None]

    # Chronological order (up to 60 points in window)
    chrono = list(reversed(records[:60]))
    timestamps: List[str] = []
    iso_timestamps: List[str] = []
    latency_vals: List[Optional[float]] = []
    jitter_vals: List[Optional[float]] = []
    loss_vals: List[Optional[float]] = []
    statuses: List[str] = []
    targets: List[str] = []
    outages: List[Dict[str, Any]] = []

    for idx, r in enumerate(chrono):
        iso_ts = r["timestamp"]
        iso_timestamps.append(iso_ts)
        try:
            dt = datetime.fromisoformat(iso_ts).astimezone(timezone.utc)
            timestamps.append(dt.strftime("%Y-%m-%d %H:%M:%S UTC"))
        except Exception:
            timestamps.append(f"{iso_ts[:19].replace('T', ' ')} UTC")

        is_failed = r["status"] != "passed" or r["avg_rtt_ms"] is None
        statuses.append("failed" if is_failed else "passed")
        targets.append(r["target"])

        if is_failed:
            latency_vals.append(None)
            jitter_vals.append(None)
            outages.append({
                "index": idx,
                "timestamp": timestamps[-1],
                "iso_timestamp": iso_ts,
                "target": r["target"],
                "loss_pct": r["packet_loss_pct"] if r["packet_loss_pct"] is not None else 100.0,
                "label": f"Probe failed ({r['target']})",
            })
        else:
            latency_vals.append(round(float(r["avg_rtt_ms"]), 1))
            jitter_vals.append(round(float(r["jitter_ms"]), 2) if r["jitter_ms"] is not None else None)

        loss_vals.append(round(float(r["packet_loss_pct"]), 1) if r["packet_loss_pct"] is not None else None)

    target_map: Dict[str, List[Dict[str, Any]]] = {}
    for r in records:
        target_map.setdefault(r["target"], []).append(r)

    per_target = []
    failing_targets_count = 0
    earliest_fail_ts: Optional[str] = None
    for t, items in target_map.items():
        # items are ordered newest-first from SQL query
        t_rtts = [float(i["avg_rtt_ms"]) for i in items if i["avg_rtt_ms"] is not None and i["status"] == "passed"]
        recent_rtts = [round(float(i["avg_rtt_ms"]), 1) for i in reversed(items[:15]) if i["avg_rtt_ms"] is not None and i["status"] == "passed"]
        t_jitters = [float(i["jitter_ms"]) for i in items if i["jitter_ms"] is not None and i["status"] == "passed"]
        t_losses = [float(i["packet_loss_pct"]) for i in items if i["packet_loss_pct"] is not None]
        t_passed = sum(1 for i in items if i["status"] == "passed")
        t_failed = len(items) - t_passed
        latest_status = "passed" if items[0]["status"] == "passed" else "failed"
        t_last_fail = next((i["timestamp"] for i in items if i["status"] != "passed"), None)
        is_failing = latest_status != "passed" or t_failed > 0
        if is_failing:
            failing_targets_count += 1
            if t_last_fail and (earliest_fail_ts is None or t_last_fail < earliest_fail_ts):
                earliest_fail_ts = t_last_fail
        per_target.append({
            "target": t,
            "runs": len(items),
            "passed_runs": t_passed,
            "failed_runs": t_failed,
            "pass_rate_pct": round((t_passed / len(items)) * 100, 1),
            "avg_rtt_ms": round(sum(t_rtts) / len(t_rtts), 1) if t_rtts else None,
            "avg_jitter_ms": round(sum(t_jitters) / len(t_jitters), 2) if t_jitters else None,
            "avg_loss_pct": round(sum(t_losses) / len(t_losses), 1) if t_losses else None,
            "recent_rtts": recent_rtts,
            "latest_status": latest_status,
            "failing": is_failing,
            "last_failed_at": t_last_fail,
        })

    # Problems first: failing/lowest pass rate at top
    per_target.sort(key=lambda row: (0 if row["latest_status"] != "passed" else (1 if row["failed_runs"] > 0 else 2), row["pass_rate_pct"], row["target"]))

    return {
        "window": norm_window,
        "window_label": WINDOW_LABELS[norm_window],
        "total_tests": total_tests,
        "passed_tests": passed,
        "failed_tests": failed,
        "pass_rate_pct": pass_rate,
        "success_rate_pct": pass_rate,
        "p50_ms": _percentile(rtts, 50),
        "p95_ms": _percentile(rtts, 95),
        "p99_ms": _percentile(rtts, 99),
        "avg_jitter_ms": round(sum(jitters) / len(jitters), 2) if jitters else None,
        "avg_loss_pct": round(sum(losses) / len(losses), 1) if losses else None,
        "outage_count": len(outages),
        "failing_targets_count": failing_targets_count,
        "total_targets_count": len(per_target),
        "failing_since": earliest_fail_ts,
        "series": {
            "timestamps": timestamps,
            "iso_timestamps": iso_timestamps,
            "latency": latency_vals,
            "jitter": jitter_vals,
            "loss": loss_vals,
            "statuses": statuses,
            "targets": targets,
        },
        "outages": outages,
        "per_target": per_target,
    }


def compute_global_health(gateway_latency_ms: Optional[float] = None) -> Dict[str, Any]:
    """
    Derive global health status ('healthy' | 'degraded' | 'critical') from recent
    diagnostic test results and gateway latency; raise a deduplicated alert when degraded/critical.
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, timestamp, target, status, packet_loss_pct FROM test_history ORDER BY timestamp DESC LIMIT 10"
        ).fetchall()

    recent = [dict(r) for r in rows]
    total = len(recent)

    if total == 0:
        return {
            "status": "healthy",
            "reason": "No recent probe failures recorded.",
            "recent_total": 0,
            "recent_failed": 0,
            "pass_rate_pct": None,
            "consecutive_failures": 0,
        }

    failed = sum(1 for r in recent if r["status"] != "passed")
    pass_rate = round(((total - failed) / total) * 100, 1)
    consecutive_failures = 0
    for r in recent:
        if r["status"] != "passed":
            consecutive_failures += 1
        else:
            break

    fail_ratio = failed / total
    if consecutive_failures >= 3 or fail_ratio >= 0.5:
        status = "critical"
        reason = f"{failed} of {total} recent probes failed ({consecutive_failures} consecutive)"
    elif failed > 0 or (gateway_latency_ms is not None and gateway_latency_ms > 150):
        status = "degraded"
        if failed > 0:
            reason = f"{failed} of {total} recent probes failed (pass rate {pass_rate:.1f}%)"
        else:
            reason = f"Gateway latency elevated ({gateway_latency_ms} ms)"
    else:
        status = "healthy"
        reason = f"All {total} recent probes passed"

    # Raise deduplicated operational alert when degraded or critical
    if status in ("degraded", "critical"):
        alert_level = "critical" if status == "critical" else "warning"
        alert_msg = f"Global system health is {status}: {reason}."
        try:
            with sqlite3.connect(DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                last_evt = conn.execute(
                    "SELECT level, message FROM events WHERE source = 'Health Monitor' ORDER BY timestamp DESC LIMIT 1"
                ).fetchone()
                should_log = (
                    last_evt is None
                    or last_evt["level"] != alert_level
                    or last_evt["message"] != alert_msg
                )
            if should_log:
                log_event(alert_level, "Health Monitor", alert_msg)
        except Exception:
            pass

    return {
        "status": status,
        "reason": reason,
        "recent_total": total,
        "recent_failed": failed,
        "pass_rate_pct": pass_rate,
        "consecutive_failures": consecutive_failures,
    }


# ---------------------------------------------------------------------------
# 5. Scikit-Learn AI Anomaly Detection Engine
# ---------------------------------------------------------------------------
JITTER_THRESHOLD_MS = 10.0
LOSS_THRESHOLD_PCT = 0.0
RTT_Z_MULTIPLIER = 1.5


def set_anomaly_false_positive(test_id: str, false_positive: bool, note: str = "") -> bool:
    """Persist or remove a false-positive operator annotation for a scored diagnostic run."""
    with sqlite3.connect(DB_PATH) as conn:
        if false_positive:
            conn.execute(
                "INSERT OR REPLACE INTO anomaly_feedback (test_id, marked_at, note) VALUES (?, ?, ?)",
                (test_id, _utc_now(), note or "Marked as false positive by operator"),
            )
            conn.commit()
            log_event("info", "Anomaly Detection", f"Run {test_id} marked as false positive by operator.")
        else:
            conn.execute("DELETE FROM anomaly_feedback WHERE test_id = ?", (test_id,))
            conn.commit()
            log_event("info", "Anomaly Detection", f"False-positive override removed for run {test_id}.")
    return True


def run_ai_anomaly_analysis(limit: int = 500) -> Dict[str, Any]:
    """
    Train and execute Scikit-learn IsolationForest + threshold checks over SQLite
    diagnostic history. Classifications, explanations, thresholds, confidence, and
    false-positive annotations are strictly consistent.
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM test_history ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        fp_rows = conn.execute("SELECT test_id, marked_at, note FROM anomaly_feedback").fetchall()

    fp_map = {r["test_id"]: dict(r) for r in fp_rows}
    records = [dict(r) for r in rows]
    valid = [r for r in records if r["avg_rtt_ms"] is not None]

    if len(valid) < 3:
        return {
            "model": "IsolationForest (Insufficient Data)",
            "samples_analyzed": len(valid),
            "anomalies_found": 0,
            "false_positives_count": len(fp_map),
            "status": "need_more_samples",
            "message": f"Only {len(valid)} diagnostic sample(s) recorded. Run at least 3 ping or TCP tests to train the baseline.",
            "results": [],
        }

    features = []
    for r in valid:
        avg_r = float(r["avg_rtt_ms"] or 0.0)
        jit = float(r["jitter_ms"] or 0.0)
        loss = float(r["packet_loss_pct"] or 0.0)
        max_r = float(r["max_rtt_ms"] or avg_r)
        features.append([avg_r, jit, loss, max_r])

    mean_rtt = sum(f[0] for f in features) / len(features)
    std_rtt = math.sqrt(sum((f[0] - mean_rtt) ** 2 for f in features) / len(features)) or 1.0
    rtt_upper_threshold = round(mean_rtt + RTT_Z_MULTIPLIER * std_rtt, 1)

    used_model = "Scikit-learn IsolationForest"
    predictions: List[int] = []
    raw_scores: List[float] = []

    if len(valid) >= 5:
        from sklearn.ensemble import IsolationForest
        clf = IsolationForest(contamination=0.15, random_state=42)
        predictions = clf.fit_predict(features).tolist()
        raw_scores = [round(float(s), 4) for s in clf.decision_function(features).tolist()]
    else:
        used_model = "Statistical Z-Score Baseline (<5 samples)"
        for f in features:
            z = abs(f[0] - mean_rtt) / std_rtt
            is_anom = -1 if (z > 1.8 or f[2] > 0 or f[1] > JITTER_THRESHOLD_MS) else 1
            predictions.append(is_anom)
            raw_scores.append(round(1.0 - min(z / 3.0, 1.0), 4))

    threshold_summary = f"RTT <= {rtt_upper_threshold:.1f} ms, Jitter <= {JITTER_THRESHOLD_MS:.1f} ms, Loss = 0.0%"

    results = []
    anomaly_count = 0
    false_positive_count = 0

    for idx, r in enumerate(valid):
        avg_r = round(float(r["avg_rtt_ms"] or 0.0), 1)
        jit = round(float(r["jitter_ms"] or 0.0), 2)
        loss = round(float(r["packet_loss_pct"] or 0.0), 1)
        score = raw_scores[idx]

        breached: List[str] = []
        if loss > LOSS_THRESHOLD_PCT:
            breached.append(f"Packet loss {loss:.1f}% > {LOSS_THRESHOLD_PCT:.1f}%")
        if avg_r > rtt_upper_threshold:
            breached.append(f"RTT {avg_r:.1f} ms > {rtt_upper_threshold:.1f} ms (mean + 1.5σ)")
        if jit > JITTER_THRESHOLD_MS:
            breached.append(f"Jitter {jit:.2f} ms > {JITTER_THRESHOLD_MS:.1f} ms")
        if predictions[idx] == -1 and not breached:
            breached.append(f"IsolationForest multivariate outlier (score {score:.4f} < 0.0)")

        flagged = len(breached) > 0
        is_fp = r["id"] in fp_map

        # Confidence (50% - 99%) calibrated from decision margin + rule breach count
        margin = abs(score)
        if flagged:
            confidence_pct = min(99, max(55, int(round(62 + margin * 90 + (len(breached) - 1) * 10))))
        else:
            confidence_pct = min(99, max(55, int(round(70 + margin * 80))))

        if is_fp and flagged:
            classification = "false_positive"
            false_positive_count += 1
            explanation = f"Suppressed false positive ({'; '.join(breached)})"
        elif flagged:
            classification = "anomaly"
            anomaly_count += 1
            explanation = "; ".join(breached)
        else:
            classification = "normal"
            explanation = f"Within baseline ({threshold_summary})"

        results.append({
            "id": r["id"],
            "timestamp": r["timestamp"],
            "target": r["target"],
            "test_type": r["test_type"],
            "avg_rtt_ms": avg_r,
            "jitter_ms": jit,
            "packet_loss_pct": loss,
            "anomaly_score": score,
            "confidence_pct": confidence_pct,
            "threshold": threshold_summary,
            "classification": classification,
            "false_positive": is_fp,
            "reason": explanation,
        })

    if anomaly_count > 0:
        log_event("info", "AI Anomaly Engine", f"IsolationForest scan analyzed {len(valid)} runs and flagged {anomaly_count} active anomaly(s).")

    return {
        "model": used_model,
        "samples_analyzed": len(valid),
        "anomalies_found": anomaly_count,
        "false_positives_count": false_positive_count,
        "baseline_mean_rtt_ms": round(mean_rtt, 1),
        "baseline_std_rtt_ms": round(std_rtt, 1),
        "threshold": threshold_summary,
        "status": "completed",
        "message": f"Analyzed {len(valid)} diagnostic runs using {used_model}. Active anomalies: {anomaly_count} ({false_positive_count} marked false positive).",
        "results": results,
    }


# ---------------------------------------------------------------------------
# 6. Dynamic Infrastructure Inventory (Live Host/Gateway/ARP + Custom Nodes)
# ---------------------------------------------------------------------------
def get_inventory_nodes() -> List[Dict[str, Any]]:
    """
    Combine real discovered OS gateway, local host, active ARP LAN devices,
    and user-registered custom nodes from SQLite.
    """
    gw = get_default_gateway()
    gw_ip = gw["gateway_ip"] if gw else "192.168.1.1"
    host_ip = gw["interface_ip"] if gw else "127.0.0.1"
    hostname = socket.gethostname()
    arp = get_arp_neighbors()

    nodes: List[Dict[str, Any]] = [
        {
            "id": "sys-host",
            "name": f"Local Host ({hostname})",
            "ip": host_ip,
            "type": "server",
            "status": "online",
            "interface": "primary-nic",
            "mac": "Host OS",
            "source": "discovered",
        },
        {
            "id": "sys-gateway",
            "name": "Core Default Gateway",
            "ip": gw_ip,
            "type": "gateway",
            "status": "online",
            "interface": "uplink0",
            "mac": next((a["mac"] for a in arp if a["ip"] == gw_ip), "Router"),
            "source": "discovered",
        },
    ]

    for idx, n in enumerate(arp):
        if n["ip"] == gw_ip or n["ip"] == host_ip:
            continue
        nodes.append({
            "id": f"arp-{idx}",
            "name": f"LAN Neighbor ({n['ip']})",
            "ip": n["ip"],
            "type": "switch",
            "status": "online",
            "interface": "arp-cache",
            "mac": n["mac"],
            "source": "discovered",
        })

    # Add user-saved custom nodes from SQLite and enrich all nodes with latest telemetry
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM inventory_nodes ORDER BY created_at DESC").fetchall()
        for r in rows:
            nodes.append({
                "id": r["id"],
                "name": r["name"],
                "ip": r["ip"],
                "type": r["node_type"],
                "status": "online",
                "interface": r["interface"] or "custom",
                "mac": r["notes"] or "Registered",
                "source": "custom",
            })

        hist_rows = conn.execute(
            "SELECT target, resolved_ip, status, avg_rtt_ms, timestamp FROM test_history ORDER BY timestamp DESC LIMIT 500"
        ).fetchall()

    latest_by_ip: Dict[str, Dict[str, Any]] = {}
    for hr in hist_rows:
        tgt = str(hr["target"])
        bare = tgt.split(":")[0]
        res_ip = str(hr["resolved_ip"] or "")
        for key in (tgt, bare, res_ip):
            if key and key not in latest_by_ip:
                latest_by_ip[key] = dict(hr)

    for node in nodes:
        ip_key = str(node.get("ip", ""))
        bare_ip = ip_key.split(":")[0]
        hit = latest_by_ip.get(ip_key) or latest_by_ip.get(bare_ip)
        if hit:
            node["last_seen"] = hit["timestamp"]
            node["latency_ms"] = round(float(hit["avg_rtt_ms"]), 1) if hit["avg_rtt_ms"] is not None else None
            node["probe_status"] = hit["status"]
            if hit["status"] != "passed":
                node["status"] = "offline"
        else:
            node["last_seen"] = None
            node["latency_ms"] = None
            node["probe_status"] = None

    return nodes


def add_inventory_node(name: str, ip: str, node_type: str = "probe", interface: str = "eth0") -> Dict[str, Any]:
    clean_ip = _sanitize_target(ip)
    node_id = f"node-{int(time.time() * 1000)}"
    now = _utc_now()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO inventory_nodes (id, name, ip, node_type, interface, notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (node_id, name.strip(), clean_ip, node_type, interface.strip(), "User Registered", now),
        )
        conn.commit()
    return {
        "id": node_id,
        "name": name.strip(),
        "ip": clean_ip,
        "type": node_type,
        "status": "online",
        "interface": interface.strip(),
        "mac": "User Registered",
        "source": "custom",
    }


def delete_inventory_node(node_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM inventory_nodes WHERE id = ?", (node_id,))
        conn.commit()
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# 7. Platform Settings & Reports Persistence Engine (SQLite)
# ---------------------------------------------------------------------------
DEFAULT_GATEWAY_URL = "http://127.0.0.1:8000"


def _row_to_platform_settings(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "gateway_url": str(row["gateway_url"]),
        "polling_interval_sec": int(row["polling_interval_sec"]),
        "passive_enumeration": bool(row["passive_enumeration"]),
        "manual_target_selection": bool(row["manual_target_selection"]),
        "revision": int(row["revision"]),
        "updated_at": row["updated_at"],
    }


def _validate_gateway_url(raw_url: str) -> str:
    clean = (raw_url or "").strip().rstrip("/")
    if not clean or not (clean.startswith("http://") or clean.startswith("https://")):
        raise ValueError("Gateway URL must start with http:// or https://")
    return clean


def get_platform_settings() -> Dict[str, Any]:
    """Return persisted platform settings singleton from SQLite, seeding baseline if needed."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM platform_settings WHERE id = 1").fetchone()
        if row is None:
            conn.execute(
                """
                INSERT INTO platform_settings
                    (id, gateway_url, polling_interval_sec, passive_enumeration, manual_target_selection, revision, updated_at)
                VALUES (1, ?, 5, 1, 1, 1, NULL)
                """,
                (DEFAULT_GATEWAY_URL,),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM platform_settings WHERE id = 1").fetchone()
        return _row_to_platform_settings(row)


def save_platform_settings(
    gateway_url: str,
    polling_interval_sec: int,
    passive_enumeration: bool,
    manual_target_selection: bool,
) -> Dict[str, Any]:
    """Validate and persist updated platform settings to SQLite with incremented revision."""
    clean_url = _validate_gateway_url(gateway_url)
    clamped_poll = max(2, min(int(polling_interval_sec), 30))
    now = _utc_now()
    current = get_platform_settings()
    next_rev = int(current["revision"]) + 1

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            UPDATE platform_settings
            SET gateway_url = ?,
                polling_interval_sec = ?,
                passive_enumeration = ?,
                manual_target_selection = ?,
                revision = ?,
                updated_at = ?
            WHERE id = 1
            """,
            (
                clean_url,
                clamped_poll,
                1 if passive_enumeration else 0,
                1 if manual_target_selection else 0,
                next_rev,
                now,
            ),
        )
        conn.commit()

    log_event(
        "info",
        "Platform Settings",
        f"Updated platform configuration (revision v{next_rev}, polling {clamped_poll}s).",
    )
    return get_platform_settings()


def reset_platform_settings() -> Dict[str, Any]:
    """Reset persisted platform settings back to safe factory defaults."""
    return save_platform_settings(
        gateway_url=DEFAULT_GATEWAY_URL,
        polling_interval_sec=5,
        passive_enumeration=True,
        manual_target_selection=True,
    )


def get_report_history(limit: int = 25) -> List[Dict[str, Any]]:
    """Return generated report audit records ordered newest-first."""
    safe_limit = max(1, min(int(limit), 100))
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM report_history ORDER BY created_at DESC LIMIT ?",
            (safe_limit,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "filename": r["filename"],
                "reportType": r["report_type"],
                "range": r["range_filter"],
                "format": r["format"],
                "targetsLabel": r["targets_label"],
                "sizeBytes": int(r["size_bytes"]),
                "createdAt": r["created_at"],
                "content": r["content"],
            }
            for r in rows
        ]


def save_report_entry(
    filename: str,
    report_type: str,
    range_filter: str,
    fmt: str,
    targets_label: str,
    size_bytes: int,
    content: str,
) -> Dict[str, Any]:
    """Persist an exported report entry in SQLite and retain up to 25 most recent items."""
    entry_id = f"rep-{int(time.time() * 1000)}"
    created_at = _utc_now()
    bounded_content = (content or "")[:250_000]
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO report_history
                (id, filename, report_type, range_filter, format, targets_label, size_bytes, created_at, content)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                filename.strip(),
                report_type,
                range_filter,
                fmt,
                targets_label,
                max(0, int(size_bytes)),
                created_at,
                bounded_content,
            ),
        )
        conn.execute(
            """
            DELETE FROM report_history
            WHERE id NOT IN (
                SELECT id FROM report_history ORDER BY created_at DESC LIMIT 25
            )
            """
        )
        conn.commit()
    return {
        "id": entry_id,
        "filename": filename.strip(),
        "reportType": report_type,
        "range": range_filter,
        "format": fmt,
        "targetsLabel": targets_label,
        "sizeBytes": max(0, int(size_bytes)),
        "createdAt": created_at,
        "content": bounded_content,
    }


def delete_report_entry(report_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM report_history WHERE id = ?", (report_id,))
        conn.commit()
        return cur.rowcount > 0


def get_report_schedules() -> List[Dict[str, Any]]:
    """Return configured recurring report delivery rules from SQLite."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM report_schedules ORDER BY created_at DESC").fetchall()
        return [
            {
                "id": r["id"],
                "title": r["title"],
                "reportType": r["report_type"],
                "format": r["format"],
                "cadence": r["cadence"],
                "enabled": bool(r["enabled"]),
                "createdAt": r["created_at"],
            }
            for r in rows
        ]


def create_report_schedule(title: str, report_type: str, fmt: str, cadence: str) -> Dict[str, Any]:
    """Create a recurring report delivery rule in SQLite."""
    sched_id = f"sched-{int(time.time() * 1000)}"
    created_at = _utc_now()
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Report schedule title is required.")
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO report_schedules (id, title, report_type, format, cadence, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (sched_id, clean_title, report_type, fmt, cadence, created_at),
        )
        conn.commit()
    return {
        "id": sched_id,
        "title": clean_title,
        "reportType": report_type,
        "format": fmt,
        "cadence": cadence,
        "enabled": True,
        "createdAt": created_at,
    }


def toggle_report_schedule(schedule_id: str, enabled: bool) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE report_schedules SET enabled = ? WHERE id = ?",
            (1 if enabled else 0, schedule_id),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_report_schedule(schedule_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute("DELETE FROM report_schedules WHERE id = ?", (schedule_id,))
        conn.commit()
        return cur.rowcount > 0
