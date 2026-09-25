"use client";

import type { Session } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import MembersPanel from "./MembersPanel";
import NotificationsPanel from "./NotificationsPanel";
import ProfilePanel from "./ProfilePanel";
import SignIn from "./SignIn";
import Workspace from "./Workspace";
import { api } from "@/lib/api";
import { APP_NAME } from "@/lib/app";
import { subscribeToChanges } from "@/lib/live";
import { becomeMember, isAdmin } from "@/lib/membership";
import { navigate, useRoute } from "@/lib/route";
import { supabase } from "@/lib/supabase";
import type { Member } from "@/lib/types";

type Panel = "profile" | "members" | "notifications";

type State =
  | { kind: "loading" }
  | { kind: "signed-out" }
  | { kind: "refused"; message: string }
  | { kind: "error"; message: string }
  | { kind: "member"; member: Member };

/**
 * Signs the person in, then makes them a Member (the first one becomes the
 * Admin; anyone else needs an invitation) before showing the Projects.
 */
export default function App() {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [panel, setPanel] = useState<Panel | null>(null);
  const [unread, setUnread] = useState(0);
  const [route] = useRoute();
  const isMember = state.kind === "member";

  // The unread count, kept current: anything that changes a Task may have notified this Member.
  useEffect(() => {
    if (!isMember) return;
    const refresh = () =>
      void api
        .unreadCount()
        .then(({ unread: count }) => setUnread(count))
        .catch(() => undefined);
    refresh();
    return subscribeToChanges(refresh);
  }, [isMember]);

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

  const toggle = (which: Panel) => setPanel((open) => (open === which ? null : which));

  const signOut = () => {
    setPanel(null);
    void supabase.auth.signOut();
  };

  if (state.kind === "loading") {
    return <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>;
  }

  if (state.kind === "signed-out") return <SignIn />;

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
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-end gap-3 text-xs text-ink-soft">
        <span className="text-sm font-semibold tracking-tight text-ink">{APP_NAME}</span>
        <nav className="mr-auto flex items-center gap-1" aria-label="Pages">
          {(
            [
              ["mine", "My tasks"],
              ["projects", "Projects"],
            ] as const
          ).map(([page, label]) => {
            const here = page === "mine" ? route.page === "mine" : route.page !== "mine";
            return (
              <button
                key={page}
                onClick={() => navigate({ page })}
                aria-current={here ? "page" : undefined}
                className={`rounded-md px-2.5 py-1 ${here ? "bg-surface text-ink shadow-sm" : "hover:text-ink"}`}
              >
                {label}
              </button>
            );
          })}
        </nav>
        <span>
          {member.display_name}
          {isAdmin(member) && (
            <span className="ml-1.5 rounded bg-accent/12 px-1.5 py-0.5 text-[10px] font-medium uppercase text-accent">
              admin
            </span>
          )}
        </span>
        <button
          onClick={() => toggle("notifications")}
          aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
          className="flex items-center gap-1 hover:text-ink"
        >
          Notifications
          {unread > 0 && (
            <span className="rounded-full bg-accent px-1.5 text-[10px] font-medium tabular-nums text-white">{unread}</span>
          )}
        </button>
        {isAdmin(member) && (
          <button onClick={() => toggle("members")} className="hover:text-ink">
            Members
          </button>
        )}
        <button onClick={() => toggle("profile")} className="hover:text-ink">
          Profile
        </button>
        <button onClick={signOut} className="hover:text-ink">
          Sign out
        </button>
      </div>

      {panel === "profile" && (
        <ProfilePanel
          member={member}
          onSaved={(updated) => {
            setState({ kind: "member", member: updated });
            setPanel(null);
          }}
          onClose={() => setPanel(null)}
        />
      )}
      {panel === "members" && <MembersPanel me={member} onClose={() => setPanel(null)} />}
      {panel === "notifications" && (
        <NotificationsPanel
          onCountChanged={setUnread}
          onClose={() => setPanel(null)}
          onOpen={({ task, activity }) => {
            setPanel(null);
            navigate({ project: task.project_key, task: task.identifier, entry: activity.id });
          }}
        />
      )}

      {/* Keyed on the timezone so Overdue and Today are recounted when it changes. */}
      <Workspace key={member.timezone} me={member} />
    </div>
  );
}
