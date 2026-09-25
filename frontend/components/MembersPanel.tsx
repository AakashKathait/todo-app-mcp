"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Invitation, Member } from "@/lib/types";

function messageOf(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong.";
}

/**
 * Admins only: who's in the Workspace, their roles, deactivating people who
 * have left, and Invitations for new people.
 */
export default function MembersPanel({ me, onClose }: { me: Member; onClose: () => void }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [nextMembers, nextInvitations] = await Promise.all([api.listMembers(), api.pendingInvitations()]);
      setMembers(nextMembers);
      setInvitations(nextInvitations);
    } catch (caught) {
      setError(messageOf(caught));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function invite(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !email.trim()) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const sent = await api.invite(email.trim());
      setNotice(`Invitation emailed to ${sent.email}.`);
      setEmail("");
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      setBusy(false);
      await load();
    }
  }

  async function change(action: () => Promise<unknown>, done: string) {
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(done);
    } catch (caught) {
      setError(messageOf(caught));
    } finally {
      await load();
    }
  }

  const deactivate = (member: Member) => {
    const sure = window.confirm(
      `Deactivate ${member.display_name}? They won't be able to sign in, here or through Claude. Their Activity stays under their name.`,
    );
    if (sure) void change(() => api.deactivate(member.id), `${member.display_name} was deactivated.`);
  };

  const revoke = (invitation: Invitation) =>
    change(() => api.revokeInvitation(invitation.id), `Invitation for ${invitation.email} revoked.`);

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Members</h2>
        <button onClick={onClose} className="text-xs text-ink-soft hover:text-ink">
          Close
        </button>
      </div>

      <form onSubmit={invite} className="flex items-center gap-2">
        <input
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="Invite by email"
          required
          className="min-w-0 flex-1 rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent"
        />
        <button
          type="submit"
          disabled={busy || !email.trim()}
          className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "Sending…" : "Invite"}
        </button>
      </form>

      {error && <p className="text-xs text-red-500">{error}</p>}
      {notice && <p className="text-xs text-ink-soft">{notice}</p>}

      <ul className="flex flex-col gap-1.5">
        {members.map((member) => {
          const inactive = member.deactivated_at !== null;
          return (
            <li key={member.id} className="flex items-center justify-between gap-2 text-xs">
              <span className={inactive ? "text-ink-soft" : "text-ink"}>
                {member.display_name}
                {member.id === me.id && " (you)"}
                {inactive && " (deactivated)"}
                <span className="ml-1.5 text-ink-soft">{member.email}</span>
              </span>
              <span className="flex shrink-0 items-center gap-2">
                <span className="text-[10px] uppercase text-ink-soft">{member.role}</span>
                {!inactive && (
                  <>
                    <button
                      onClick={() =>
                        void change(
                          () => api.setRole(member.id, member.role === "admin" ? "member" : "admin"),
                          `${member.display_name} is now ${member.role === "admin" ? "a member" : "an admin"}.`,
                        )
                      }
                      className="text-ink-soft hover:text-ink"
                    >
                      {member.role === "admin" ? "Make member" : "Make admin"}
                    </button>
                    <button onClick={() => deactivate(member)} className="text-ink-soft hover:text-red-500">
                      Deactivate
                    </button>
                  </>
                )}
              </span>
            </li>
          );
        })}
      </ul>

      <div className="flex flex-col gap-1">
        <h3 className="text-[11px] uppercase tracking-wide text-ink-soft">Pending invitations</h3>
        {invitations.length === 0 ? (
          <p className="text-xs text-ink-soft">None.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {invitations.map((invitation) => (
              <li key={invitation.id} className="flex items-center justify-between text-xs">
                <span>{invitation.email}</span>
                <button onClick={() => void revoke(invitation)} className="text-ink-soft hover:text-red-500">
                  Revoke
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
