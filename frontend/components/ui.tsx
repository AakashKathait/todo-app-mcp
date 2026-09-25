"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./icons";

/** Open overlays (dialogs, the task panel), innermost last. */
const overlays: object[] = [];

/**
 * Calls `onEscape` when Escape is pressed while this is the innermost open
 * overlay, so a dialog over the task panel closes alone. Menus inside it stop
 * Escape before it gets here, and Escape that something already handled (e.g.
 * dismissing Mention suggestions) is left alone.
 */
export function useEscape(active: boolean, onEscape: (event: KeyboardEvent) => void) {
  // Read through a ref: re-subscribing would move this overlay to the top.
  const handler = useRef(onEscape);
  useEffect(() => {
    handler.current = onEscape;
  });
  useEffect(() => {
    if (!active) return;
    const token = {};
    overlays.push(token);
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || overlays.at(-1) !== token) return;
      handler.current(event);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      overlays.splice(overlays.indexOf(token), 1);
    };
  }, [active]);
}

/**
 * Closes something when a click lands outside `ref`, or Escape is pressed.
 * Menus listen on the document and stop Escape there, so an open menu closes
 * before the overlay it sits in.
 */
export function useDismiss(
  open: boolean,
  close: () => void,
  ref: React.RefObject<HTMLElement | null>,
  layer: "menu" | "overlay" = "menu",
) {
  useEffect(() => {
    if (!open) return;
    const target: Document | Window = layer === "menu" ? document : window;
    const onPointer = (event: Event) => {
      if (ref.current && !ref.current.contains(event.target as Node)) close();
    };
    const onKey = (event: Event) => {
      const key = event as KeyboardEvent;
      if (key.key !== "Escape" || key.defaultPrevented) return;
      key.stopPropagation();
      close();
    };
    target.addEventListener("mousedown", onPointer);
    if (layer === "menu") target.addEventListener("keydown", onKey);
    return () => {
      target.removeEventListener("mousedown", onPointer);
      target.removeEventListener("keydown", onKey);
    };
  }, [open, close, ref, layer]);
  useEscape(open && layer === "overlay", close);
}

export interface MenuItem {
  key: string;
  label: ReactNode;
  icon?: ReactNode;
  /** Shown with a tick. */
  selected?: boolean;
  hint?: ReactNode;
  onSelect: () => void;
}

/**
 * A small dropdown: the trigger opens a list of choices. With `multiple`, it
 * stays open so several can be toggled (e.g. Assignees).
 */
export function Menu({
  trigger,
  label,
  items,
  align = "start",
  multiple = false,
  disabled = false,
  triggerClassName = "",
  footer,
}: {
  trigger: ReactNode;
  /** What the trigger is, for screen readers ("Change status"). */
  label: string;
  items: MenuItem[];
  align?: "start" | "end";
  multiple?: boolean;
  disabled?: boolean;
  triggerClassName?: string;
  footer?: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  useDismiss(open, () => setOpen(false), root);

  return (
    <div ref={root} className="relative inline-flex" onClick={(event) => event.stopPropagation()}>
      <button
        type="button"
        aria-label={label}
        title={label}
        aria-haspopup="menu"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen((shown) => !shown)}
        className={`inline-flex items-center gap-1.5 rounded-md transition disabled:cursor-default ${
          disabled ? "" : "hover:bg-surface-muted"
        } ${triggerClassName}`}
      >
        {trigger}
      </button>
      {open && (
        <div
          role="menu"
          className={`absolute top-full z-40 mt-1 max-h-72 min-w-48 overflow-y-auto rounded-lg border border-line bg-surface p-1 text-sm shadow-lg ${
            align === "end" ? "right-0" : "left-0"
          }`}
        >
          {items.map((item) => (
            <button
              key={item.key}
              type="button"
              role={multiple ? "menuitemcheckbox" : "menuitemradio"}
              aria-checked={Boolean(item.selected)}
              onClick={() => {
                item.onSelect();
                if (!multiple) setOpen(false);
              }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-ink hover:bg-surface-muted focus:bg-surface-muted focus:outline-none"
            >
              {item.icon}
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.hint && <span className="text-xs text-ink-soft">{item.hint}</span>}
              <span className={`text-accent ${item.selected ? "" : "invisible"}`} aria-hidden>
                ✓
              </span>
            </button>
          ))}
          {footer}
        </div>
      )}
    </div>
  );
}

/** A centred dialog over the page. Escape or a click outside closes it. */
export function Dialog({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const panel = useRef<HTMLDivElement>(null);
  useDismiss(true, onClose, panel, "overlay");
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 px-4 py-[8vh]">
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`w-full ${wide ? "max-w-2xl" : "max-w-lg"} rounded-xl border border-line bg-surface shadow-2xl`}
      >
        <div className="flex items-center justify-between border-b border-line px-5 py-3">
          <h2 className="text-sm font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 text-ink-soft hover:bg-surface-muted hover:text-ink">
            <Icon name="close" />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

/** Two or more mutually exclusive choices shown side by side (List / Kanban, Open / Closed / All). */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: { value: T; label: ReactNode; title?: string }[];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-line bg-surface-muted p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          title={option.title}
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
          className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs transition ${
            value === option.value ? "bg-surface text-ink shadow-sm" : "text-ink-soft hover:text-ink"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** A pill that is on or off (e.g. "Blocked", "Archived" filters). */
export function Toggle({ on, onChange, children }: { on: boolean; onChange: (on: boolean) => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => onChange(!on)}
      className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs transition ${
        on ? "border-accent/50 bg-accent/10 text-accent" : "border-line text-ink-soft hover:text-ink"
      }`}
    >
      {children}
    </button>
  );
}

export const buttonStyles = {
  primary:
    "inline-flex items-center justify-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white shadow-sm transition hover:opacity-90 disabled:opacity-40",
  secondary:
    "inline-flex items-center justify-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-ink transition hover:bg-surface-muted disabled:opacity-40",
  ghost:
    "inline-flex items-center justify-center gap-1.5 rounded-md px-2 py-1 text-xs text-ink-soft transition hover:bg-surface-muted hover:text-ink disabled:opacity-40",
  danger:
    "inline-flex items-center justify-center gap-1.5 rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-500 transition hover:bg-red-500/10 disabled:opacity-40",
};

export const inputStyles =
  "w-full rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink outline-none placeholder:text-ink-soft focus:border-accent";
