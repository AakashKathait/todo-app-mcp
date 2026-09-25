"use client";

import { useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Member } from "@/lib/types";

export default function ProfilePanel({
  member,
  onSaved,
  onClose,
}: {
  member: Member;
  onSaved: (member: Member) => void;
  onClose: () => void;
}) {
  const [displayName, setDisplayName] = useState(member.display_name);
  const [timezone, setTimezone] = useState(member.timezone);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const timezones = useMemo(() => {
    const known = Intl.supportedValuesOf("timeZone");
    // The saved value may be an alias the browser doesn't list (e.g. Asia/Calcutta).
    return known.includes(member.timezone) ? known : [member.timezone, ...known];
  }, [member.timezone]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !displayName.trim()) return;
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.updateMe({ display_name: displayName.trim(), timezone }));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const field =
    "w-full rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent";

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Your profile</h2>
        <span className="text-[11px] text-ink-soft">{member.email}</span>
      </div>

      <label className="flex flex-col gap-1">
        <span className="text-[11px] text-ink-soft">Display name</span>
        <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} className={field} />
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-[11px] text-ink-soft">
          Timezone — decides what counts as today and overdue for you
        </span>
        <select value={timezone} onChange={(event) => setTimezone(event.target.value)} className={field}>
          {timezones.map((zone) => (
            <option key={zone} value={zone}>
              {zone.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </label>

      {error && <p className="text-xs text-red-500">{error}</p>}

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={busy || !displayName.trim()}
          className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "Saving…" : "Save"}
        </button>
        <button type="button" onClick={onClose} className="rounded-lg px-3 py-1.5 text-xs text-ink-soft hover:text-ink">
          Close
        </button>
      </div>
    </form>
  );
}
