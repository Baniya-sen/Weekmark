import { useState } from "react";
import { useNavigate } from "react-router-dom";
import Layout from "../components/Layout";
import { apiRequest } from "../api/client";

export default function EmployerSetupPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [registeredEmail, setRegisteredEmail] = useState("");
  const [industry, setIndustry] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!e.currentTarget.reportValidity()) return;

    setBusy(true);
    setStatus({ text: "Setting up your company…", ok: true });
    try {
      await apiRequest("/organization", {
        method: "POST",
        body: {
          name: name.trim(),
          registered_email: registeredEmail.trim(),
          industry: industry.trim() || null,
        },
      });
      navigate("/auth/account/set-password", {
        state: { flash: "Company set up. Check your email for the code." },
      });
    } catch (err) {
      setStatus({ text: err.message, ok: false });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Layout
      title="Set up your company"
      subtitle="Use your work email. Its domain becomes your organization’s domain."
      links={[
        ["/", "Home"],
        ["/signin", "Sign in instead"],
      ]}
    >
      <form onSubmit={handleSubmit}>
        <label htmlFor="name">
          Company name
          <input
            id="name"
            name="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={100}
            autoComplete="organization"
          />
        </label>

        <label htmlFor="registered_email">
          Work email
          <input
            id="registered_email"
            name="registered_email"
            type="email"
            value={registeredEmail}
            onChange={(e) => setRegisteredEmail(e.target.value)}
            required
            maxLength={100}
            autoComplete="email"
            placeholder="you@company.com"
          />
        </label>

        <label htmlFor="industry">
          Industry <small>(optional)</small>
          <input
            id="industry"
            name="industry"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            maxLength={100}
          />
        </label>

        <button className="go" disabled={busy}>
          {busy ? "Working…" : "Set up company"}
        </button>
        <p className={`msg${status?.ok ? " ok" : ""}`} role="status" aria-live="polite">
          {status?.text || ""}
        </p>
      </form>
    </Layout>
  );
}
