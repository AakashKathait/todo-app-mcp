"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import SignIn from "./SignIn";
import { becomeMember } from "@/lib/membership";
import { supabase } from "@/lib/supabase";
import { APP_NAME } from "@/lib/app";

type State =
  | { kind: "loading" }
  | { kind: "signed-out" }
  | { kind: "refused"; message: string }
  | { kind: "error"; message: string }
  | { kind: "asking"; clientName: string; email: string; displayName: string }
  | { kind: "redirecting" };

/**
 * The page an OAuth client such as Claude sends a Member to: sign in, check
 * they're a Member, then approve or deny acting on their behalf. Supabase
 * returns where to send the browser next either way.
 */
export default function Consent({ authorizationId }: { authorizationId: string }) {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!authorizationId) {
      setState({ kind: "error", message: "This sign-in link is missing its authorization id." });
      return;
    }
    let cancelled = false;

    async function resolve(session: Session | null) {
      if (!session) {
        setState({ kind: "signed-out" });
        return;
      }

      const membership = await becomeMember(session);
      if (cancelled) return;
      if (membership.kind !== "member") {
        setState(membership);
        return;
      }

      const { data, error } = await supabase.auth.oauth.getAuthorizationDetails(authorizationId);
      if (cancelled) return;
      if (error || !data) {
        setState({ kind: "error", message: error?.message ?? "This sign-in request has expired. Start again from Claude." });
      } else if ("redirect_url" in data) {
        // Already approved earlier: nothing to ask.
        setState({ kind: "redirecting" });
        window.location.assign(data.redirect_url);
      } else {
        setState({
          kind: "asking",
          clientName: data.client.name || "An app",
          email: data.user.email,
          displayName: membership.member.display_name,
        });
      }
    }

    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "TOKEN_REFRESHED" || event === "USER_UPDATED") return;
      // See App: supabase-js calls inside this callback can deadlock.
      setTimeout(() => void resolve(session), 0);
    });

    return () => {
      cancelled = true;
      data.subscription.unsubscribe();
    };
  }, [authorizationId]);

  async function decide(approve: boolean) {
    setBusy(true);
    const { error } = approve
      ? await supabase.auth.oauth.approveAuthorization(authorizationId)
      : await supabase.auth.oauth.denyAuthorization(authorizationId);
    // On success supabase-js has already sent the browser back to the client.
    if (error) {
      setBusy(false);
      setState({ kind: "error", message: error.message });
    } else {
      setState({ kind: "redirecting" });
    }
  }

  if (state.kind === "loading") return <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>;
  if (state.kind === "signed-out") return <SignIn />;
  if (state.kind === "redirecting") return <p className="py-10 text-center text-sm text-ink-soft">Returning you to the app…</p>;

  const card = "mx-auto mt-16 max-w-sm rounded-xl border border-line bg-surface p-6 text-sm";

  if (state.kind === "refused" || state.kind === "error") {
    return (
      <div className={card}>
        <p className={state.kind === "error" ? "text-danger" : "text-ink"}>{state.message}</p>
        {state.kind === "refused" && authorizationId && (
          <button onClick={() => void decide(false)} disabled={busy} className="mt-4 text-xs text-ink-soft hover:text-ink">
            Go back
          </button>
        )}
      </div>
    );
  }

  return (
    <div className={card}>
      <h1 className="text-lg font-semibold tracking-tight">Connect {state.clientName}?</h1>
      <p className="mt-2 text-ink-soft">
        {state.clientName} will be able to read and change the {APP_NAME} workspace&apos;s tasks as{" "}
        <span className="text-ink">{state.displayName}</span> ({state.email}). Its changes are recorded as yours,
        made through Claude.
      </p>
      <div className="mt-5 flex items-center gap-2">
        <button
          onClick={() => void decide(true)}
          disabled={busy}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-on-accent transition disabled:opacity-40"
        >
          Allow
        </button>
        <button onClick={() => void decide(false)} disabled={busy} className="rounded-lg px-4 py-2 text-sm text-ink-soft hover:text-ink">
          Deny
        </button>
      </div>
    </div>
  );
}
