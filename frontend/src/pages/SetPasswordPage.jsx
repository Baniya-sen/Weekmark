import { useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import Layout from "../components/Layout";
import PasswordField from "../components/PasswordField";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

export default function SetPasswordPage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();

  const presetEmail = (location.state?.email || searchParams.get("email") || "").trim();
  const [email, setEmail] = useState(presetEmail);
  const [token, setToken] = useState(() => (searchParams.get("token") || "").trim());
  const [verifiedToken, setVerifiedToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(() =>
    location.state?.flash ? { text: location.state.flash, ok: true } : null
  );

  const isVerified = verifiedToken !== "" && token === verifiedToken;

  function handleTokenChange(raw) {
    const clean = raw.trim();
    setToken(clean);
    if (verifiedToken && clean !== verifiedToken) {
      setVerifiedToken("");
      setPassword("");
      setConfirm("");
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    if (!isVerified) {
      setBusy(true);
      setStatus(null);
      try {
        await apiRequest(routes.api_verify_code, {
          method: "POST",
          body: { email: email.trim(), token },
        });
        setVerifiedToken(token);
        setStatus({
          text: "Code accepted. Choose a password of at least 8 characters.",
          ok: true,
        });
      } catch (err) {
        setVerifiedToken("");
        setStatus({ text: err.message, ok: false });
      } finally {
        setBusy(false);
      }
      return;
    }

    if (password !== confirm) {
      setStatus({ text: "The two passwords don’t match.", ok: false });
      return;
    }

    setBusy(true);
    setStatus(null);
    try {
      await apiRequest(routes.api_set_password, {
        method: "POST",
        body: { email: email.trim(), token, password },
      });
      setPassword("");
      setConfirm("");
      navigate(routes.page_signin, {
        replace: true,
        state: { flash: "Password set. You can sign in now." },
      });
    } catch (err) {
      if (err.status === 400) {
        setVerifiedToken("");
        setPassword("");
        setConfirm("");
      }
      setStatus({ text: err.message, ok: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout
      title="Set your password"
      subtitle="Enter the code from your email. If it has expired, request a new one."
      links={[
        [routes.page_home, "Home"],
        [routes.page_first_sign_in, "Request a new code"],
        [routes.page_signin, "Back to sign in"],
      ]}
    >
      <form onSubmit={handleSubmit}>
        {!isVerified ? (
          <>
            {!presetEmail && (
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
                  placeholder="you@company.com"
                />
              </label>
            )}
            <label htmlFor="token">
              <span className="label-row">
                <span>Code from your email</span>
                <span className="count">{token.length} / 43</span>
              </span>
              <input
                id="token"
                name="token"
                className="mono"
                value={token}
                onChange={(e) => handleTokenChange(e.target.value)}
                required
                minLength={6}
                maxLength={43}
                spellCheck={false}
                autoComplete="off"
              />
            </label>
          </>
        ) : (
          <>
            <PasswordField
              id="password"
              label="New password"
              value={password}
              onChange={setPassword}
              autoComplete="new-password"
              minLength={8}
              show={showPassword}
            />

            <PasswordField
              id="confirm"
              label="Type it again"
              value={confirm}
              onChange={setConfirm}
              autoComplete="new-password"
              minLength={8}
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
          </>
        )}

        <button className="go" disabled={busy}>
          {busy ? "Working…" : isVerified ? "Set password" : "Check code"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
