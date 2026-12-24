import { useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import Layout from "../components/Layout";
import PasswordField from "../components/PasswordField";
import { apiRequest, safeRedirectPath } from "../api/client";
import { useRoutes } from "../routesContext";

export default function SignInPage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(() =>
    location.state?.flash ? { text: location.state.flash, ok: true } : null
  );

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    setBusy(true);
    setStatus(null);
    try {
      const res = await apiRequest(routes.api_login, {
        method: "POST",
        body: { email: email.trim(), password },
      });
      setPassword("");
      const next = safeRedirectPath(res.next || searchParams.get("next"), routes.page_home);
      navigate(next, { replace: true, state: { flash: "You’re signed in." } });
    } catch (err) {
      setStatus({ text: err.message, ok: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout
      title="Sign in"
      subtitle="Welcome back."
      links={[
        [routes.page_home, "Home"],
        [routes.page_first_sign_in, "First time signing in?"],
        [routes.page_signup, "Set up a company"],
      ]}
    >
      <form onSubmit={handleSubmit}>
        <label htmlFor="email">
          Email
          <input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            maxLength={100}
            autoComplete="username"
          />
        </label>

        <PasswordField
          id="password"
          label="Password"
          value={password}
          onChange={setPassword}
          autoComplete="current-password"
          show={showPassword}
        />

        <button
          type="button"
          className="show"
          aria-pressed={showPassword}
          onClick={() => setShowPassword((s) => !s)}
        >
          {showPassword ? "Hide password" : "Show password"}
        </button>

        <button className="go" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
