import { useState } from "react";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

export default function Dashboard({ me, onSignOut, busy, status }) {
  const isManager = me.role === "manager" || me.role === "admin";
  const isAdmin = me.role === "admin";

  const tabs = [
    { id: "timesheet", label: "My week" },
    ...(isManager ? [{ id: "approvals", label: "Approvals" }] : []),
    ...(isAdmin ? [{ id: "team", label: "Team" }] : []),
  ];

  const [tab, setTab] = useState("timesheet");
  const [hours, setHours] = useState({ Mon: "8", Tue: "8", Wed: "8", Thu: "8", Fri: "8" });
  const [note, setNote] = useState("");

  const totalHours = DAYS.reduce((sum, d) => {
    const val = parseFloat(hours[d]);
    return sum + (Number.isFinite(val) && val > 0 ? val : 0);
  }, 0);

  function handleHourChange(day, val) {
    setHours((prev) => ({ ...prev, [day]: val }));
  }

  function handleDraftSave(e) {
    e.preventDefault();
    setNote("Timesheet API isn’t connected yet — your backend endpoint will save this week.");
  }

  return (
    <div className="dash">
      <aside className="dash-side">
        <div>
          <div className="dash-brand">
            <span className="dash-dot" aria-hidden="true" />
            Weekmark
          </div>

          <nav className="dash-nav" aria-label="Dashboard">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                className={`dash-tab${tab === t.id ? " active" : ""}`}
                onClick={() => {
                  setTab(t.id);
                  setNote("");
                }}
              >
                {t.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="dash-user">
          <span className="dash-role">{me.role}</span>
          <div className="dash-user-name">{me.name || me.email}</div>
          <div className="dash-user-meta">{me.email}</div>
          <button className="dash-signout" onClick={onSignOut} disabled={busy}>
            {busy ? "Signing out…" : "Sign out"}
          </button>
          {status?.text && (
            <p className={`msg${status.ok ? " ok" : ""}`} role="status" aria-live="polite">
              {status.text}
            </p>
          )}
        </div>
      </aside>

      <main className="dash-main">
        {tab === "timesheet" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Hello, {me.name || me.email}</h1>
                <p className="sub">Log your hours for this week and submit for approval.</p>
              </div>
              <span className="pill-ok">Draft</span>
            </div>

            <div className="dash-grid">
              <div className="card">
                <div className="card-label">Logged this week</div>
                <div className="card-val">{totalHours.toFixed(1)} hrs</div>
                <div className="card-sub">Mon – Fri</div>
              </div>
              <div className="card">
                <div className="card-label">Role</div>
                <div className="card-val" style={{ textTransform: "capitalize" }}>
                  {me.role}
                </div>
                <div className="card-sub">{me.email}</div>
              </div>
              <div className="card">
                <div className="card-label">Approval status</div>
                <div className="card-val">Draft</div>
                <div className="card-sub">Not submitted yet</div>
              </div>
            </div>

            <form className="card" onSubmit={handleDraftSave}>
              <h2>This week’s hours</h2>
              <div className="week-table">
                {DAYS.map((day) => (
                  <div className="week-cell" key={day}>
                    <div className="week-cell-day">{day}</div>
                    <input
                      className="week-cell-input"
                      type="number"
                      min="0"
                      max="24"
                      step="0.5"
                      aria-label={`${day} hours`}
                      value={hours[day]}
                      onChange={(e) => handleHourChange(day, e.target.value)}
                    />
                  </div>
                ))}
              </div>
              <div className="dash-actions">
                <span className="card-sub">Total: {totalHours.toFixed(1)} hrs</span>
                <button className="go" type="submit">
                  Submit week
                </button>
              </div>
              {note && (
                <p className="msg ok" role="status" aria-live="polite">
                  {note}
                </p>
              )}
            </form>
          </>
        )}

        {tab === "approvals" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Approvals</h1>
                <p className="sub">Review and sign off on submitted team timesheets.</p>
              </div>
            </div>
            <div className="card">
              <h2>Pending timesheets</h2>
              <p className="empty-note">
                No pending submissions yet. Once your timesheet endpoints are ready, submitted
                weeks from your direct reports will appear here for approval.
              </p>
            </div>
          </>
        )}

        {tab === "team" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Team</h1>
                <p className="sub">Manage employees, managers, and pending invites.</p>
              </div>
            </div>
            <div className="card">
              <h2>Organization members</h2>
              <p className="empty-note">
                Signed in as <strong>{me.email}</strong> ({me.role}). Once you add employee
                list and invite routes in <code>employees/router.py</code>, you’ll be able to
                invite teammates and assign managers right here.
              </p>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
