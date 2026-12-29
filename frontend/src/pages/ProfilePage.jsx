import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";
import { useAuth } from "../authContext";
import {
  ALLOWED_AVATAR_TYPES,
  MAX_AVATAR_BYTES,
  createAvatarPreview,
} from "../utils/image";

function initials(name, email) {
  const src = (name || email || "?").trim();
  const parts = src.split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  return src.slice(0, 2).toUpperCase();
}

function ProfileAvatar({ name, email, src }) {
  const [imgFailed, setImgFailed] = useState(false);

  useEffect(() => {
    setImgFailed(false);
  }, [src]);

  return (
    <div className="emp-avatar" aria-hidden="true">
      {src && !imgFailed ? (
        <img
          className="emp-avatar-img"
          src={src}
          alt={name || email}
          onError={() => setImgFailed(true)}
        />
      ) : (
        initials(name, email)
      )}
    </div>
  );
}

function formFromProfile(data) {
  return {
    label: data.label ?? "",
    about: data.about ?? "",
    interests: data.interests ?? "",
    marital_status: data.marital_status ?? "",
    physically_handicapped:
      data.physically_handicapped === true
        ? "yes"
        : data.physically_handicapped === false
        ? "no"
        : "",
    nationality: data.nationality ?? "",
  };
}

function toApiPayload(f) {
  return {
    label: f.label.trim() || null,
    about: f.about.trim() || null,
    interests: f.interests.trim() || null,
    marital_status: f.marital_status.trim() || null,
    physically_handicapped:
      f.physically_handicapped === "yes"
        ? true
        : f.physically_handicapped === "no"
        ? false
        : null,
    nationality: f.nationality.trim() || null,
  };
}

function diffPayload(current, baseline) {
  const cur = toApiPayload(current);
  const base = toApiPayload(baseline);
  const changed = {};
  for (const key of Object.keys(cur)) {
    if (cur[key] !== base[key]) changed[key] = cur[key];
  }
  return changed;
}

