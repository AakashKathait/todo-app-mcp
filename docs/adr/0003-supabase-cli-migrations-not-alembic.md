# Schema migrations with the Supabase CLI, not Alembic

The schema is managed as plain SQL migrations in `supabase/migrations`, applied with the Supabase CLI. The SQLAlchemy models mirror the schema and never generate it. We need the Supabase CLI anyway to run Auth and Realtime locally, and its local stack replaces the Docker Compose Postgres. Keeping migrations as SQL also keeps the triggers, enums and RLS settings readable in the same form the POC's `schema.sql` used.

## Consequences

Alembic autogenerate is not available: a model change and its migration are written by hand and must be kept in step. Don't add Alembic "to fix" this. Two migration systems pointed at one database is worse.
