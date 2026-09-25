# Supabase Auth for the web app, OAuth for the MCP connector

Every change must record the Member it was made for, including changes Claude makes over MCP. So the MCP endpoint must identify a Member, not just check a shared secret. We use Supabase Auth for web sign-in and treat the MCP server as an OAuth resource server that accepts the same Supabase-issued tokens: Claude signs in as a Member through the connector's OAuth flow, and the service layer takes the Actor from that token.

## Considered Options

- **Per-Member API tokens** pasted into client config: rejected because claude.ai custom connectors only offer OAuth, with no field for arbitrary headers, so only Claude Code could use them.
- **A separate identity provider** (Auth0, Clerk): rejected because we already run Supabase, and a second provider means keeping two identity systems in sync.

## Consequences

The POC's shared `MCP_API_TOKEN` bearer gate goes away. An unauthenticated MCP request can no longer read or write anything.
