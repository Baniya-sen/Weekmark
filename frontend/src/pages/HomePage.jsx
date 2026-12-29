import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import Layout from "../components/Layout";
import Dashboard from "../components/Dashboard";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";
import { useAuth } from "../authContext";

export default function HomePage() {
  const routes = useRoutes();
  const { me, checking, clearAuth, refreshMe } = useAuth();
  const location = useLocation();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(() =>
    location.state?.flash ? { text: location.state.flash, ok: true } : null
  );

  useEffect(() => {
    // If user just signed in or set password via SPA navigation, refresh session once if missing.
    if (!me && !checking && location.state?.flash) {
      refreshMe();
    }
  }, [me, checking, location.state, refreshMe]);

  async function handleSignOut() {
    setBusy(true);
    setStatus(null);
    try {
      await apiRequest(routes.api_logout, { method: "POST" });
      clearAuth();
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
      <Dashboard
        me={me}
        onSignOut={handleSignOut}
        busy={busy}
        status={status}
      />
    );
  }

  return (
    <Layout
      title="Timesheets"
      subtitle="Log your week and get it approved by your manager."
    >
      <a className="go" href={routes.page_signin}>
        Sign in
      </a>
      <a className="alt" href={routes.page_signup}>
        Set up your company
      </a>
      <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
        {status?.text || ""}
      </p>
    </Layout>
  );
}
