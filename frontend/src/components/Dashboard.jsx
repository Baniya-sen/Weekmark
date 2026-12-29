import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";
import { CACHE_KEYS, readCache, writeCache } from "../utils/cache";
import {
  ALLOWED_AVATAR_TYPES,
  MAX_AVATAR_BYTES,
  createAvatarPreview,
} from "../utils/image";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

function initials(name, email) {
  const src = (name || email || "?").trim();
  const parts = src.split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  return src.slice(0, 2).toUpperCase();
}

function EmpAvatar({ emp }) {
  const [imgFailed, setImgFailed] = useState(false);
  const src = emp.avatar_url || emp.image_url;

  useEffect(() => {
    setImgFailed(false);
  }, [src]);

  return (
    <div className="emp-avatar" aria-hidden="true">
      {src && !imgFailed ? (
        <img
          className="emp-avatar-img"
          src={src}
          alt={emp.name || emp.email}
          onError={() => setImgFailed(true)}
        />
      ) : (
        initials(emp.name, emp.email)
      )}
    </div>
  );
}

export default function Dashboard({ me, onSignOut, busy, status }) {
  const routes = useRoutes();
  const navigate = useNavigate();
  const isManager = me.role === "manager" || me.role === "admin";
  const isAdmin = me.role === "admin";

  const tabs = [
    { id: "timesheet", label: "Timesheets" },
    ...(isManager ? [{ id: "approvals", label: "Approvals" }] : []),
    ...(isAdmin ? [{ id: "employees", label: "Employees" }] : []),
    ...(isAdmin ? [{ id: "organization", label: "Organization" }] : []),
    { id: "profile", label: "Profile" },
  ];

  const [tab, setTab] = useState("timesheet");
  const [menuOpen, setMenuOpen] = useState(false);
  const [hours, setHours] = useState({ Mon: "8", Tue: "8", Wed: "8", Thu: "8", Fri: "8" });
  const [note, setNote] = useState("");

  // Employees state (admin only) — initialized from localStorage for instant render
  const [employees, setEmployees] = useState(() => readCache(CACHE_KEYS.employees) || []);
  const [employeesLoaded, setEmployeesLoaded] = useState(
    () => Array.isArray(readCache(CACHE_KEYS.employees))
  );
  const [employeesFetched, setEmployeesFetched] = useState(false);
  const [showAddForm, setShowAddForm] = useState(false);
  const [empMsg, setEmpMsg] = useState(null);
  const [inviteBusy, setInviteBusy] = useState(false);
  const [resendEmail, setResendEmail] = useState("");
  const [inviteForm, setInviteForm] = useState({
    name: "",
    email: "",
    role: "employee",
    phone_number: "",
    gender: "Male",
    dob: "",
    manager_id: "",
    label: "",
  });
  const [editingEmp, setEditingEmp] = useState(null);
  const [editBusy, setEditBusy] = useState(false);
  const [editForm, setEditForm] = useState({
    name: "",
    role: "employee",
    phone_number: "",
    gender: "Male",
    dob: "",
    manager_id: "",
    label: "",
  });

  // Organization state (admin only) — initialized from localStorage for instant render
  const [org, setOrg] = useState(() => readCache(CACHE_KEYS.org));
  const [orgLoaded, setOrgLoaded] = useState(() => readCache(CACHE_KEYS.org) !== null);
  const [orgFetched, setOrgFetched] = useState(false);
  const [orgErr, setOrgErr] = useState("");

  // Profile self-service state (all users)
  const [profileAvatarUrl, setProfileAvatarUrl] = useState(me.avatar_url || "");
  const [profileForm, setProfileForm] = useState({
    label: me.label || "",
    about: me.about || "",
    interests: me.interests || "",
    marital_status: me.marital_status || "",
    physically_handicapped:
      me.physically_handicapped === true
        ? "yes"
        : me.physically_handicapped === false
        ? "no"
        : "",
    nationality: me.nationality || "",
  });
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileMsg, setProfileMsg] = useState(null);

  // Keep localStorage cache synced when employees or org update
  useEffect(() => {
    if (isAdmin && employeesLoaded) writeCache(CACHE_KEYS.employees, employees);
  }, [isAdmin, employeesLoaded, employees]);

  useEffect(() => {
    if (isAdmin && org) writeCache(CACHE_KEYS.org, org);
  }, [isAdmin, org]);

  useEffect(() => {
    if (!isAdmin || tab !== "employees" || employeesFetched) return;
    let active = true;
    apiRequest(routes.api_list_employees)
      .then((list) => {
        if (active && Array.isArray(list)) {
          setEmployees(list);
          writeCache(CACHE_KEYS.employees, list);
        }
      })
      .catch((err) => {
        if (active) setEmpMsg({ text: err.message, ok: false });
      })
      .finally(() => {
        if (active) {
          setEmployeesLoaded(true);
          setEmployeesFetched(true);
        }
      });
    return () => {
      active = false;
    };
  }, [isAdmin, tab, employeesFetched, routes.api_list_employees]);

  useEffect(() => {
    if (!isAdmin || tab !== "organization" || orgFetched) return;
    let active = true;
    apiRequest(routes.api_get_org)
      .then((data) => {
        if (active && data) {
          setOrg(data);
          writeCache(CACHE_KEYS.org, data);
        }
      })
      .catch((err) => {
        if (active) setOrgErr(err.message);
      })
      .finally(() => {
        if (active) {
          setOrgLoaded(true);
          setOrgFetched(true);
        }
      });
    return () => {
      active = false;
    };
  }, [isAdmin, tab, orgFetched, routes.api_get_org]);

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
    setEmpMsg(null);
    try {
      const created = await apiRequest(routes.api_invite_employee, {
        method: "POST",
        body: {
          email: inviteForm.email.trim(),
          name: inviteForm.name.trim(),
          role: inviteForm.role,
          phone_number: inviteForm.phone_number.trim(),
          gender: inviteForm.gender,
          dob: inviteForm.dob || null,
          manager_id: inviteForm.manager_id ? Number(inviteForm.manager_id) : null,
          label: inviteForm.label.trim() || null,
        },
      });
      if (created && created.email) {
        setEmployees((prev) => [...prev, created]);
      } else {
        setEmployeesLoaded(false);
      }
      setInviteForm({
        name: "",
        email: "",
        role: "employee",
        phone_number: "",
        gender: "Male",
        dob: "",
        manager_id: "",
        label: "",
      });
      setShowAddForm(false);
      setEmpMsg({ text: `Invite sent to ${created.email}.`, ok: true });
    } catch (err) {
      setEmpMsg({ text: err.message, ok: false });
    } finally {
      setInviteBusy(false);
    }
  }

  async function handleResend(email) {
    setResendEmail(email);
    setEmpMsg(null);
    try {
      const res = await apiRequest(routes.api_request_code, {
        method: "POST",
        body: { email },
      });
      setEmpMsg({ text: res.message || `Verification email resent to ${email}.`, ok: true });
    } catch (err) {
      setEmpMsg({
        text: err.message || "Email already sent. Try again after some time.",
        ok: false,
      });
    } finally {
      setResendEmail("");
    }
  }

  function startEditEmployee(emp) {
    setShowAddForm(false);
    setEmpMsg(null);
    setEditingEmp(emp);
    setEditForm({
      name: emp.name || "",
      role: emp.role || "employee",
      phone_number: emp.phone_number || "",
      gender: emp.gender || "",
      dob: emp.dob || "",
      manager_id: emp.manager_id ? String(emp.manager_id) : "",
      label: emp.label || "",
    });
  }

  async function handleEditSave(e) {
    e.preventDefault();
    if (!editingEmp || !e.currentTarget.reportValidity()) return;

    setEditBusy(true);
    setEmpMsg(null);
    try {
      const url = routes.api_update_employee.replace("{emp_id}", String(editingEmp.emp_id));
      const payload = {
        name: editForm.name.trim(),
        role: editForm.role,
        ...(editForm.phone_number.trim() ? { phone_number: editForm.phone_number.trim() } : {}),
        ...(editForm.gender ? { gender: editForm.gender } : {}),
        dob: editForm.dob || null,
        manager_id: editForm.manager_id ? Number(editForm.manager_id) : null,
        label: editForm.label.trim() || null,
      };
      const updated = await apiRequest(url, { method: "PATCH", body: payload });
      setEmployees((prev) =>
        prev.map((item) => (item.emp_id === updated.emp_id ? updated : item))
      );
      setEditingEmp(null);
      setEmpMsg({ text: `Updated ${updated.name}.`, ok: true });
    } catch (err) {
      setEmpMsg({ text: err.message || "Could not update employee.", ok: false });
    } finally {
      setEditBusy(false);
    }
  }

  async function handleAvatarSelect(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    if (!ALLOWED_AVATAR_TYPES.includes(file.type)) {
      setProfileMsg({ text: "Please choose a JPEG, PNG, or WebP image.", ok: false });
      return;
    }
    if (file.size <= 0 || file.size > MAX_AVATAR_BYTES) {
      setProfileMsg({ text: "Image must be smaller than 5 MB.", ok: false });
      return;
    }

    setAvatarBusy(true);
    setProfileMsg(null);
    try {
      const previewBlob = await createAvatarPreview(file, 256);

      const uploadMeta = await apiRequest(routes.api_avatar_upload_url, {
        method: "POST",
        body: {
          content_type: file.type,
          size_bytes: file.size,
          preview_content_type: "image/webp",
          preview_size_bytes: previewBlob.size,
        },
      });

      const [origRes, prevRes] = await Promise.all([
        fetch(uploadMeta.original_upload_url, {
          method: "PUT",
          headers: { "Content-Type": file.type },
          body: file,
        }),
        fetch(uploadMeta.preview_upload_url, {
          method: "PUT",
          headers: { "Content-Type": "image/webp" },
          body: previewBlob,
        }),
      ]);

      if (!origRes.ok || !prevRes.ok) {
        throw new Error("Image upload failed. Please try again.");
      }

      const confirmed = await apiRequest(routes.api_avatar_confirm, {
        method: "POST",
        body: {
          original_key: uploadMeta.original_key,
          preview_key: uploadMeta.preview_key,
        },
      });

      if (confirmed?.avatar_url) {
        setProfileAvatarUrl(confirmed.avatar_url);
        setEmployees((prev) =>
          prev.map((emp) =>
            emp.emp_id === me.emp_id || emp.email === me.email
              ? { ...emp, avatar_url: confirmed.avatar_url }
              : emp
          )
        );
      }
      setProfileMsg({ text: "Profile photo updated.", ok: true });
    } catch (err) {
      setProfileMsg({ text: err.message || "Could not update photo.", ok: false });
    } finally {
      setAvatarBusy(false);
    }
  }

  async function handleProfileSave(e) {
    e.preventDefault();
    setProfileBusy(true);
    setProfileMsg(null);
    try {
      const payload = {
        label: profileForm.label.trim() || null,
        about: profileForm.about.trim() || null,
        interests: profileForm.interests.trim() || null,
        marital_status: profileForm.marital_status.trim() || null,
        physically_handicapped:
          profileForm.physically_handicapped === "yes"
            ? true
            : profileForm.physically_handicapped === "no"
            ? false
            : null,
        nationality: profileForm.nationality.trim() || null,
      };
      const res = await apiRequest(routes.api_update_profile, {
        method: "PATCH",
        body: payload,
      });
      if (res) {
        setProfileForm({
          label: res.label ?? "",
          about: res.about ?? "",
          interests: res.interests ?? "",
          marital_status: res.marital_status ?? "",
          physically_handicapped:
            res.physically_handicapped === true
              ? "yes"
              : res.physically_handicapped === false
              ? "no"
              : "",
          nationality: res.nationality ?? "",
        });
      }
      setProfileMsg({ text: res?.message || "Profile updated.", ok: true });
    } catch (err) {
      setProfileMsg({ text: err.message || "Could not update profile.", ok: false });
    } finally {
      setProfileBusy(false);
    }
  }

  const managers = employees.filter(
    (m) => (m.role === "manager" || m.role === "admin") && m.status !== "deleted"
  );
  const sortedEmployees = [...employees].sort(
    (a, b) => (a.status === "deleted" ? 1 : 0) - (b.status === "deleted" ? 1 : 0)
  );

  return (
    <div className="dash">
      <header className="mobile-bar">
        <div className="dash-brand">
          <span className="dash-dot" aria-hidden="true" />
          Weekmark
        </div>
        <button
          type="button"
          className="menu-btn"
          aria-label={menuOpen ? "Close menu" : "Open menu"}
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((o) => !o)}
        >
          {menuOpen ? "✕" : "☰"}
        </button>
      </header>

      {menuOpen && (
        <div
          className="drawer-backdrop"
          aria-hidden="true"
          onClick={() => setMenuOpen(false)}
        />
      )}

      <aside className={`dash-side${menuOpen ? " open" : ""}`}>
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
                  if (t.id === "profile") {
                    setMenuOpen(false);
                    navigate("/profile");
                    return;
                  }
                  setTab(t.id);
                  setNote("");
                  setEmpMsg(null);
                  setMenuOpen(false);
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

        {tab === "employees" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Employees</h1>
                <p className="sub">Manage people in your organization and pending invites.</p>
              </div>
              <button
                type="button"
                className="go btn-head"
                onClick={() => {
                  setShowAddForm((s) => !s);
                  setEmpMsg(null);
                }}
              >
                {showAddForm ? "Close" : "+ Add employee"}
              </button>
            </div>

            {empMsg?.text && (
              <p
                className={`msg${empMsg.ok ? " ok" : ""}`}
                style={{ marginTop: 0, marginBottom: 16 }}
                role="status"
                aria-live="polite"
              >
                {empMsg.text}
              </p>
            )}

            {showAddForm && (
              <form className="card" style={{ marginBottom: 24 }} onSubmit={handleInvite}>
                <h2>Add employee</h2>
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

                  <label htmlFor="emp-phone">
                    Phone number
                    <input
                      id="emp-phone"
                      type="tel"
                      value={inviteForm.phone_number}
                      onChange={(e) =>
                        setInviteForm((f) => ({ ...f, phone_number: e.target.value }))
                      }
                      required
                      minLength={12}
                      maxLength={20}
                      placeholder="+919876543210"
                    />
                  </label>

                  <label htmlFor="emp-gender">
                    Gender
                    <select
                      id="emp-gender"
                      value={inviteForm.gender}
                      onChange={(e) => setInviteForm((f) => ({ ...f, gender: e.target.value }))}
                      required
                    >
                      <option value="Male">Male</option>
                      <option value="Female">Female</option>
                      <option value="Any Others">Any Others</option>
                    </select>
                  </label>

                  <label htmlFor="emp-dob">
                    Date of birth <small>(optional)</small>
                    <input
                      id="emp-dob"
                      type="date"
                      value={inviteForm.dob}
                      onChange={(e) => setInviteForm((f) => ({ ...f, dob: e.target.value }))}
                    />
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
                    {inviteBusy ? "Sending…" : "Send invite"}
                  </button>
                </div>
              </form>
            )}

            {editingEmp && (
              <form className="card" style={{ marginBottom: 24 }} onSubmit={handleEditSave}>
                <h2>Edit {editingEmp.name}</h2>
                <div className="form-grid">
                  <label htmlFor="edit-emp-name">
                    Full name
                    <input
                      id="edit-emp-name"
                      value={editForm.name}
                      onChange={(e) => setEditForm((f) => ({ ...f, name: e.target.value }))}
                      required
                      maxLength={100}
                    />
                  </label>

                  <label htmlFor="edit-emp-role">
                    Role
                    <select
                      id="edit-emp-role"
                      value={editForm.role}
                      onChange={(e) => setEditForm((f) => ({ ...f, role: e.target.value }))}
                    >
                      <option value="employee">Employee</option>
                      <option value="manager">Manager</option>
                      <option value="admin">Admin</option>
                    </select>
                  </label>

                  <label htmlFor="edit-emp-phone">
                    Phone number
                    <input
                      id="edit-emp-phone"
                      type="tel"
                      value={editForm.phone_number}
                      onChange={(e) =>
                        setEditForm((f) => ({ ...f, phone_number: e.target.value }))
                      }
                      minLength={12}
                      maxLength={20}
                      placeholder="+919876543210"
                    />
                  </label>

                  <label htmlFor="edit-emp-gender">
                    Gender
                    <select
                      id="edit-emp-gender"
                      value={editForm.gender}
                      onChange={(e) => setEditForm((f) => ({ ...f, gender: e.target.value }))}
                    >
                      <option value="">Keep current</option>
                      <option value="Male">Male</option>
                      <option value="Female">Female</option>
                      <option value="Any Others">Any Others</option>
                    </select>
                  </label>

                  <label htmlFor="edit-emp-dob">
                    Date of birth <small>(optional)</small>
                    <input
                      id="edit-emp-dob"
                      type="date"
                      value={editForm.dob}
                      onChange={(e) => setEditForm((f) => ({ ...f, dob: e.target.value }))}
                    />
                  </label>

                  <label htmlFor="edit-emp-manager">
                    Manager <small>(optional)</small>
                    <select
                      id="edit-emp-manager"
                      value={editForm.manager_id}
                      onChange={(e) =>
                        setEditForm((f) => ({ ...f, manager_id: e.target.value }))
                      }
                    >
                      <option value="">None</option>
                      {managers
                        .filter((m) => m.emp_id !== editingEmp.emp_id)
                        .map((m) => (
                          <option key={m.emp_id} value={m.emp_id}>
                            {m.name} ({m.role})
                          </option>
                        ))}
                    </select>
                  </label>

                  <label htmlFor="edit-emp-label">
                    Label <small>(optional)</small>
                    <input
                      id="edit-emp-label"
                      value={editForm.label}
                      onChange={(e) => setEditForm((f) => ({ ...f, label: e.target.value }))}
                      maxLength={100}
                      placeholder="PM"
                    />
                  </label>
                </div>

                <div className="dash-actions">
                  <button
                    type="button"
                    className="btn-sm"
                    onClick={() => setEditingEmp(null)}
                  >
                    Cancel
                  </button>
                  <button className="go" type="submit" disabled={editBusy}>
                    {editBusy ? "Saving…" : "Save changes"}
                  </button>
                </div>
              </form>
            )}

            {!employeesLoaded ? (
              <div className="card">
                <p className="empty-note">Loading employees…</p>
              </div>
            ) : employees.length === 0 ? (
              <div className="card">
                <h2>No employees yet</h2>
                <p className="empty-note">Click “+ Add employee” above to invite your first teammate.</p>
              </div>
            ) : (
              <div className="emp-grid">
                {sortedEmployees.map((emp) => {
                  const isDeleted = emp.status === "deleted";
                  const isActive = emp.status === "active";
                  const isInvited = emp.status === "invited";

                  return (
                    <article
                      className={`emp-card${isDeleted ? " is-deleted" : ""}`}
                      key={emp.emp_id || emp.email}
                    >
                      <div>
                        <div className="emp-top">
                          <EmpAvatar emp={emp} />
                          <div>
                            <div className="emp-name">{emp.name}</div>
                            <div className="emp-email">{emp.email}</div>
                          </div>
                        </div>

                        <div className="emp-tags" style={{ marginTop: 14 }}>
                          <span className="pill-role">{emp.role}</span>
                          {emp.label && <span className="pill-muted">{emp.label}</span>}
                        </div>
                      </div>

                      <div className="emp-foot">
                        {isActive && <span className="pill-green">Active</span>}
                        {isDeleted && <span className="pill-muted">Not available</span>}
                        {isInvited && <span className="dash-role">Unverified</span>}
                        <div style={{ display: "flex", gap: 8, marginLeft: "auto" }}>
                          {!isDeleted && (
                            <button
                              type="button"
                              className="btn-sm"
                              onClick={() => startEditEmployee(emp)}
                            >
                              Edit
                            </button>
                          )}
                          {isInvited && (
                            <button
                              type="button"
                              className="btn-sm"
                              disabled={resendEmail === emp.email}
                              onClick={() => handleResend(emp.email)}
                            >
                              {resendEmail === emp.email ? "Sending…" : "Resend email"}
                            </button>
                          )}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </>
        )}

        {tab === "organization" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Organization</h1>
                <p className="sub">Company profile and workspace details.</p>
              </div>
            </div>

            {orgErr && (
              <p className="msg" style={{ marginTop: 0, marginBottom: 16 }} role="status">
                {orgErr}
              </p>
            )}

            {!orgLoaded ? (
              <div className="card">
                <p className="empty-note">Loading organization…</p>
              </div>
            ) : (
              <div className="dash-grid">
                <div className="card">
                  <div className="card-label">Organization</div>
                  <div className="card-val" style={{ fontSize: "1.4rem" }}>
                    {org?.name || me.org_name || "Your Organization"}
                  </div>
                  <div className="card-sub">
                    Domain: {org?.domain || me.email?.split("@")[1] || "—"}
                  </div>
                </div>
                <div className="card">
                  <div className="card-label">Registered email</div>
                  <div className="card-val" style={{ fontSize: "1.15rem", wordBreak: "break-word" }}>
                    {org?.registered_email || me.email}
                  </div>
                  <div className="card-sub">Primary organization contact</div>
                </div>
                <div className="card">
                  <div className="card-label">Industry</div>
                  <div className="card-val" style={{ fontSize: "1.4rem" }}>
                    {org?.industry || "Not set"}
                  </div>
                  <div className="card-sub">Workspace profile</div>
                </div>
              </div>
            )}
          </>
        )}

        {tab === "profile" && (
          <>
            <div className="dash-head">
              <div>
                <h1>Profile</h1>
                <p className="sub">Update your photo and personal details.</p>
              </div>
            </div>

            {profileMsg?.text && (
              <p
                className={`msg${profileMsg.ok ? " ok" : ""}`}
                style={{ marginTop: 0, marginBottom: 16 }}
                role="status"
                aria-live="polite"
              >
                {profileMsg.text}
              </p>
            )}

            <div className="card" style={{ marginBottom: 24 }}>
              <h2>Profile photo</h2>
              <div className="emp-top" style={{ alignItems: "center", textAlign: "center" }}>
                <EmpAvatar emp={{ ...me, avatar_url: profileAvatarUrl }} />
                <div>
                  <label className="btn-sm" style={{ display: "inline-block", cursor: avatarBusy ? "not-allowed" : "pointer" }}>
                    {avatarBusy ? "Uploading…" : "Upload photo"}
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      hidden
                      disabled={avatarBusy}
                      onChange={handleAvatarSelect}
                    />
                  </label>
                  <div className="card-sub" style={{ marginTop: 8 }}>
                    JPEG, PNG, or WebP up to 5 MB. A 256×256 WebP preview is created in your browser.
                  </div>
                </div>
              </div>
            </div>

            <form className="card" onSubmit={handleProfileSave}>
              <h2>Personal details</h2>
              <div className="form-grid">
                <label htmlFor="prof-name">
                  Full name <small>(managed by admin)</small>
                  <input id="prof-name" value={me.name || ""} disabled />
                </label>

                <label htmlFor="prof-email">
                  Email <small>(managed by admin)</small>
                  <input id="prof-email" value={me.email || ""} disabled />
                </label>

                <label htmlFor="prof-role">
                  Role <small>(managed by admin)</small>
                  <input
                    id="prof-role"
                    value={me.role || ""}
                    style={{ textTransform: "capitalize" }}
                    disabled
                  />
                </label>

                <label htmlFor="prof-label">
                  Label <small>(optional, e.g. PM, RM)</small>
                  <input
                    id="prof-label"
                    value={profileForm.label}
                    onChange={(e) =>
                      setProfileForm((f) => ({ ...f, label: e.target.value }))
                    }
                    maxLength={100}
                    placeholder="PM"
                  />
                </label>

                <label htmlFor="prof-marital">
                  Marital status <small>(optional)</small>
                  <input
                    id="prof-marital"
                    value={profileForm.marital_status}
                    onChange={(e) =>
                      setProfileForm((f) => ({ ...f, marital_status: e.target.value }))
                    }
                    maxLength={30}
                    placeholder="Single"
                  />
                </label>

                <label htmlFor="prof-handicapped">
                  Physically handicapped <small>(optional)</small>
                  <select
                    id="prof-handicapped"
                    value={profileForm.physically_handicapped}
                    onChange={(e) =>
                      setProfileForm((f) => ({
                        ...f,
                        physically_handicapped: e.target.value,
                      }))
                    }
                  >
                    <option value="">Not specified</option>
                    <option value="no">No</option>
                    <option value="yes">Yes</option>
                  </select>
                </label>

                <label htmlFor="prof-nationality">
                  Nationality <small>(optional)</small>
                  <input
                    id="prof-nationality"
                    value={profileForm.nationality}
                    onChange={(e) =>
                      setProfileForm((f) => ({ ...f, nationality: e.target.value }))
                    }
                    maxLength={100}
                    placeholder="Indian"
                  />
                </label>

                <label htmlFor="prof-interests">
                  Interests &amp; hobbies <small>(optional)</small>
                  <input
                    id="prof-interests"
                    value={profileForm.interests}
                    onChange={(e) =>
                      setProfileForm((f) => ({ ...f, interests: e.target.value }))
                    }
                    maxLength={500}
                    placeholder="Reading, hiking"
                  />
                </label>

                <label htmlFor="prof-about" style={{ gridColumn: "1 / -1" }}>
                  About <small>(optional)</small>
                  <input
                    id="prof-about"
                    value={profileForm.about}
                    onChange={(e) =>
                      setProfileForm((f) => ({ ...f, about: e.target.value }))
                    }
                    maxLength={1000}
                    placeholder="Short bio about yourself"
                  />
                </label>
              </div>

              <div className="dash-actions">
                <span className="card-sub">
                  Name, email, role, phone, gender, and DOB can only be changed by an admin.
                </span>
                <button className="go" type="submit" disabled={profileBusy}>
                  {profileBusy ? "Saving…" : "Save profile"}
                </button>
              </div>
            </form>
          </>
        )}
      </main>
    </div>
  );
}
