import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Layout from "../components/Layout";
import { apiRequest } from "../api/client";
import { useRoutes } from "../routesContext";

export default function FirstSignInPage() {
  const routes = useRoutes();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    setBusy(true);
    setStatus(null);
    try {
      const res = await apiRequest(routes.api_request_code, {
        method: "POST",
        body: { email: email.trim() },
      });
      navigate(routes.page_set_password, {
        replace: true,
        state: {
          flash:
            res.message ||
            "If that email is waiting for a password, we’ve sent a code.",
        },
      });
    } catch (err) {
      setStatus({ text: err.message, ok: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout
      title="First time signing in?"
      subtitle="Enter your work email to receive a verification code."
      links={[
        [routes.page_home, "Home"],
        [routes.page_signin, "Back to sign in"],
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

        <button className="go" disabled={busy}>
          {busy ? "Working…" : "Continue"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
