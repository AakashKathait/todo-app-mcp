# 07: Invitations

**What to build:** An Admin invites someone by email. The invitee follows the Invitation, signs in with Supabase Auth, and becomes a Member. Admins can see pending Invitations and revoke them, and a revoked Invitation can't be used. Anyone without a valid Invitation is refused at sign-up (after the first Admin, from ticket 04). Invitations are managed only in the web app. There are no MCP tools for them.

**Blocked by:** 04 (Sign-in, Workspace and Members).

**Status:** ready-for-agent

- [x] Admins can create an Invitation for an email address, and the invitee receives it by email
- [x] Accepting a valid Invitation with the matching email makes the person a Member
- [x] A revoked or already-used Invitation, or a sign-up with no Invitation, is refused
- [x] Members who aren't Admins can't create or revoke Invitations. Service tests cover this
- [x] The web app has an Admin screen for pending Invitations with a revoke action
- [x] No MCP tool can create, list or revoke Invitations
