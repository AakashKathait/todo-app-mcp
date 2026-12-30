"use client";

import Link from "next/link";
import { Icon, type IconName } from "./icons";
import { APP_NAME } from "@/lib/app";
import { isAdmin } from "@/lib/membership";
import { navigate, type Route } from "@/lib/route";
import type { Member, Project } from "@/lib/types";

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : name.slice(0, 2)).toUpperCase();
}

function NavItem({
  icon,
  label,
  active = false,
  badge,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  active?: boolean;
  badge?: number;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={`flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-sm transition ${
        active ? "bg-surface text-ink shadow-sm" : "text-ink-soft hover:bg-surface hover:text-ink"
      }`}
    >
      {icon}
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {badge ? (
        <span className="rounded-full bg-accent px-1.5 text-[10px] font-semibold tabular-nums text-white">{badge}</span>
      ) : null}
    </button>
  );
}

const icon = (name: IconName) => <Icon name={name} className="size-4" />;

/**
 * The way around the Workspace: My tasks, Notifications, every Project, and
 * (for Admins) Members. On small screens it slides in from the left.
 */
export default function Sidebar({
  me,
  projects,
  archivedCount,
  route,
  unread,
  notificationsOpen,
  onNewTask,
  onNewProject,
  onNotifications,
  onMembers,
  onProfile,
  onSignOut,
}: {
  me: Member;
  projects: Project[];
  archivedCount: number;
  route: Route;
  unread: number;
  notificationsOpen: boolean;
  onNewTask: () => void;
  onNewProject: () => void;
  onNotifications: () => void;
  onMembers: () => void;
  onProfile: () => void;
  onSignOut: () => void;
}) {
  return (
    <nav aria-label="Workspace" className="flex h-full w-60 flex-col gap-4 bg-surface-muted px-3 py-3">
      <div className="flex items-center gap-2 px-1">
        <span className="grid size-7 place-items-center rounded-lg bg-accent text-xs font-bold text-white" aria-hidden>
          TM
        </span>
        <span className="text-sm font-semibold tracking-tight text-ink">{APP_NAME}</span>
      </div>

      <button
        onClick={onNewTask}
        className="flex items-center justify-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm text-ink shadow-sm transition hover:border-accent/60"
      >
        <Icon name="plus" className="size-4" /> New task
      </button>

      <div className="flex flex-col gap-0.5">
        <NavItem icon={icon("inbox")} label="My tasks" active={route.page === "mine"} onClick={() => navigate({ page: "mine" })} />
        <NavItem
          icon={icon("bell")}
          label="Notifications"
          badge={unread}
          active={notificationsOpen}
          onClick={onNotifications}
        />
        <NavItem icon={icon("folder")} label="All projects" active={route.page === "projects"} onClick={() => navigate({ page: "projects" })} />
      </div>

      <div className="flex min-h-0 flex-1 flex-col gap-0.5">
        <div className="flex items-center justify-between px-2 pb-1 text-[11px] font-medium uppercase tracking-wide text-ink-soft">
          Projects
          <button onClick={onNewProject} aria-label="New project" title="New project" className="rounded p-0.5 hover:bg-surface hover:text-ink">
            <Icon name="plus" className="size-3.5" />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {projects.map((project) => (
            <NavItem
              key={project.id}
              icon={
                <span className="grid h-4 min-w-7 place-items-center rounded bg-surface px-1 font-mono text-[9px] text-ink-soft ring-1 ring-line">
                  {project.key}
                </span>
              }
              label={project.name}
              active={route.page === "project" && route.project === project.key}
              onClick={() => navigate({ project: project.key })}
            />
          ))}
          {projects.length === 0 && <p className="px-2 text-xs text-ink-soft">No projects yet.</p>}
          {archivedCount > 0 && (
            <button onClick={() => navigate({ page: "projects" })} className="px-2 py-1 text-xs text-ink-soft hover:text-ink">
              {archivedCount} archived…
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-col gap-0.5 border-t border-line pt-3">
        <Link
          href="/mcp-guide"
          className="flex items-center gap-2.5 rounded-md px-2 py-2 text-sm text-ink-soft transition hover:bg-surface hover:text-ink"
        >
          {icon("link")} MCP guide
        </Link>
        {isAdmin(me) && <NavItem icon={icon("users")} label="Members" onClick={onMembers} />}
        <button
          onClick={onProfile}
          className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-sm text-ink-soft transition hover:bg-surface hover:text-ink"
          title="Your profile and timezone"
        >
          <span className="grid size-5 place-items-center rounded-full bg-accent/15 text-[9px] font-semibold text-accent">
            {initials(me.display_name)}
          </span>
          <span className="min-w-0 flex-1 truncate text-ink">{me.display_name}</span>
          {isAdmin(me) && <span className="text-[10px] uppercase text-accent">Admin</span>}
        </button>
        <NavItem icon={icon("logout")} label="Sign out" onClick={onSignOut} />
      </div>
    </nav>
  );
}
