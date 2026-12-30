import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { APP_NAME } from "@/lib/app";
import { ConnectionSteps, CopyText } from "./guide-controls";

export const metadata: Metadata = {
  title: `MCP guide · ${APP_NAME}`,
  description: "Connect Claude or another MCP client to Task Manager and try your first task prompts.",
};

const guestOnly = process.env.NEXT_PUBLIC_GUEST_ONLY === "true";
const server = process.env.PUBLIC_URL || process.env.NEXT_PUBLIC_API_URL ||
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

const prompts = [
  {
    title: "Test the connection",
    prompt: "Use Task Manager to list my projects and their keys. Don’t change anything.",
    hint: "Compare the result with All projects. An empty list is normal in a new workspace.",
  },
  {
    title: "Plan your day",
    prompt: "Check my tasks in Task Manager. Group them by overdue, due today and upcoming. What should I tackle first?",
  },
  {
    title: "Create a task",
    prompt: "Ask me which project to use. Then create a task called “Review launch notes” in Task Manager, assign it to me and set it due tomorrow. Show me its ID.",
    hint: "This adds a real task. Refresh the board and open the returned ID to check its activity.",
  },
];

const help = [
  {
    question: "What can my assistant do?",
    reference: "https://github.com/AakashKathait/todo-app-mcp#mcp-surface",
    answer: "The 17 tools can read projects, tasks and members, show workload, create projects, edit or archive tasks, manage checklists and dependencies, and write comments. Changes are recorded under your name. Permanent deletion and member administration stay in the web app.",
  },
  {
    question: "Why can’t I see my tasks?",
    answer: "Make sure the connector is enabled in the chat and you signed in with the same account you use here. My tasks shows work assigned to you. Ask for a project by name to see the rest of the team’s tasks. Guest board edits stay in your browser.",
  },
  {
    question: "Why won’t the connector sign in?",
    answer: "Copy the full server URL ending in /mcp. Start Connect again from your client if the sign-in link expired. If you see a membership error, ask a workspace admin to invite your email address. If custom connectors are missing, check your plan or organization settings.",
  },
  {
    question: "How do I disconnect?",
    answer: "In Claude, open Settings → Connectors, choose Task Manager and select Disconnect. In other clients, remove the server from the MCP settings. Changes already made to your workspace will remain.",
  },
];

export default function McpGuide() {
  return (
    <main className="mx-auto max-w-5xl px-4 pb-14 text-sm leading-relaxed sm:px-8">
      <nav aria-label="Guide navigation" className="flex items-center justify-between gap-3 border-b border-line py-5">
        <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
          <span aria-hidden className="grid size-7 place-items-center rounded-lg bg-accent text-xs font-bold text-white dark:text-black">TM</span>
          {APP_NAME}
        </Link>
        <Link href={guestOnly ? "/demo" : "/"} className="flex items-center gap-1 text-ink-soft hover:text-ink">
          {guestOnly ? "Guest board" : "Open app"} <Icon name="chevron" />
        </Link>
      </nav>

      <header className="py-7 sm:py-9">
        <p className="flex items-center gap-2 font-medium text-accent"><Icon name="link" /> MCP guide</p>
        <h1 className="mt-2 text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">Manage tasks from chat</h1>
        <p className="mt-3 max-w-2xl text-base text-ink-soft">
          The Model Context Protocol (MCP) lets Claude and other AI assistants work with your Task Manager projects.
          You can check deadlines, add tasks and update the board from a conversation.
        </p>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[1.25fr_1fr] lg:gap-8">
        <section aria-labelledby="connect" className="min-w-0 rounded-2xl border border-line bg-surface p-5 shadow-sm sm:p-7">
          <h2 id="connect" className="text-xl font-semibold tracking-tight">Connect your assistant</h2>
          <p className="mt-2 text-ink-soft">
            {guestOnly ? "This deployment is a guest demo. Follow these steps on a workspace with MCP enabled." : (
              <>You need a <Link href="/" className="font-medium text-accent hover:underline">workspace account</Link>. The guest board uses sample tasks and can’t connect.</>
            )}
          </p>
          <ConnectionSteps guestOnly={guestOnly} origin={server ? new URL(server).origin : ""} />
        </section>

        <section aria-labelledby="prompts" className="min-w-0 lg:pt-1">
          <h2 id="prompts" className="text-xl font-semibold tracking-tight">Try a prompt</h2>
          <p className="mb-4 mt-1 text-ink-soft">Paste one into a chat with Task Manager enabled.</p>
          <div className="space-y-3">
            {prompts.map(({ title, prompt, hint }) => (
              <article key={title} className="rounded-xl border border-line bg-surface p-4 sm:px-5">
                <h3 className="font-semibold">{title}</h3>
                <CopyText text={prompt} label={title} />
                {hint && <p className="mt-3 border-t border-line pt-3 text-xs leading-relaxed text-ink-soft">{hint}</p>}
              </article>
            ))}
          </div>
        </section>
      </div>

      <section className="mt-9" aria-labelledby="help">
        <h2 id="help" className="mb-3 text-xl font-semibold tracking-tight">Help &amp; permissions</h2>
        <div className="divide-y divide-line rounded-xl border border-line bg-surface">
          {help.map(({ question, answer, reference }) => (
            <details key={question} className="group px-5">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 py-4 font-medium [&::-webkit-details-marker]:hidden">
                {question}<Icon name="chevron" className="text-ink-soft group-open:rotate-90" />
              </summary>
              <p className="max-w-3xl pb-5 text-ink-soft">
                {answer} {reference && <a className="text-accent underline" href={reference}>See all 17 tools on GitHub</a>}
              </p>
            </details>
          ))}
        </div>
      </section>
    </main>
  );
}
