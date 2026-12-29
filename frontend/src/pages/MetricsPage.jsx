import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

const POLL_MS = 2000;
const LATENCY_GOAL_MS = 300;

function formatUptime(sec) {
  if (!sec || sec < 60) return `${sec || 0}s`;
  const m = Math.floor(sec / 60);
  if (m < 60) return `${m}m ${sec % 60}s`;
  const h = Math.floor(m / 60);
  return `${h}h ${m % 60}m`;
}

function LatencyChart({ history }) {
  const w = 420;
  const h = 128;
  const pad = 10;
  const maxVal = Math.max(
    LATENCY_GOAL_MS * 1.25,
    ...history.map((d) => Math.max(d.p95_ms || 0, d.p50_ms || 0))
  );
  const xStep = history.length > 1 ? (w - pad * 2) / (history.length - 1) : 0;
  const yFor = (v) => h - pad - ((v || 0) / maxVal) * (h - pad * 2);

  const p95Pts = history.map((d, i) => `${pad + i * xStep},${yFor(d.p95_ms)}`).join(" ");
  const p50Pts = history.map((d, i) => `${pad + i * xStep},${yFor(d.p50_ms)}`).join(" ");
  const goalY = yFor(LATENCY_GOAL_MS);

  return (
    <svg className="m-chart" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-label="Latency chart">
      <line x1={pad} y1={goalY} x2={w - pad} y2={goalY} className="m-goal-line" />
      <text x={w - pad} y={Math.max(12, goalY - 4)} textAnchor="end" className="m-axis-label">
        goal {LATENCY_GOAL_MS}ms
      </text>
      <polyline points={p50Pts} className="m-line-green" />
      <polyline points={p95Pts} className="m-line-orange" />
    </svg>
  );
}

function TrafficChart({ history }) {
  const w = 420;
  const h = 128;
  const pad = 10;
  const maxVal = Math.max(5, ...history.map((d) => d.rps || 0));
  const xStep = history.length > 1 ? (w - pad * 2) / (history.length - 1) : 0;
  const yFor = (v) => h - pad - ((v || 0) / maxVal) * (h - pad * 2);

  const linePts = history.map((d, i) => `${pad + i * xStep},${yFor(d.rps)}`).join(" ");
  const areaPts = `${pad},${h - pad} ${linePts} ${pad + (history.length - 1) * xStep},${h - pad}`;

  return (
    <svg className="m-chart" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-label="Traffic chart">
      <text x={w - pad} y={14} textAnchor="end" className="m-axis-label">
        peak {maxVal} /s
      </text>
      <polygon points={areaPts} className="m-area-blue" />
      <polyline points={linePts} className="m-line-blue" />
    </svg>
  );
}

function ErrorsChart({ history }) {
  const w = 420;
  const h = 128;
  const pad = 10;
  const maxVal = Math.max(
    1,
    ...history.map((d) => (d.errors_5xx || 0) + (d.errors_4xx || 0))
  );
  const slot = history.length ? (w - pad * 2) / history.length : 1;
  const barW = Math.max(2, slot - 2);

  return (
    <svg className="m-chart" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" aria-label="Errors chart">
      <line x1={pad} y1={h - pad} x2={w - pad} y2={h - pad} className="m-base-line" />
      {history.map((d, i) => {
        const h5 = ((d.errors_5xx || 0) / maxVal) * (h - pad * 2);
        const h4 = ((d.errors_4xx || 0) / maxVal) * (h - pad * 2);
        const x = pad + i * slot;
        return (
          <g key={d.ts}>
            {h4 > 0 && (
              <rect x={x} y={h - pad - h4} width={barW} height={h4} rx="1" className="m-bar-amber" />
            )}
            {h5 > 0 && (
              <rect x={x} y={h - pad - h4 - h5} width={barW} height={h5} rx="1" className="m-bar-red" />
            )}
          </g>
        );
      })}
    </svg>
  );
}

function MeterBar({ label, valueText, pct }) {
  const clamped = Math.max(0, Math.min(100, pct || 0));
  const tone = clamped >= 85 ? "red" : clamped >= 60 ? "amber" : "green";
  return (
    <div className="m-meter">
      <div className="m-meter-top">
        <span>{label}</span>
        <strong>{valueText}</strong>
      </div>
      <div className="m-meter-track">
        <div className={`m-meter-fill ${tone}`} style={{ width: `${clamped}%` }} />
      </div>
    </div>
  );
}

