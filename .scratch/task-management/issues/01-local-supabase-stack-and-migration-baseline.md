# 01: Local Supabase stack and migration baseline

**What to build:** Developers run the app against the Supabase CLI local stack (Postgres, Auth, Realtime) instead of the Docker Compose database. The existing schema (table, enums, indexes, trigger, RLS setting and seed rows) becomes the first Supabase CLI migration, per ADR 0003. From a user's point of view the app works exactly as it does today; this ticket only changes how the schema is managed and how local development runs.

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] A fresh local Supabase stack, with migrations applied, gives the same schema and seed data the POC's hand-run schema file produced
- [x] The backend and web app run against the local stack, and every existing web and MCP behaviour still works
- [x] The Docker Compose database and the hand-run schema file are removed, and nothing else still refers to them
- [x] The README explains local setup with the Supabase CLI, and how to apply migrations to the hosted Supabase project
- [x] The SQLAlchemy models still mirror the schema and are not used to generate it
