# 06: Claude connects as a Member

**What to build:** A Member connects Claude to their own account. The MCP server becomes an OAuth resource server that accepts the same Supabase-issued tokens as the web app (ADR 0001). Claude signs in as the Member through the connector's OAuth flow, and every tool call runs with that Member as Actor and Source = Claude. The shared-secret bearer gate is removed. Unauthenticated MCP requests are refused, and so are requests for a Deactivated Member. Every MCP response's `today` is in the connected Member's timezone.

**Blocked by:** 04 (Sign-in, Workspace and Members).

**Status:** ready-for-agent

- [ ] A claude.ai custom connector completes the OAuth flow and lists the tools
- [ ] Claude Code can connect with the same flow. The project MCP config is updated to match
- [x] Unauthenticated MCP requests are refused with no data returned
- [x] Tool calls run as the connected Member with Source = Claude
- [x] The MCP tool tests check that `today` follows the connected Member's timezone
- [x] The shared-token setting and its README section are removed. The README explains connecting with OAuth, locally and when deployed

## Comments

Not yet verified with a real client: the OAuth flow was driven by hand against
the local Supabase Auth (dynamic registration → PKCE authorize → consent →
token), and the MCP endpoint accepted the resulting token over streamable HTTP
in stateful and stateless modes. Still to do: connect Claude Code (`/mcp` →
Authenticate) locally, and a claude.ai custom connector once the app and
Supabase are hosted — claude.ai can't reach the local Supabase Auth.
`.mcp.json` needed no change (it carries no auth header).
