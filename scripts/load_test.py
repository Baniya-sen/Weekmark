"""Simulate realistic Weekmark traffic for watching the 4 Golden Signals at /internal/metrics.

When --email and --password are supplied, workers are split into a realistic mix:
  - ~65% real authenticated users (Redis + Neon Postgres)
  - ~20% anonymous / unauthenticated browsers (200 + expected 401/404)
  - ~15% automated bots (invalid logins triggering 429 rate limits, scraper probes)

Usage:
    python scripts/load_test.py --profile normal --duration 30 --email admin@co.com --password secret
    python scripts/load_test.py --profile sale   --duration 30 --email admin@co.com --password secret
    python scripts/load_test.py --profile peak   --duration 30 --email admin@co.com --password secret
    python scripts/load_test.py --profile bots   --duration 20
"""

from __future__ import annotations

import argparse
import math
import random
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx

PROFILES = {
    "normal": {
        "workers": 6,
        "min_sleep": 0.25,
        "max_sleep": 0.85,
        "desc": "Steady everyday users + light noise",
    },
    "sale": {
        "workers": 18,
        "min_sleep": 0.05,
        "max_sleep": 0.20,
        "desc": "Flash-sale / announcement surge",
    },
    "peak": {
        "workers": 36,
        "min_sleep": 0.0,
        "max_sleep": 0.04,
        "desc": "Extreme peak stress test",
    },
    "bots": {
        "workers": 15,
        "min_sleep": 0.0,
        "max_sleep": 0.08,
        "desc": "Automated brute-force & scraper bots (tests 429 rate limits)",
    },
}

PUBLIC_ACTIONS = [
    ("GET", "/app-config", None),
    ("GET", "/signin", None),
    ("GET", "/signup", None),
    ("GET", "/account/me", None),  # 401 when unauthenticated
    ("GET", "/nonexistent-check", None),  # occasional 404
]

AUTH_ACTIONS = [
    ("GET", "/account/me", None),
    ("GET", "/account/me", None),
    ("GET", "/account/me", None),
    ("GET", "/account/profile", None),
    ("GET", "/list-employees", None),
    ("GET", "/organization", None),
    ("GET", "/app-config", None),
]

BOT_ACTIONS = [
    ("POST", "/auth/login", lambda: {"email": f"bot{random.randint(1, 5)}@probe.com", "password": "wrongpassword123"}),
    ("GET", "/account/me", None),
    ("GET", "/list-employees", None),
    ("GET", "/organization", None),
    ("GET", "/wp-admin", None),
    ("GET", "/.env", None),
]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo, hi = math.floor(rank), math.ceil(rank)
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (rank - lo)


def _assign_role(idx: int, total: int, profile_name: str, has_creds: bool) -> str:
    if profile_name == "bots":
        return "bot"
    if not has_creds:
        return "bot" if idx % 4 == 0 else "anon"
    # ~65% real logged-in users, ~20% anonymous/4xx browsers, ~15% bots
    bucket = (idx + 0.5) / total
    if bucket < 0.65:
        return "auth"
    if bucket < 0.85:
        return "anon"
    return "bot"


def run_load_test(
    base_url: str,
    profile_name: str,
    duration_sec: int,
    email: str | None = None,
    password: str | None = None,
) -> None:
    cfg = PROFILES[profile_name]
    has_creds = bool(email and password)
    roles = [_assign_role(i, cfg["workers"], profile_name, has_creds) for i in range(cfg["workers"])]
    role_counts = Counter(roles)

    deadline = time.time() + duration_sec
    lock = threading.Lock()
    latencies: list[float] = []
    statuses: Counter[str] = Counter()

    print(
        f"Running '{profile_name}' ({cfg['desc']}) against {base_url} for {duration_sec}s "
        f"— mix: {dict(role_counts)}"
    )
    print("Watch live at: " + base_url.rstrip("/") + "/internal/metrics\n")

    def worker(role: str) -> None:
        with httpx.Client(base_url=base_url, timeout=10.0, follow_redirects=False) as client:
            if role == "auth":
                try:
                    r = client.post("/auth/login", json={"email": email, "password": password})
                    if r.status_code != 200:
                        role = "anon"
                except httpx.HTTPError:
                    role = "anon"

            actions = (
                AUTH_ACTIONS
                if role == "auth"
                else (BOT_ACTIONS if role == "bot" else PUBLIC_ACTIONS)
            )
            while time.time() < deadline:
                method, path, body = random.choice(actions)
                payload = body() if callable(body) else body
                t0 = time.perf_counter()
                try:
                    resp = client.request(method, path, json=payload)
                    code = str(resp.status_code)
                except httpx.HTTPError:
                    code = "ERR"
                elapsed_ms = (time.perf_counter() - t0) * 1000.0

                with lock:
                    latencies.append(elapsed_ms)
                    statuses[code] += 1

                delay = random.uniform(cfg["min_sleep"], cfg["max_sleep"])
                if delay > 0:
                    time.sleep(delay)

    started = time.time()
    with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
        futs = [pool.submit(worker, r) for r in roles]
        for f in futs:
            f.result()

    total_time = max(0.001, time.time() - started)
    total_req = len(latencies)
    latencies.sort()

    print(f"Done in {total_time:.1f}s")
    print(f"  Requests: {total_req} ({total_req / total_time:.1f} req/s)")
    print(
        f"  Latency:  p50={_percentile(latencies, 50):.1f}ms  "
        f"p95={_percentile(latencies, 95):.1f}ms  "
        f"p99={_percentile(latencies, 99):.1f}ms"
    )
    print(f"  Statuses: {dict(sorted(statuses.items()))}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Weekmark mixed traffic simulator")
    parser.add_argument("--profile", choices=tuple(PROFILES.keys()), default="normal")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--email", default=None)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()
    run_load_test(args.url, args.profile, args.duration, args.email, args.password)


if __name__ == "__main__":
    main()
