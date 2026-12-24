import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Layout from "../components/Layout";
import { apiRequest } from "../api/client";

export default function FirstSignInPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    setBusy(true);
    setStatus({ text: "Sending code…", ok: true });
    try {
      const res = await apiRequest("/auth/account/request-code", {
        method: "POST",
        body: { email: email.trim() },
      });
      navigate("/auth/account/set-password", {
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
        ["/", "Home"],
        ["/signin", "Back to sign in"],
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
          {busy ? "Sending…" : "Continue"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
