"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import Link from "next/link";
import SignIn from "./SignIn";
import Workspace from "./Workspace";
import { becomeMember } from "@/lib/membership";
import { supabase } from "@/lib/supabase";
import type { Member } from "@/lib/types";

type State =
  | { kind: "loading" }
  | { kind: "signed-out" }
  | { kind: "refused"; message: string }
  | { kind: "error"; message: string }
  | { kind: "member"; member: Member };

/**
 * Signs the person in, then makes them a Member (the first one becomes the
 * Admin; anyone else needs an invitation) before showing the Workspace.
 */
export default function App() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;

    async function resolve(session: Session | null) {
      if (!session) {
        setState({ kind: "signed-out" });
        return;
      }
      const membership = await becomeMember(session);
      if (!cancelled) setState(membership);
    }

    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      // A refreshed token is the same person; nothing to re-resolve.
      if (event === "TOKEN_REFRESHED" || event === "USER_UPDATED") return;
      // supabase-js can deadlock if its own calls (api.join reads the session)
      // run inside this callback, so resolve just after it returns.
      setTimeout(() => void resolve(session), 0);
    });

    return () => {
      cancelled = true;
      data.subscription.unsubscribe();
    };
  }, []);

  const signOut = () => void supabase.auth.signOut();

  if (state.kind === "loading") {
    return <p className="py-20 text-center text-sm text-ink-soft">Loading…</p>;
  }

  if (state.kind === "signed-out") {
    return (
      <main className="px-4 py-10 sm:py-16">
        <SignIn />
        <p className="mt-6 text-center text-sm"><Link href="/demo" className="underline">Try the guest board without signing in</Link></p>
        <p className="mt-4 text-center text-sm">
          <Link href="/mcp-guide" className="text-accent underline-offset-4 hover:underline">Connect Claude · MCP guide</Link>
        </p>
      </main>
    );
  }

  if (state.kind === "refused" || state.kind === "error") {
    return (
      <div className="mx-auto mt-16 max-w-sm rounded-xl border border-line bg-surface p-6 text-sm">
        <p className={state.kind === "error" ? "text-red-500" : "text-ink"}>{state.message}</p>
        <button onClick={signOut} className="mt-4 text-xs text-ink-soft hover:text-ink">
          Sign out
        </button>
      </div>
    );
  }

  const { member } = state;

  return (
    // Keyed on the timezone so Overdue and Today are recounted when it changes.
    <Workspace
      key={member.timezone}
      me={member}
      onMemberChanged={(updated) => setState({ kind: "member", member: updated })}
      onSignOut={signOut}
    />
  );
}
