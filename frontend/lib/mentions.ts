/**
 * A Mention as Comments carry it: `@[Display name](member id)`. The backend
 * finds Mentions in this form (service._MENTION); Claude writes the same.
 */
export const MENTION = /@\[([^\]\n]{1,100})\]\(([0-9a-fA-F-]{36})\)/g;

/** The Mention token for a Member, ready to put in a Comment. */
export function mentionOf(member: { id: string; display_name: string }): string {
  return `@[${member.display_name.replaceAll("]", "")}](${member.id})`;
}

/** Markdown links for rendering: `[@Name](#member-<id>)`, picked out by the Markdown component. */
export function mentionsAsLinks(body: string): string {
  return body.replace(MENTION, (_, name: string, id: string) => `[@${name}](#member-${id})`);
}
