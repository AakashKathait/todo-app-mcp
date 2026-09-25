# Real-time updates via Broadcast from the service layer

Browsers learn about changes through Supabase Realtime **Broadcast**. After each committed write, the service layer publishes a small "task X changed" event, and the browser refetches through the API. We chose this over Realtime's Postgres-changes feed, which would have required RLS policies for Members. Those policies would repeat the access rules the service layer already enforces, in a second place that can drift. The table keeps RLS enabled with no policies, so nothing reads it directly.

## Considered Options

- **Postgres changes + RLS**: rejected because access rules would live in two places.
- **SSE/WebSocket from FastAPI**: rejected because serverless Vercel instances are short-lived and can't hold connections.

## Consequences

Events carry only ids, never Task content, so a client can't learn anything from the channel that the API wouldn't show it. A write that skips the service layer, such as a manual SQL fix, produces no event.
