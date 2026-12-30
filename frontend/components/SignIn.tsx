"use client";

import { useState } from "react";
import { supabase } from "@/lib/supabase";
import { APP_NAME } from "@/lib/app";

type Mode = "sign-in" | "sign-up";

export default function SignIn() {
  const [mode, setMode] = useState<Mode>("sign-in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);

    try {
      if (mode === "sign-in") {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) setError(error.message);
      } else {
        const { data, error } = await supabase.auth.signUp({
          email,
          password,
          options: { data: { display_name: name.trim() }, emailRedirectTo: window.location.origin },
        });
        if (error) setError(error.message);
        // With email confirmation on, sign-up returns no session until the link is followed.
        else if (!data.session) setNotice("Check your email for a confirmation link, then sign in.");
      }
    } finally {
      setBusy(false);
    }
  }

  /** For invitees, whose login Supabase created without a password. */
  async function emailLink() {
    if (!email.trim()) {
      setError("Enter your email address first.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const { error } = await supabase.auth.signInWithOtp({
        email: email.trim(),
        options: { shouldCreateUser: false, emailRedirectTo: window.location.href },
      });
      if (error) setError(error.message);
      else setNotice("Check your email for a sign-in link.");
    } finally {
      setBusy(false);
    }
  }

  const field =
    "w-full rounded-md border border-line bg-surface-muted px-3 py-2 text-sm text-ink outline-none focus:border-accent";

  return (
    <div className="mx-auto mt-16 max-w-sm rounded-xl border border-line bg-surface p-6">
      <p className="text-xs font-semibold uppercase tracking-wide text-accent">{APP_NAME}</p>
      <h1 className="mt-1 text-lg font-semibold tracking-tight">
        {mode === "sign-in" ? "Sign in" : "Sign up"}
      </h1>
      <p className="mt-1 text-xs text-ink-soft">
        {mode === "sign-in"
          ? "Sign in to see the workspace's tasks."
          : "The workspace owner sets up the team. Other members join by invitation."}
      </p>

      <form onSubmit={submit} className="mt-5 flex flex-col gap-3">
        {mode === "sign-up" && (
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Your name"
            autoComplete="name"
            required
            className={field}
          />
        )}
        <input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="Email"
          autoComplete="email"
          required
          className={field}
        />
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Password"
          autoComplete={mode === "sign-in" ? "current-password" : "new-password"}
          minLength={6}
          required
          className={field}
        />

        {error && <p className="text-xs text-red-500">{error}</p>}
        {notice && <p className="text-xs text-ink-soft">{notice}</p>}

        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "One moment…" : mode === "sign-in" ? "Sign in" : "Sign up"}
        </button>
      </form>

      {mode === "sign-in" && (
        <button
          onClick={() => void emailLink()}
          disabled={busy}
          className="mt-4 block text-xs text-ink-soft hover:text-ink"
        >
          Invited, or no password? Email me a sign-in link
        </button>
      )}

      <button
        onClick={() => {
          setMode(mode === "sign-in" ? "sign-up" : "sign-in");
          setError(null);
          setNotice(null);
        }}
        className="mt-4 text-xs text-ink-soft hover:text-ink"
      >
        {mode === "sign-in" ? "New here? Sign up" : "Already signed up? Sign in"}
      </button>
    </div>
  );
}
