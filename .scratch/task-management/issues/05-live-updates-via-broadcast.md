# 05: Live updates via Broadcast

**What to build:** When anyone changes anything, whether in the browser or through Claude, every open browser updates within moments without polling. After each committed write, the service layer's publisher sends a Supabase Realtime Broadcast event carrying only the affected ids. Browsers subscribe, refetch what changed through the API, and highlight it as they do today. Polling is removed. See ADR 0002. The tables keep RLS enabled with no policies.

Because announcing happens in the service layer's shared write path, every later ticket's writes are announced automatically.

**Blocked by:** 04 (Sign-in, Workspace and Members).

**Status:** ready-for-agent

- [x] Every successful service write announces the affected Task ids through the publisher, and failed writes announce nothing
- [x] Events contain ids only, never Task content
- [x] The web app subscribes when signed in, refetches on events, and highlights changes that came from elsewhere
- [x] The 3-second polling is gone
- [x] Service tests use the recording publisher to check which ids each write announces
- [x] A change made through MCP shows up in an open browser without a reload
