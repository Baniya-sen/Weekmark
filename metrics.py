from __future__ import annotations

import logging
import math
import threading
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse, PlainTextResponse

from auth.dependencies import Current_User_Optional
from config import EmpRole, get_configs
from postgres import engine

_SKIP_PREFIXES = ("/assets/", "/internal/metrics", "/api/internal/metrics", "/metrics", "/favicon.ico")
_MAX_SAMPLES = 10_000
_HISTORY_BUCKETS = 60
_SLOW_REQUEST_MS = 300.0
http_logger = logging.getLogger("weekmark.http")


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(sorted_vals[lo], 2)
    weight = rank - lo
    return round(sorted_vals[lo] * (1.0 - weight) + sorted_vals[hi] * weight, 2)


def _read_db_pool() -> dict[str, Any]:
    pool = engine.pool
    size_fn = getattr(pool, "size", None)
    checked_out_fn = getattr(pool, "checkedout", None)
    checked_in_fn = getattr(pool, "checkedin", None)
    overflow_fn = getattr(pool, "overflow", None)

    size = int(size_fn()) if callable(size_fn) else 0
    checked_out = int(checked_out_fn()) if callable(checked_out_fn) else 0
    checked_in = int(checked_in_fn()) if callable(checked_in_fn) else 0
    overflow = max(0, int(overflow_fn())) if callable(overflow_fn) else 0
    max_overflow = max(0, int(getattr(pool, "_max_overflow", 0) or 0))
    capacity = size + max_overflow if size > 0 else max(1, checked_out)
    util_pct = round(min(100.0, (checked_out / capacity) * 100.0), 1) if size > 0 else 0.0

    return {
        "size": size,
        "max_overflow": max_overflow,
        "capacity": capacity if size > 0 else 0,
        "checked_out": checked_out,
        "checked_in": checked_in,
        "overflow": overflow,
        "utilization_pct": util_pct,
    }


