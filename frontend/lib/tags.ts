/** "Work, urgent, work" → ["work", "urgent"]: the backend's tag handling, so an untouched field doesn't look changed. */
export function parseTags(raw: string): string[] {
  const seen = new Set<string>();
  for (const tag of raw.split(",")) {
    const cleaned = tag.trim().toLowerCase();
    if (cleaned) seen.add(cleaned);
  }
  return [...seen];
}
