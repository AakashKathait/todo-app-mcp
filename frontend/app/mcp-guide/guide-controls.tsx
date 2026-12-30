"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/icons";

export function CopyText({ text, label, code = false }: { text: string; label: string; code?: boolean }) {
  const [status, setStatus] = useState<"idle" | "copied" | "manual">("idle");
  const content = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (status !== "copied") return;
    const timer = setTimeout(() => setStatus("idle"), 2200);
    return () => clearTimeout(timer);
  }, [status]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setStatus("copied");
    } catch {
      const selection = window.getSelection();
      if (selection && content.current) selection.selectAllChildren(content.current);
      setStatus("manual");
    }
  }

  return (
    <div className="mt-2">
      <div className={code
        ? "flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface-muted p-2 pl-3"
        : "flex items-start gap-2"}>
        <span ref={content} className={`select-all [overflow-wrap:anywhere] ${code ? "min-w-0 flex-[1_1_15rem] font-mono text-xs leading-5" : "min-w-0 flex-1"}`}>
          {text}
        </span>
        <button
          type="button"
          onClick={copy}
          aria-label={`Copy ${label}`}
          title={`Copy ${label}`}
          className={`inline-flex min-h-10 min-w-10 shrink-0 items-center justify-center gap-1.5 rounded-lg text-xs font-medium transition ${code
            ? "bg-accent px-3 text-white hover:opacity-90 dark:text-black"
            : "-mt-1.5 -mr-1 text-accent hover:bg-accent/10"}`}
        >
          <Icon name={status === "copied" ? "check" : "copy"} />
          {code && (status === "copied" ? "Copied" : "Copy")}
        </button>
      </div>
      <p role="status" className={status === "manual" ? "mt-1 text-xs text-ink-soft" : "sr-only"}>
        {status === "manual" ? "Select the text and choose Copy on your device." : status === "copied" ? "Copied to clipboard" : ""}
      </p>
    </div>
  );
}

const clients = ["Claude", "Claude Code", "Other apps"] as const;

function Step({ number, title, children }: { number: number; title: string; children: React.ReactNode }) {
  return (
    <li className="grid grid-cols-[1.65rem_minmax(0,1fr)] gap-3">
      <span aria-hidden className="grid size-6 place-items-center rounded-full bg-accent/10 text-xs font-semibold text-accent">{number}</span>
      <div>
        <h3 className="font-semibold">{title}</h3>
        <div className="mt-1 text-ink-soft [&_strong]:font-medium [&_strong]:text-ink">{children}</div>
      </div>
    </li>
  );
}

export function ConnectionSteps({ guestOnly, origin }: { guestOnly: boolean; origin: string }) {
  const [client, setClient] = useState<(typeof clients)[number]>("Claude");
  const [base, setBase] = useState(origin);
  useEffect(() => {
    if (!origin) setBase(window.location.origin);
  }, [origin]);

  const cli = client === "Claude Code";
  const endpoint = base + "/mcp";

  return (
    <>
      <div role="group" aria-label="Choose your assistant" className="my-5 flex flex-wrap gap-1 rounded-lg bg-surface-muted p-1">
        {clients.map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={client === name}
            onClick={() => setClient(name)}
            className="min-h-10 flex-1 whitespace-nowrap rounded-md px-2 text-xs font-medium text-ink-soft transition hover:text-ink aria-pressed:bg-surface aria-pressed:text-ink aria-pressed:shadow-sm sm:text-sm"
          >
            {name}
          </button>
        ))}
      </div>
      <ol className="space-y-5">
        <Step number={1} title={cli ? "Add the server in your terminal" : "Add a custom connector"}>
          {client === "Claude" ? (
            <p>On <a href="https://claude.ai" target="_blank" rel="noopener noreferrer" className="text-accent underline">claude.ai</a> or Claude Desktop, open <strong>Settings → Connectors → Add custom connector</strong>. Name it <strong>Task Manager</strong>.</p>
          ) : cli ? (
            <p>Open your project folder in a terminal and run this command to add the HTTP server.</p>
          ) : (
            <p>In your app’s MCP settings, add a remote server named <strong>Task Manager</strong>. Choose <strong>Streamable HTTP</strong> and <strong>OAuth</strong>. Your client must support dynamic registration.</p>
          )}
          <div className="mt-3 text-ink">
            {guestOnly ? (
              <p className="rounded-lg bg-surface-muted p-3 text-xs">The server address appears here on a connected deployment.</p>
            ) : !base ? (
              <p role="status">Loading server address…</p>
            ) : cli ? (
              <CopyText key="cli" code label="Claude Code command" text={`claude mcp add --transport http task-manager ${endpoint}`} />
            ) : (
              <>
                <p className="text-xs font-medium">MCP server URL</p>
                <CopyText code label="server URL" text={endpoint} />
              </>
            )}
          </div>
        </Step>
        <Step number={2} title="Connect your account">
          {cli ? (
            <p>Start Claude Code, enter <strong>/mcp</strong>, select <strong>task-manager</strong> and choose <strong>Authenticate</strong>.</p>
          ) : (
            <p>Paste the URL into the server field, save the connector and choose <strong>Connect</strong>. Leave optional client credentials blank.</p>
          )}
        </Step>
        <Step number={3} title="Review access">
          <p>Sign in with your Task Manager account. Check the app name and your email before choosing <strong>Allow</strong>. The assistant can read and change shared tasks as you.</p>
        </Step>
        <Step number={4} title="Send your first request">
          <p>Return to {cli ? "Claude Code" : "your chat"}, enable Task Manager if prompted and try the first example. Review tool requests before approving changes.</p>
        </Step>
      </ol>
    </>
  );
}