export default function MetricsPage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    let active = true;
    let timer;

    async function poll() {
      try {
        const snap = await apiRequest("/api/internal/metrics");
        if (active) {
          setData(snap);
          setErr("");
        }
      } catch (e) {
        if (active) setErr(e.message || "Could not load metrics.");
      }
      if (active && !paused) {
        timer = setTimeout(poll, POLL_MS);
      }
    }

    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [paused]);

  const statusTone =
    data?.status === "critical" ? "red" : data?.status === "degraded" ? "amber" : "green";
  const statusLabel =
    data?.status === "critical" ? "Critical" : data?.status === "degraded" ? "Watch" : "Healthy";

  const pool = data?.db_pool || { size: 0, capacity: 0, checked_out: 0, overflow: 0, max_overflow: 0, utilization_pct: 0 };
  const inFlightPct = data ? Math.min(100, (data.in_flight / 20) * 100) : 0;
  const overflowPct =
    pool.max_overflow > 0 ? Math.min(100, (pool.overflow / pool.max_overflow) * 100) : 0;

  return (
    <div className="m-shell">
      <header className="m-top">
        <div className="m-title-wrap">
          <div className="dash-brand" style={{ marginBottom: 4 }}>
            <span className="dash-dot" aria-hidden="true" />
            Weekmark Ops
          </div>
          <h1>System Metrics</h1>
          <p className="sub">
            {data ? data.summary : "Connecting to live metrics…"}
          </p>
        </div>

        <div className="m-controls">
          {data && (
            <span className={`m-pill ${statusTone}`}>
              <span className={`m-dot ${statusTone}`} />
              {statusLabel}
            </span>
          )}
          <span className="m-meta">
            {data ? `Uptime ${formatUptime(data.uptime_sec)} · ${data.window_sec}s window` : "Polling…"}
          </span>
          <button
            type="button"
            className="btn-sm"
            onClick={() => setPaused((p) => !p)}
          >
            {paused ? "▶ Resume" : "⏸ Pause"}
          </button>
          <button
            type="button"
            className="btn-sm"
            onClick={() => navigate(routes.page_home)}
          >
            ← App
          </button>
        </div>
      </header>

      {err && (
        <p className="msg" style={{ marginTop: 0, marginBottom: 16 }} role="status">
          {err}
        </p>
      )}

      {data && (
        <>
          <section className="m-grid">
            <article className="m-card">
              <div className="m-card-head">
                <div>
                  <h2>Latency</h2>
                  <p className="m-hint">How long users wait for a response (95% finish under p95).</p>
                </div>
                <div className="m-hero">
                  {data.latency_ms.p95.toFixed(1)}
                  <span>ms p95</span>
                </div>
              </div>
              <LatencyChart history={data.history} />
              <div className="m-legend">
                <span><i className="sw green" /> p50: {data.latency_ms.p50.toFixed(1)} ms</span>
                <span><i className="sw orange" /> p95: {data.latency_ms.p95.toFixed(1)} ms</span>
                <span>p99: {data.latency_ms.p99.toFixed(1)} ms</span>
              </div>
            </article>

            <article className="m-card">
              <div className="m-card-head">
                <div>
                  <h2>Traffic</h2>
                  <p className="m-hint">How many requests hit Weekmark every second.</p>
                </div>
                <div className="m-hero">
                  {data.traffic_rps.toFixed(1)}
                  <span>req/s</span>
                </div>
              </div>
              <TrafficChart history={data.history} />
              <div className="m-legend">
                <span>Last {data.window_sec}s: {data.requests_in_window} req</span>
                <span>Total since boot: {data.total_requests}</span>
              </div>
            </article>

            <article className="m-card">
              <div className="m-card-head">
                <div>
                  <h2>Errors</h2>
                  <p className="m-hint">Red = server bugs (5xx). Amber = user/auth rejections (4xx).</p>
                </div>
                <div className="m-hero">
                  {data.errors.rate_5xx_pct.toFixed(1)}
                  <span>% 5xx</span>
                </div>
              </div>
              <ErrorsChart history={data.history} />
              <div className="m-legend">
                <span><i className="sw red" /> 5xx: {data.errors.count_5xx}</span>
                <span><i className="sw amber" /> 4xx: {data.errors.count_4xx} ({data.errors.rate_4xx_pct}%)</span>
              </div>
            </article>

            <article className="m-card">
              <div className="m-card-head">
                <div>
                  <h2>Saturation</h2>
                  <p className="m-hint">How full the database pool and active server slots are.</p>
                </div>
                <div className="m-hero">
                  {pool.utilization_pct.toFixed(0)}
                  <span>% pool</span>
                </div>
              </div>
              <div className="m-meters">
                <MeterBar
                  label="DB Pool Connections"
                  valueText={pool.size > 0 ? `${pool.checked_out} / ${pool.capacity}` : "SQLite / No pool"}
                  pct={pool.utilization_pct}
                />
                <MeterBar
                  label="DB Pool Overflow"
                  valueText={pool.max_overflow > 0 ? `${pool.overflow} / ${pool.max_overflow}` : "0"}
                  pct={overflowPct}
                />
                <MeterBar
                  label="In-Flight HTTP Requests"
                  valueText={`${data.in_flight} active`}
                  pct={inFlightPct}
                />
              </div>
            </article>
          </section>

          <section className="m-card" style={{ marginTop: 20 }}>
            <div className="m-card-head" style={{ marginBottom: 14 }}>
              <div>
                <h2>Endpoints (slowest first)</h2>
                <p className="m-hint">Shows which exact route is slow or throwing errors.</p>
              </div>
            </div>

            {data.routes.length === 0 ? (
              <p className="empty-note">No requests recorded in the last {data.window_sec}s yet. Use the app or run a load test to see live numbers.</p>
            ) : (
              <div className="m-table-wrap">
                <table className="m-table">
                  <thead>
                    <tr>
                      <th>Health</th>
                      <th>Endpoint</th>
                      <th>Req</th>
                      <th>p50</th>
                      <th>p95</th>
                      <th>p99</th>
                      <th>4xx</th>
                      <th>5xx</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.routes.map((r) => {
                      const tone =
                        r.errors_5xx > 0 || r.p95_ms >= 1000
                          ? "red"
                          : r.p95_ms >= LATENCY_GOAL_MS
                          ? "amber"
                          : "green";
                      return (
                        <tr key={r.path}>
                          <td><span className={`m-dot ${tone}`} /></td>
                          <td className="m-path">{r.path}</td>
                          <td>{r.count}</td>
                          <td>{r.p50_ms.toFixed(1)} ms</td>
                          <td>{r.p95_ms.toFixed(1)} ms</td>
                          <td>{r.p99_ms.toFixed(1)} ms</td>
                          <td>{r.errors_4xx}</td>
                          <td>{r.errors_5xx}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
