import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

export default function Dashboard({ me, onSignOut, busy, status }) {
  const routes = useRoutes();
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

  // Team state (admin only)
  const [team, setTeam] = useState([]);
  const [teamLoaded, setTeamLoaded] = useState(false);
  const [teamMsg, setTeamMsg] = useState(null);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [resendEmail, setResendEmail] = useState("");
  const [inviteForm, setInviteForm] = useState({
    name: "",
    email: "",
    role: "employee",
    manager_id: "",
    label: "",
  });

  useEffect(() => {
    if (!isAdmin || tab !== "team" || teamLoaded) return;
    let active = true;
    apiRequest(routes.api_list_employees)
      .then((list) => {
        if (active && Array.isArray(list)) setTeam(list);
      })
      .catch(() => {
        // Backend endpoint not built yet; keep empty list silently
      })
      .finally(() => {
        if (active) setTeamLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [isAdmin, tab, teamLoaded, routes.api_list_employees]);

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

  async function handleInvite(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    setInviteBusy(true);
    setTeamMsg(null);
    try {
      const created = await apiRequest(routes.api_invite_employee, {
        method: "POST",
        body: {
          email: inviteForm.email.trim(),
          name: inviteForm.name.trim(),
          role: inviteForm.role,
          manager_id: inviteForm.manager_id ? Number(inviteForm.manager_id) : null,
          label: inviteForm.label.trim() || null,
        },
      });
      if (created && created.email) {
        setTeam((prev) => [...prev, created]);
      } else {
        setTeamLoaded(false);
      }
      setInviteForm({ name: "", email: "", role: "employee", manager_id: "", label: "" });
      setTeamMsg({ text: "Invite queued! They’ll receive an email to set their password.", ok: true });
    } catch (err) {
      setTeamMsg({ text: err.message, ok: false });
    } finally {
      setInviteBusy(false);
    }
  }

  async function handleResend(email) {
    setResendEmail(email);
    setTeamMsg(null);
    try {
      const res = await apiRequest(routes.api_request_code, {
        method: "POST",
        body: { email },
      });
      setTeamMsg({ text: res.message || `Resent invite to ${email}.`, ok: true });
    } catch (err) {
      setTeamMsg({ text: err.message, ok: false });
    } finally {
      setResendEmail("");
    }
  }

  const managers = team.filter((m) => m.role === "manager" || m.role === "admin");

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
                  setTeamMsg(null);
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
                <p className="sub">Invite teammates and manage pending invitations.</p>
              </div>
            </div>

            <form className="card" style={{ marginBottom: 24 }} onSubmit={handleInvite}>
              <h2>Invite employee</h2>
              <div className="form-grid">
                <label htmlFor="emp-name">
                  Full name
                  <input
                    id="emp-name"
                    value={inviteForm.name}
                    onChange={(e) => setInviteForm((f) => ({ ...f, name: e.target.value }))}
                    required
                    maxLength={100}
                    placeholder="Alex Rivera"
                  />
                </label>

                <label htmlFor="emp-email">
                  Email
                  <input
                    id="emp-email"
                    type="email"
                    value={inviteForm.email}
                    onChange={(e) => setInviteForm((f) => ({ ...f, email: e.target.value }))}
                    required
                    maxLength={100}
                    placeholder="alex@company.com"
                  />
                </label>

                <label htmlFor="emp-role">
                  Role
                  <select
                    id="emp-role"
                    value={inviteForm.role}
                    onChange={(e) => setInviteForm((f) => ({ ...f, role: e.target.value }))}
                  >
                    <option value="employee">Employee</option>
                    <option value="manager">Manager</option>
                    <option value="admin">Admin</option>
                  </select>
                </label>

                <label htmlFor="emp-manager">
                  Manager <small>(optional)</small>
                  <select
                    id="emp-manager"
                    value={inviteForm.manager_id}
                    onChange={(e) => setInviteForm((f) => ({ ...f, manager_id: e.target.value }))}
                  >
                    <option value="">None</option>
                    {managers.map((m) => (
                      <option key={m.emp_id} value={m.emp_id}>
                        {m.name} ({m.role})
                      </option>
                    ))}
                  </select>
                </label>

                <label htmlFor="emp-label">
                  Label <small>(optional, e.g. PM, RM)</small>
                  <input
                    id="emp-label"
                    value={inviteForm.label}
                    onChange={(e) => setInviteForm((f) => ({ ...f, label: e.target.value }))}
                    maxLength={100}
                    placeholder="PM"
                  />
                </label>
              </div>

              <div className="dash-actions">
                <span className="card-sub">They’ll set their own password via email.</span>
                <button className="go" type="submit" disabled={inviteBusy}>
                  {inviteBusy ? "Inviting…" : "Send invite"}
                </button>
              </div>

              {teamMsg?.text && (
                <p className={`msg${teamMsg.ok ? " ok" : ""}`} role="status" aria-live="polite">
                  {teamMsg.text}
                </p>
              )}
            </form>

            <div className="card">
              <h2>Organization members</h2>
              {team.length === 0 ? (
                <p className="empty-note">
                  No members loaded yet. Once <code>GET {routes.api_list_employees}</code> is wired,
                  your team will appear here.
                </p>
              ) : (
                <div className="team-list">
                  {team.map((emp) => (
                    <div className="team-row" key={emp.emp_id || emp.email}>
                      <div className="team-info">
                        <span className="team-name">
                          {emp.name}
                          {emp.label ? ` · ${emp.label}` : ""}
                        </span>
                        <span className="team-meta">
                          {emp.email} · {emp.role}
                        </span>
                      </div>
                      <div className="team-right">
                        <span className="dash-role">{emp.status}</span>
                        {emp.status === "invited" && (
                          <button
                            type="button"
                            className="btn-sm"
                            disabled={resendEmail === emp.email}
                            onClick={() => handleResend(emp.email)}
                          >
                            {resendEmail === emp.email ? "Sending…" : "Resend invite"}
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
