import { createClient } from "@supabase/supabase-js";

/**
 * Supabase is used for sign-in only. Every read and write goes through the
 * backend's API with the session's access token, never straight to the
 * database (RLS gives the browser keys nothing to read).
 */
export const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL ?? "http://127.0.0.1:54321",
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "",
);
