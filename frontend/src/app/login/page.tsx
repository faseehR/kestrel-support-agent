"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, ApiError, session, type User } from "@/lib/api";
import { notifySession } from "@/lib/useSession";

type DemoAccount = { email: string; password: string; full_name: string; role: string };
type Meta = { demo_mode: boolean; llm_mode: string; demo_accounts: DemoAccount[] };

const ACCOUNT_NOTES: Record<string, string> = {
  "ayesha@demo.kestrel.pk": "Owns ORD-1001 (delivered), ORD-1002 (processing, can cancel), ORD-1003 (shipped)",
  "bilal@demo.kestrel.pk": "Owns ORD-1004 (pending), ORD-1005 (cancelled), ORD-1006 (delivered)",
  "admin@demo.kestrel.pk": "Opens the admin view: tickets, audit log, stock",
};

export default function LoginPage() {
  const router = useRouter();
  const [meta, setMeta] = useState<Meta | null>(null);
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Meta>("/api/meta").then(setMeta).catch(() => setMeta(null));
  }, []);

  async function submit(credentials?: { email: string; password: string }) {
    setBusy(true);
    setError("");
    try {
      const body = credentials ?? (mode === "register" ? { email, password, full_name: fullName } : { email, password });
      const path = mode === "register" && !credentials ? "/api/auth/register" : "/api/auth/login";
      const res = await api<{ access_token: string; user: User }>(path, { method: "POST", json: body });
      session.save(res.access_token, res.user);
      notifySession();
      router.push(res.user.role === "admin" ? "/admin" : "/");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto grid min-h-dvh max-w-5xl gap-10 px-4 py-10 md:grid-cols-[1fr_1.1fr] md:items-start md:py-20">
      <section>
        <Link href="/" className="text-sm text-spruce hover:underline">Back to chat</Link>
        <h1 className="mt-4 font-display text-4xl font-bold tracking-tight">
          {mode === "signin" ? "Sign in to see your orders" : "Create a customer account"}
        </h1>
        <p className="mt-3 max-w-prose text-ink-soft">
          The assistant only shows or changes orders after the server verifies who you are. The chat itself never decides that.
        </p>

        <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="mt-6 max-w-sm space-y-3">
          {mode === "register" && (
            <Field label="Full name" value={fullName} onChange={setFullName} autoComplete="name" />
          )}
          <Field label="Email" type="email" value={email} onChange={setEmail} autoComplete="email" />
          <Field label="Password" type="password" value={password} onChange={setPassword}
            autoComplete={mode === "register" ? "new-password" : "current-password"}
            hint={mode === "register" ? "At least 8 characters" : undefined} />
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <button disabled={busy} className="w-full rounded-md bg-spruce py-2 font-semibold text-paper disabled:opacity-60">
            {busy ? "Please wait…" : mode === "signin" ? "Sign in" : "Create account"}
          </button>
          <button type="button" onClick={() => { setMode(mode === "signin" ? "register" : "signin"); setError(""); }}
            className="text-sm text-spruce hover:underline">
            {mode === "signin" ? "New here? Create an account" : "Already have an account? Sign in"}
          </button>
        </form>
      </section>

      {meta?.demo_mode && meta.demo_accounts.length > 0 && (
        <section aria-labelledby="demo-heading" className="rounded-xl border border-line bg-surface p-5">
          <h2 id="demo-heading" className="font-display text-xl font-semibold">Demo accounts</h2>
          <p className="mt-1 text-sm text-ink-soft">Synthetic people and orders. Pick one to sign in instantly.</p>
          <ul className="mt-4 divide-y divide-line">
            {meta.demo_accounts.map((a) => (
              <li key={a.email} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <div className="font-semibold">{a.full_name}{a.role === "admin" && <span className="ml-2 rounded bg-blaze/25 px-1.5 text-xs">admin</span>}</div>
                  <div className="text-sm text-ink-soft">{a.email} / {a.password}</div>
                  <div className="text-xs text-ink-soft">{ACCOUNT_NOTES[a.email]}</div>
                </div>
                <button disabled={busy} onClick={() => submit({ email: a.email, password: a.password })}
                  className="rounded-md border border-spruce px-3 py-1.5 text-sm font-semibold text-spruce hover:bg-spruce-soft disabled:opacity-60">
                  Sign in as {a.full_name.split(" ")[0]}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}

function Field({ label, value, onChange, type = "text", autoComplete, hint }: {
  label: string; value: string; onChange: (v: string) => void; type?: string; autoComplete?: string; hint?: string;
}) {
  return (
    <label className="block text-sm">
      <span className="font-medium">{label}</span>
      <input type={type} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={autoComplete} required
        className="mt-1 w-full rounded-md border border-line bg-surface px-3 py-2 outline-none focus:border-spruce" />
      {hint && <span className="mt-1 block text-xs text-ink-soft">{hint}</span>}
    </label>
  );
}
