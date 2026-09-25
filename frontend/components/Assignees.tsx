import type { MemberRef } from "@/lib/types";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : name.slice(0, 2)).toUpperCase();
}

/** A Task's Assignees as initials, with full names on hover. */
export default function Assignees({ members }: { members: MemberRef[] }) {
  if (members.length === 0) return null;
  const names = members.map((member) => member.display_name).join(", ");
  return (
    <span className="flex -space-x-1" title={`Assigned to ${names}`} aria-label={`Assigned to ${names}`}>
      {members.map((member) => (
        <span
          key={member.id}
          className="grid size-5 place-items-center rounded-full border border-surface bg-accent/15 text-[9px] font-semibold text-accent"
        >
          {initials(member.display_name)}
        </span>
      ))}
    </span>
  );
}
