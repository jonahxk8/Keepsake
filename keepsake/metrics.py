"""In-process metrics registry. No private content, ever: command
names, counts, latencies and status flags only."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
import statistics
import time
from collections import Counter, defaultdict, deque


class Metrics:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.started_at = clock()
        self.commands: Counter = Counter()
        self.command_failures: Counter = Counter()
        self.api_failures: Counter = Counter()
        self.rate_limit_events = 0
        self.search_latencies: deque = deque(maxlen=500)
        self.loop_latencies: deque = deque(maxlen=120)

    def command(self, name: str, ok: bool = True) -> None:
        self.commands[name or "unknown"] += 1
        if not ok:
            self.command_failures[name or "unknown"] += 1

    def api_failure(self, service: str) -> None:
        self.api_failures[service] += 1

    def rate_limited(self) -> None:
        self.rate_limit_events += 1

    def search(self, seconds: float) -> None:
        self.search_latencies.append(seconds)

    def loop_lag(self, seconds: float) -> None:
        self.loop_latencies.append(seconds)

    @staticmethod
    def _pct(values, pct: float):
        if not values:
            return None
        ordered = sorted(values)
        index = min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1))))
        return ordered[index]

    def snapshot(self) -> dict:
        rss_mb = None
        try:
            with open("/proc/self/status", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("VmRSS:"):
                        rss_mb = int(line.split()[1]) // 1024
                        break
        except (OSError, ValueError, IndexError):
            rss_mb = None
        return {
            "uptime_seconds": int(self.clock() - self.started_at),
            "commands_total": sum(self.commands.values()),
            "commands_top": self.commands.most_common(8),
            "command_failures": dict(self.command_failures),
            "api_failures": dict(self.api_failures),
            "rate_limit_events": self.rate_limit_events,
            "search_p50_ms": None if not self.search_latencies else round(1000 * statistics.median(self.search_latencies), 1),
            "search_p95_ms": None if not self.search_latencies else round(1000 * self._pct(list(self.search_latencies), 95), 1),
            "loop_lag_p95_ms": None if not self.loop_latencies else round(1000 * self._pct(list(self.loop_latencies), 95), 1),
            "memory_rss_mb": rss_mb,
            "pid": os.getpid(),
        }

    def text(self) -> str:
        s = self.snapshot()
        lines = [
            f"Uptime: {s['uptime_seconds']}s",
            f"Commands run: {s['commands_total']}"
            + (f" (top: {', '.join(f'{n} x{c}' for n, c in s['commands_top'][:5])})" if s["commands_top"] else ""),
            f"Command failures: {sum(s['command_failures'].values())}",
            f"API failures: {s['api_failures'] or 'none'}",
            f"Rate-limit events: {s['rate_limit_events']}",
            f"Search latency p50/p95: {s['search_p50_ms']}ms / {s['search_p95_ms']}ms",
            f"Event-loop lag p95: {s['loop_lag_p95_ms']}ms",
            f"Memory (RSS): {s['memory_rss_mb']} MB",
        ]
        return "\n".join(lines)


    def write_snapshot(self, data_dir, keep: int = 48) -> Path:
        """Write a bounded, rotated metrics snapshot under
        DATA_DIR/metrics/ (JSON, no private data) and return its
        path. External Prometheus would need a web process, which
        Keepsake deliberately does not run."""
        folder = Path(data_dir) / "metrics"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        payload = {"written_at": datetime.now(timezone.utc).isoformat(),
                   **self.snapshot()}
        path = folder / f"metrics-{stamp}.json"
        path.write_text(json.dumps(payload, indent=2, default=str),
                        encoding="utf-8")
        (folder / "latest.json").write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8")
        snapshots = sorted(folder.glob("metrics-*.json"))
        for old in snapshots[:-keep] if keep > 0 else []:
            try:
                old.unlink()
            except OSError:
                pass
        return path
