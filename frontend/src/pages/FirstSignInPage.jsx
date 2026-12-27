import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Layout from "../components/Layout";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

export default function FirstSignInPage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    const trimmed = code.trim();
    setBusy(true);
    setStatus(null);
    try {
      await apiRequest(routes.api_verify_code, {
        method: "POST",
        body: { token: trimmed },
      });
      navigate(`${routes.page_set_password}?token=${encodeURIComponent(trimmed)}`, {
        replace: true,
      });
    } catch (err) {
      setStatus({
        text: `${err.message} If your invite expired, ask your organization admin to resend it.`,
        ok: false,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout
      title="First time signing in?"
      subtitle="Enter the verification code from your invite email."
      links={[
        [routes.page_home, "Home"],
        [routes.page_signin, "Back to sign in"],
      ]}
    >
      <form onSubmit={handleSubmit}>
        <label htmlFor="code">
          Verification code
          <input
            id="code"
            name="code"
            type="text"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
            placeholder="Paste code from your email"
            autoComplete="one-time-code"
          />
        </label>

        <button className="go" disabled={busy}>
          {busy ? "Verifying…" : "Continue"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
