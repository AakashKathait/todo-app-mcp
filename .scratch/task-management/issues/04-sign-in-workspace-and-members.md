# 04: Sign-in, Workspace and Members

**What to build:** People sign in to the web app with Supabase Auth. There is one **Workspace**, and the first person to sign up becomes its **Admin**. The REST API refuses requests without a valid Supabase token and resolves each request to an active Member, who becomes the context's Actor. Members can see and edit their display name and **timezone**. "Today", Overdue and due-today are worked out in the Actor's timezone. (Invitations come in ticket 06. Until then, sign-up is open only for the first person, and later sign-ups are refused.)

**Blocked by:** 03 (Service context and test harness).

**Status:** ready-for-agent

- [x] The schema has a Workspace and Members (linked to the Supabase Auth user, with a role, timezone and deactivated time)
- [x] The first sign-up creates the Workspace and makes that person an Admin. Any later sign-up is refused
- [x] Every REST request without a valid token is refused. Signed-in requests carry the Member as Actor
- [x] The web app has sign-in and sign-out, and a profile screen for display name and timezone
- [x] Service tests show that Overdue and due-today follow the Actor's timezone at a fixed clock time that falls on different dates in two timezones
- [x] The MCP endpoint keeps its current behaviour until ticket 06