class MetricsCollector:
    def __init__(self, window_sec: int = 60, max_samples: int = _MAX_SAMPLES) -> None:
        self._window_sec = window_sec
        self._lock = threading.Lock()
        self._started_at = time.time()
        self._total_requests = 0
        self._total_4xx = 0
        self._total_5xx = 0
        self._in_flight = 0
        # Entries: (epoch_sec, route_key, latency_ms, status_code)
        self._samples: deque[tuple[float, str, float, int]] = deque(maxlen=max_samples)
        # Per-second rolling buckets keyed by int(epoch_sec)
        self._sec_buckets: dict[int, list[Any]] = {}

    def enter_request(self) -> None:
        with self._lock:
            self._in_flight += 1

    def exit_request(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)

    def record(self, route_key: str, latency_ms: float, status_code: int) -> None:
        now = time.time()
        sec = int(now)
        with self._lock:
            self._total_requests += 1
            if 400 <= status_code < 500:
                self._total_4xx += 1
            elif status_code >= 500:
                self._total_5xx += 1

            self._samples.append((now, route_key, latency_ms, status_code))

            bucket = self._sec_buckets.get(sec)
            if bucket is None:
                # [count, count_4xx, count_5xx, [latencies]]
                bucket = [0, 0, 0, []]
                self._sec_buckets[sec] = bucket
            bucket[0] += 1
            if 400 <= status_code < 500:
                bucket[1] += 1
            elif status_code >= 500:
                bucket[2] += 1
            if len(bucket[3]) < 500:
                bucket[3].append(latency_ms)

            # Prune old per-second buckets so memory stays strictly bounded
            cutoff = sec - (_HISTORY_BUCKETS + 5)
            stale = [k for k in self._sec_buckets if k < cutoff]
            for k in stale:
                del self._sec_buckets[k]

    def reset(self) -> None:
        with self._lock:
            self._started_at = time.time()
            self._total_requests = 0
            self._total_4xx = 0
            self._total_5xx = 0
            self._in_flight = 0
            self._samples.clear()
            self._sec_buckets.clear()

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        now_sec = int(now)
        cutoff = now - self._window_sec

        with self._lock:
            recent = [s for s in self._samples if s[0] >= cutoff]
            in_flight = self._in_flight
            total_requests = self._total_requests
            total_4xx = self._total_4xx
            total_5xx = self._total_5xx
            uptime_sec = max(0, int(now - self._started_at))

            history: list[dict[str, Any]] = []
            for sec in range(now_sec - _HISTORY_BUCKETS + 1, now_sec + 1):
                b = self._sec_buckets.get(sec)
                if b:
                    lats = sorted(b[3])
                    history.append({
                        "ts": sec,
                        "rps": b[0],
                        "errors_4xx": b[1],
                        "errors_5xx": b[2],
                        "p50_ms": _percentile(lats, 50),
                        "p95_ms": _percentile(lats, 95),
                    })
                else:
                    history.append({
                        "ts": sec,
                        "rps": 0,
                        "errors_4xx": 0,
                        "errors_5xx": 0,
                        "p50_ms": 0.0,
                        "p95_ms": 0.0,
                    })

        all_lats = sorted(s[2] for s in recent)
        req_count = len(recent)
        c_4xx = sum(1 for s in recent if 400 <= s[3] < 500)
        c_5xx = sum(1 for s in recent if s[3] >= 500)
        rate_4xx = round((c_4xx / req_count) * 100.0, 2) if req_count else 0.0
        rate_5xx = round((c_5xx / req_count) * 100.0, 2) if req_count else 0.0
        p50 = _percentile(all_lats, 50)
        p95 = _percentile(all_lats, 95)
        p99 = _percentile(all_lats, 99)
        avg = round(sum(all_lats) / req_count, 2) if req_count else 0.0
        traffic_rps = round(req_count / self._window_sec, 2)

        by_route: dict[str, list[tuple[float, int]]] = defaultdict(list)
        for _, rk, lat, code in recent:
            by_route[rk].append((lat, code))

        routes_summary = []
        for rk, entries in by_route.items():
            rlats = sorted(e[0] for e in entries)
            routes_summary.append({
                "path": rk,
                "count": len(entries),
                "p50_ms": _percentile(rlats, 50),
                "p95_ms": _percentile(rlats, 95),
                "p99_ms": _percentile(rlats, 99),
                "errors_4xx": sum(1 for e in entries if 400 <= e[1] < 500),
                "errors_5xx": sum(1 for e in entries if e[1] >= 500),
            })
        routes_summary.sort(key=lambda r: (r["errors_5xx"], r["p95_ms"], r["count"]), reverse=True)

        db_pool = _read_db_pool()

        if rate_5xx >= 5.0 or p95 >= 1500.0 or db_pool["utilization_pct"] >= 90.0:
            health = "critical"
            summary = "High latency, server errors, or DB pool near capacity."
        elif rate_5xx >= 1.0 or p95 >= 500.0 or db_pool["utilization_pct"] >= 70.0:
            health = "degraded"
            summary = "Some requests are slower than target or errors are elevated."
        else:
            health = "healthy"
            summary = "All 4 golden signals are within healthy limits."

        return {
            "status": health,
            "summary": summary,
            "uptime_sec": uptime_sec,
            "window_sec": self._window_sec,
            "traffic_rps": traffic_rps,
            "requests_in_window": req_count,
            "total_requests": total_requests,
            "in_flight": in_flight,
            "latency_ms": {"avg": avg, "p50": p50, "p95": p95, "p99": p99},
            "errors": {
                "count_4xx": c_4xx,
                "count_5xx": c_5xx,
                "rate_4xx_pct": rate_4xx,
                "rate_5xx_pct": rate_5xx,
                "total_4xx": total_4xx,
                "total_5xx": total_5xx,
            },
            "db_pool": db_pool,
            "routes": routes_summary,
            "history": history,
        }

    def to_prometheus(self) -> str:
        snap = self.snapshot()
        pool = snap["db_pool"]
        lat = snap["latency_ms"]
        errs = snap["errors"]
        lines = [
            "# HELP weekmark_http_requests_total Total HTTP requests handled.",
            "# TYPE weekmark_http_requests_total counter",
            f"weekmark_http_requests_total {snap['total_requests']}",
            "# HELP weekmark_http_errors_total Total HTTP error responses by class.",
            "# TYPE weekmark_http_errors_total counter",
            f'weekmark_http_errors_total{{class="4xx"}} {errs["total_4xx"]}',
            f'weekmark_http_errors_total{{class="5xx"}} {errs["total_5xx"]}',
            "# HELP weekmark_http_in_flight Current in-flight HTTP requests.",
            "# TYPE weekmark_http_in_flight gauge",
            f"weekmark_http_in_flight {snap['in_flight']}",
            "# HELP weekmark_http_latency_ms Rolling window HTTP latency percentiles.",
            "# TYPE weekmark_http_latency_ms gauge",
            f'weekmark_http_latency_ms{{quantile="0.5"}} {lat["p50"]}',
            f'weekmark_http_latency_ms{{quantile="0.95"}} {lat["p95"]}',
            f'weekmark_http_latency_ms{{quantile="0.99"}} {lat["p99"]}',
            "# HELP weekmark_db_pool_connections SQLAlchemy DB connection pool state.",
            "# TYPE weekmark_db_pool_connections gauge",
            f'weekmark_db_pool_connections{{state="size"}} {pool["size"]}',
            f'weekmark_db_pool_connections{{state="checked_out"}} {pool["checked_out"]}',
            f'weekmark_db_pool_connections{{state="overflow"}} {pool["overflow"]}',
        ]
        return "\n".join(lines) + "\n"


collector = MetricsCollector(window_sec=60)


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    return f"{request.method} {path}"


async def metrics_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith(_SKIP_PREFIXES):
        return await call_next(request)

    collector.enter_request()
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        collector.exit_request()
        route_key = _route_label(request)
        collector.record(route_key, elapsed_ms, status_code)
        if status_code >= 500:
            http_logger.error("%s -> %d (%.1f ms) [ERROR]", route_key, status_code, elapsed_ms)
        elif elapsed_ms >= _SLOW_REQUEST_MS:
            http_logger.warning("%s -> %d (%.1f ms) [SLOW]", route_key, status_code, elapsed_ms)
        elif status_code >= 400:
            http_logger.info("%s -> %d (%.1f ms)", route_key, status_code, elapsed_ms)


router = APIRouter()


def _guard_internal(user) -> None:
    if get_configs().is_dev:
        return
    if not user or user.role != EmpRole.admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


@router.get("/internal/metrics")
def metrics_page(user: Current_User_Optional):
    _guard_internal(user)
    return FileResponse("frontend/dist/index.html")


@router.get("/api/internal/metrics")
def metrics_json(user: Current_User_Optional):
    _guard_internal(user)
    return collector.snapshot()


@router.get("/metrics", response_class=PlainTextResponse)
def metrics_prometheus(user: Current_User_Optional):
    _guard_internal(user)
    return collector.to_prometheus()
