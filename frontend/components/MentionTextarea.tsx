"use client";

import { useRef, useState } from "react";
import { mentionOf } from "@/lib/mentions";
import type { Member } from "@/lib/types";

/** The "@name" being typed just before the caret, if any. */
function typedMention(text: string, caret: number): { start: number; query: string } | null {
  const match = /(^|\s)@([^\s@[\]()]{0,30})$/.exec(text.slice(0, caret));
  return match ? { start: caret - match[2].length - 1, query: match[2].toLowerCase() } : null;
}

/**
 * A textarea that suggests Members while a Mention is typed ("@pri…") and
 * writes the chosen one as a Mention token, so they're notified.
 */
export default function MentionTextarea({
  value,
  onChange,
  members,
  className,
  ...props
}: {
  value: string;
  onChange: (value: string) => void;
  members: Member[];
} & Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, "value" | "onChange">) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [caret, setCaret] = useState(0);
  const [highlighted, setHighlighted] = useState(0);
  // Escape hides the suggestions until the next keystroke.
  const [dismissed, setDismissed] = useState(false);

  const typed = dismissed ? null : typedMention(value, caret);
  const suggestions = typed
    ? members.filter((member) => member.display_name.toLowerCase().includes(typed.query)).slice(0, 5)
    : [];

  const choose = (member: Member) => {
    if (!typed) return;
    const token = `${mentionOf(member)} `;
    const next = value.slice(0, typed.start) + token + value.slice(caret);
    onChange(next);
    const at = typed.start + token.length;
    setCaret(at);
    requestAnimationFrame(() => {
      box.current?.focus();
      box.current?.setSelectionRange(at, at);
    });
  };

  return (
    <div className="relative">
      <textarea
        {...props}
        ref={box}
        value={value}
        className={className}
        onChange={(event) => {
          onChange(event.target.value);
          setCaret(event.target.selectionStart);
          setHighlighted(0);
          setDismissed(false);
        }}
        onSelect={(event) => setCaret(event.currentTarget.selectionStart)}
        onKeyDown={(event) => {
          if (suggestions.length > 0) {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              const step = event.key === "ArrowDown" ? 1 : -1;
              setHighlighted((index) => (index + step + suggestions.length) % suggestions.length);
              return;
            }
            if (event.key === "Enter" || event.key === "Tab") {
              event.preventDefault();
              choose(suggestions[highlighted] ?? suggestions[0]);
              return;
            }
            if (event.key === "Escape") {
              event.preventDefault();
              setDismissed(true);
              return;
            }
          }
          props.onKeyDown?.(event);
        }}
      />
      {suggestions.length > 0 && (
        <ul
          role="listbox"
          aria-label="Mention a member"
          className="absolute left-0 top-full z-10 mt-1 w-56 overflow-hidden rounded-md border border-line bg-surface text-xs shadow-md"
        >
          {suggestions.map((member, index) => (
            <li key={member.id} role="option" aria-selected={index === highlighted}>
              <button
                type="button"
                // Before the textarea loses focus, so the caret position still holds.
                onMouseDown={(event) => {
                  event.preventDefault();
                  choose(member);
                }}
                className={`flex w-full flex-col px-2 py-1.5 text-left ${index === highlighted ? "bg-surface-muted" : ""}`}
              >
                <span className="text-ink">{member.display_name}</span>
                <span className="text-[10px] text-ink-soft">{member.email}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
