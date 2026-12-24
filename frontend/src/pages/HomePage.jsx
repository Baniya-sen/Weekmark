import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

export default function HomePage() {
  const routes = useRoutes();
  const location = useLocation();
  const [me, setMe] = useState(null);
  const [checking, setChecking] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(() =>
    location.state?.flash ? { text: location.state.flash, ok: true } : null
  );

  useEffect(() => {
    let active = true;
    apiRequest(routes.api_me)
      .then((data) => {
        if (active) setMe(data);
      })
      .catch(() => {
        if (active) setMe(null);
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSignOut() {
    setBusy(true);
    setStatus(null);
    try {
      await apiRequest(routes.api_logout, { method: "POST" });
      setMe(null);
      setStatus({ text: "You’re signed out.", ok: true });
    } catch (err) {
      setStatus({ text: err.message || "Couldn’t sign you out. Try again.", ok: false });
    } finally {
      setBusy(false);
    }
  }

  if (checking) {
    return (
      <Layout title="Timesheets" subtitle="Checking your session…">
        <p className="msg ok" role="status" aria-live="polite" />
      </Layout>
    );
  }

  if (me) {
    return (
      <Layout
        title={`Hello, ${me.name || me.email}`}
        subtitle={`${me.email} (${me.role})`}
      >
        <button className="go" onClick={handleSignOut} disabled={busy}>
          {busy ? "Signing out…" : "Sign out"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </Layout>
    );
  }

  return (
    <Layout
      title="Timesheets"
      subtitle="Log your week and get it approved by your manager."
    >
      <Link className="go" to={routes.page_signin}>
        Sign in
      </Link>
      <Link className="alt" to={routes.page_signup}>
        Set up your company
      </Link>
      <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
        {status?.text || ""}
      </p>
    </Layout>
  );
}
