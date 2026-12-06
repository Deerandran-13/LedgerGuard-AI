import { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { api, setStoredToken } from "../services/api";
import type { AuthOrganization, AuthUser } from "../types";

interface LoginPageProps {
  onAuthenticated: (user: AuthUser, org: AuthOrganization | null) => void;
}

export function LoginPage({ onAuthenticated }: LoginPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [orgGstin, setOrgGstin] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      if (mode === "login") {
        const res = await api.login(email, password);
        setStoredToken(res.access_token);
        onAuthenticated(res.user, res.organization);
      } else {
        const res = await api.register({
          organization_name: orgName,
          organization_gstin: orgGstin || undefined,
          email,
          full_name: fullName,
          password,
        });
        setStoredToken(res.access_token);
        onAuthenticated(res.user, res.organization);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm space-y-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">LedgerGuard AI</h1>
            <p className="text-xs text-slate-500">MSME Invoice Reconciliation &amp; Risk Control</p>
          </div>
        </div>

        <p className="rounded-lg border border-blue-100 bg-blue-50/70 px-3.5 py-2.5 text-xs leading-relaxed text-slate-700">
          LedgerGuard AI verifies Purchase Orders, Goods Receipt Notes, and GST invoices before payment approval, identifying discrepancies and potential financial exposure with explainable evidence and human oversight.
        </p>

        <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`flex-1 rounded-md py-1.5 transition-colors ${
              mode === "login" ? "bg-white text-blue-700 shadow-xs" : "text-slate-600"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`flex-1 rounded-md py-1.5 transition-colors ${
              mode === "register" ? "bg-white text-blue-700 shadow-xs" : "text-slate-600"
            }`}
          >
            Register Organization
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <>
              <div>
                <label className="block text-xs font-medium text-slate-700">Organization Name</label>
                <input
                  type="text"
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Organization GSTIN (Optional)</label>
                <input
                  type="text"
                  maxLength={15}
                  value={orgGstin}
                  onChange={(e) => setOrgGstin(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">Full Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </>
          )}

          <div>
            <label htmlFor="auth-email" className="block text-xs font-medium text-slate-700">Email</label>
            <input
              id="auth-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label htmlFor="auth-password" className="block text-xs font-medium text-slate-700">Password</label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          {error && <ErrorBanner message={error} />}

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Lock className="h-4 w-4" />
            {submitting
              ? "Please wait..."
              : mode === "login"
                ? "Sign In"
                : "Create Organization & Admin"}
          </button>
        </form>
      </div>
    </div>
  );
}
