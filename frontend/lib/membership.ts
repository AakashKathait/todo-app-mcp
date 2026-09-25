import type { Session } from "@supabase/supabase-js";
import { api, ApiError } from "./api";
import type { Member } from "./types";

export type Membership =
  | { kind: "member"; member: Member }
  | { kind: "refused"; message: string }
  | { kind: "error"; message: string };

function displayNameFor(session: Session): string {
  const fromSignUp = session.user.user_metadata?.display_name;
  if (typeof fromSignUp === "string" && fromSignUp.trim()) return fromSignUp.trim();
  return (session.user.email ?? "Member").split("@")[0];
}

/**
 * Makes the signed-in person a Member if they aren't one yet (the first ever
 * becomes the Admin; anyone else needs an invitation) and returns the Member.
 */
export async function becomeMember(session: Session): Promise<Membership> {
  try {
    const member = await api.join({
      display_name: displayNameFor(session),
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    });
    return { kind: "member", member };
  } catch (caught) {
    const message = caught instanceof ApiError ? caught.message : "Something went wrong.";
    const refused = caught instanceof ApiError && caught.status === 403;
    return refused ? { kind: "refused", message } : { kind: "error", message };
  }
}

/** Admins can manage people, and rename, re-key, archive or delete Projects and Tasks. */
export function isAdmin(member: Member): boolean {
  return member.role === "admin";
}