export default function ProfilePage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const { profile, loadProfile, updateProfileCache, clearAuth } = useAuth();

  const [loading, setLoading] = useState(!profile);
  const [menuOpen, setMenuOpen] = useState(false);
  const [signOutBusy, setSignOutBusy] = useState(false);

  const [avatarUrl, setAvatarUrl] = useState(profile?.avatar_url || "");
  const [avatarBusy, setAvatarBusy] = useState(false);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileMsg, setProfileMsg] = useState(null);
  const [initialForm, setInitialForm] = useState(() => formFromProfile(profile || {}));
  const [form, setForm] = useState(() => formFromProfile(profile || {}));

  const changedPayload = diffPayload(form, initialForm);
  const isDirty = Object.keys(changedPayload).length > 0;

  useEffect(() => {
    let active = true;
    if (profile) {
      const next = formFromProfile(profile);
      setInitialForm(next);
      setForm(next);
      setAvatarUrl(profile.avatar_url || "");
      setLoading(false);
      return;
    }

    loadProfile()
      .then((data) => {
        if (!active || !data) return;
        const next = formFromProfile(data);
        setInitialForm(next);
        setForm(next);
        setAvatarUrl(data.avatar_url || "");
      })
      .catch((err) => {
        if (!active) return;
        if (err.status === 401) {
          window.location.href = routes.page_signin;
          return;
        }
        setProfileMsg({ text: err.message || "Could not load profile.", ok: false });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [profile, loadProfile, routes.page_signin]);

  async function handleSignOut() {
    setSignOutBusy(true);
    try {
      await apiRequest(routes.api_logout, { method: "POST" });
      clearAuth();
      window.location.href = routes.page_signin;
    } catch (err) {
      setProfileMsg({ text: err.message || "Couldn’t sign you out.", ok: false });
      setSignOutBusy(false);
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
        setAvatarUrl(confirmed.avatar_url);
        updateProfileCache({ avatar_url: confirmed.avatar_url });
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
    if (!isDirty) {
      setProfileMsg({ text: "No changes to save.", ok: true });
      return;
    }
    setProfileBusy(true);
    setProfileMsg(null);
    try {
      const res = await apiRequest(routes.api_update_profile, {
        method: "PATCH",
        body: changedPayload,
      });
      if (res) {
        const next = formFromProfile(res);
        setInitialForm(next);
        setForm(next);
        updateProfileCache(res);
      }
      setProfileMsg({ text: res?.message || "Profile updated.", ok: true });
    } catch (err) {
      if (err.status === 401) {
        clearAuth();
        window.location.href = routes.page_signin;
        return;
      }
      setProfileMsg({ text: err.message || "Could not update profile.", ok: false });
    } finally {
      setProfileBusy(false);
    }
  }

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
            <button
              type="button"
              className="dash-tab"
              onClick={() => navigate(routes.page_home)}
            >
              ← Dashboard
            </button>
            <button type="button" className="dash-tab active">
              Profile
            </button>
          </nav>
        </div>

        {profile && (
          <div className="dash-user">
            <span className="dash-role">{profile.role}</span>
            <div className="dash-user-name">{profile.name || profile.email}</div>
            <div className="dash-user-meta">{profile.email}</div>
            <button className="dash-signout" onClick={handleSignOut} disabled={signOutBusy}>
              {signOutBusy ? "Signing out…" : "Sign out"}
            </button>
          </div>
        )}
      </aside>

      <main className="dash-main">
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

        {loading ? (
          <div className="card">
            <p className="empty-note">Loading profile…</p>
          </div>
        ) : (
          <>
            <div className="card" style={{ marginBottom: 24 }}>
              <h2>Profile photo</h2>
              <div className="emp-top" style={{ alignItems: "center", textAlign: "center" }}>
                <ProfileAvatar
                  name={profile?.name}
                  email={profile?.email}
                  src={avatarUrl}
                />
                <div>
                  <label
                    className="btn-sm"
                    style={{
                      display: "inline-block",
                      cursor: avatarBusy ? "not-allowed" : "pointer",
                    }}
                  >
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
                  <input id="prof-name" value={profile?.name || ""} disabled />
                </label>

                <label htmlFor="prof-email">
                  Email <small>(managed by admin)</small>
                  <input id="prof-email" value={profile?.email || ""} disabled />
                </label>

                <label htmlFor="prof-role">
                  Role <small>(managed by admin)</small>
                  <input
                    id="prof-role"
                    value={profile?.role || ""}
                    style={{ textTransform: "capitalize" }}
                    disabled
                  />
                </label>

                <label htmlFor="prof-label">
                  Label <small>(optional, e.g. PM, RM)</small>
                  <input
                    id="prof-label"
                    value={form.label}
                    onChange={(e) => setForm((f) => ({ ...f, label: e.target.value }))}
                    maxLength={100}
                    placeholder="PM"
                  />
                </label>

                <label htmlFor="prof-marital">
                  Marital status <small>(optional)</small>
                  <input
                    id="prof-marital"
                    value={form.marital_status}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, marital_status: e.target.value }))
                    }
                    maxLength={30}
                    placeholder="Single"
                  />
                </label>

                <label htmlFor="prof-handicapped">
                  Physically handicapped <small>(optional)</small>
                  <select
                    id="prof-handicapped"
                    value={form.physically_handicapped}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, physically_handicapped: e.target.value }))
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
                    value={form.nationality}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, nationality: e.target.value }))
                    }
                    maxLength={100}
                    placeholder="Indian"
                  />
                </label>

                <label htmlFor="prof-interests">
                  Interests &amp; hobbies <small>(optional)</small>
                  <input
                    id="prof-interests"
                    value={form.interests}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, interests: e.target.value }))
                    }
                    maxLength={500}
                    placeholder="Reading, hiking"
                  />
                </label>

                <label htmlFor="prof-about" style={{ gridColumn: "1 / -1" }}>
                  About <small>(optional)</small>
                  <input
                    id="prof-about"
                    value={form.about}
                    onChange={(e) => setForm((f) => ({ ...f, about: e.target.value }))}
                    maxLength={1000}
                    placeholder="Short bio about yourself"
                  />
                </label>
              </div>

              <div className="dash-actions">
                <span className="card-sub">
                  Name, email, role, phone, gender, and DOB can only be changed by an admin.
                </span>
                <button className="go" type="submit" disabled={profileBusy || !isDirty}>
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
