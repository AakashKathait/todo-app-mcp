import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { mentionsAsLinks } from "@/lib/mentions";
import type { Member } from "@/lib/types";

const MEMBER_LINK = "#member-";

/**
 * Renders a Description or Comment. Safe with anyone's text: raw HTML in the
 * source is dropped rather than rendered, and react-markdown strips unsafe link
 * protocols such as `javascript:`, so nothing a Member (or Claude) writes can
 * run script in someone else's browser.
 *
 * Mentions (`@[Name](id)`) show as links to the Member when `members` knows
 * them, and as plain names otherwise.
 */
export default function Markdown({
  children,
  className = "",
  members = [],
}: {
  children: string;
  className?: string;
  members?: Member[];
}) {
  return (
    <div className={`markdown break-words ${className}`}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        components={{
          a: ({ node: _node, href, children: label, ...props }) => {
            if (href?.startsWith(MEMBER_LINK)) {
              const member = members.find((candidate) => candidate.id === href.slice(MEMBER_LINK.length));
              return member ? (
                <a href={`mailto:${member.email}`} title={member.email} className="mention">
                  {label}
                </a>
              ) : (
                <span className="mention">{label}</span>
              );
            }
            return <a {...props} href={href} target="_blank" rel="noopener noreferrer">{label}</a>;
          },
        }}
      >
        {mentionsAsLinks(children)}
      </ReactMarkdown>
    </div>
  );
}
