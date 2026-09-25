"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "./icons";
import MembersPanel from "./MembersPanel";
import MyTasks from "./MyTasks";
import NewTaskDialog from "./NewTaskDialog";
import NotificationsPanel from "./NotificationsPanel";
import ProfilePanel from "./ProfilePanel";
import ProjectPage from "./ProjectPage";
import ProjectsIndex, { NewProjectDialog } from "./ProjectsIndex";
import Sidebar from "./Sidebar";
import TaskPanel from "./TaskPanel";
import { buttonStyles, Dialog, useDismiss } from "./ui";
import { api, ApiError } from "@/lib/api";
import { APP_NAME } from "@/lib/app";
import { subscribeToChanges } from "@/lib/live";
import { useRoute } from "@/lib/route";
import type { Member, Project, ProjectCreate, TaskStats } from "@/lib/types";

type Overlay = "new-task" | "new-project" | "members" | "profile" | "notifications";

/**
 * The signed-in app: a sidebar for getting around, the page the URL names (My
 * tasks, the Project list, or a Project), and the open Task beside it. It
 * holds what every page shares: the Projects, the active Members, and the
 * unread Notification count, all kept live.
 */
export default function Workspace({
  me,
  onMemberChanged,
  onSignOut,
}: {
  me: Member;
  onMemberChanged: (member: Member) => void;
  onSignOut: () => void;
}) {
  const [route, go] = useRoute();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [archived, setArchived] = useState<Project[]>([]);
  const [stats, setStats] = useState<TaskStats | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [unread, setUnread] = useState(0);
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const popover = useRef<HTMLDivElement>(null);
  useDismiss(overlay === "notifications", () => setOverlay(null), popover);

  const load = useCallback(async () => {
    try {
      const [active, old, workspaceStats, people, { unread: count }] = await Promise.all([
        api.listProjects(),
        api.listProjects({ archived: true }),
        api.stats(),
        api.listMembers({ active: true }),
        api.unreadCount(),
      ]);
      setProjects(active);
      setArchived(old);
      setStats(workspaceStats);
      setMembers(people);
      setUnread(count);
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't load the workspace.");
    }
  }, []);

  useEffect(() => {
    void load();
    return subscribeToChanges(() => void load());
  }, [load]);

  // On small screens the sidebar is a drawer: going somewhere closes it.
  useEffect(() => setSidebarOpen(false), [route.page, route.project, route.task]);

  // A link may name a Task by an Identifier alias (it moved, or its Project was
  // re-keyed since): follow it to where the Task is now.
  const [unresolved, setUnresolved] = useState<string | null>(null);
  useEffect(() => {
    if (route.page !== "project" || !route.task || !projects) return;
    let cancelled = false;
    api
      .getTask(route.task)
      .then((task) => {
        if (cancelled) return;
        const home = [...projects, ...archived].find((project) => project.id === task.project_id);
        if (home && (home.key !== route.project || task.identifier !== route.task)) {
          go({ project: home.key, task: task.identifier, entry: route.entry });
        }
      })
      .catch(() => !cancelled && setUnresolved(route.task));
    return () => {
      cancelled = true;
    };
  }, [route.page, route.task, route.project, route.entry, projects, archived, go]);

  const createProject = async (payload: ProjectCreate) => {
    const project = await api.createProject(payload);
    setOverlay(null);
    await load();
    go({ project: project.key });
  };

  const closeTask = () =>
    route.page === "project" && route.project ? go({ project: route.project }) : go({ page: "mine" });

  const current =
    route.page === "project" ? [...(projects ?? []), ...archived].find((project) => project.key === route.project) : undefined;

  let page: React.ReactNode;
  if (route.page === "mine") {
    page = <MyTasks me={me} openTask={route.task} onNewTask={() => setOverlay("new-task")} />;
  } else if (route.page === "projects") {
    page = <ProjectsIndex projects={projects} archived={archived} stats={stats} onNewProject={() => setOverlay("new-project")} />;
  } else if (current) {
    page = (
      <ProjectPage
        key={current.id}
        project={current}
        projects={projects ?? []}
        me={me}
        members={members}
        openTask={route.task}
        go={go}
        onProjectsChanged={load}
        onNewTask={() => setOverlay("new-task")}
      />
    );
  } else if (projects && (!route.task || unresolved === route.task)) {
    page = (
      <div className="flex flex-col items-center gap-3 px-4 py-20 text-center text-sm text-ink-soft">
        {route.task ? `Nothing is called ${route.task}.` : `No project has the key ${route.project}.`}
        <button onClick={() => go({ page: "projects" })} className={buttonStyles.secondary}>
          See all projects
        </button>
      </div>
    );
  } else {
    page = <p className="py-20 text-center text-sm text-ink-soft">{route.task ? `Finding ${route.task}…` : "Loading…"}</p>;
  }

  const sidebar = (
    <Sidebar
      me={me}
      projects={projects ?? []}
      archivedCount={archived.length}
      route={route}
      unread={unread}
      notificationsOpen={overlay === "notifications"}
      onNewTask={() => setOverlay("new-task")}
      onNewProject={() => setOverlay("new-project")}
      onNotifications={() => setOverlay("notifications")}
      onMembers={() => setOverlay("members")}
      onProfile={() => setOverlay("profile")}
      onSignOut={onSignOut}
    />
  );

  return (
    <div className="flex h-dvh overflow-hidden bg-surface">
      {/* The sidebar: always there on wide screens, a drawer on small ones. */}
      <div className="hidden border-r border-line md:block">{sidebar}</div>
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 md:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setSidebarOpen(false)} aria-hidden />
          <div className="absolute inset-y-0 left-0 shadow-2xl">{sidebar}</div>
        </div>
      )}

      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex items-center gap-2 border-b border-line px-3 py-2 md:hidden">
          <button onClick={() => setSidebarOpen(true)} aria-label="Open the menu" className={buttonStyles.ghost}>
            <Icon name="menu" />
          </button>
          <span className="text-sm font-semibold">{APP_NAME}</span>
          <button onClick={() => setOverlay("notifications")} aria-label={`Notifications, ${unread} unread`} className={`${buttonStyles.ghost} ml-auto`}>
            <Icon name="bell" />
            {unread > 0 && <span className="rounded-full bg-accent px-1.5 text-[10px] font-semibold text-white">{unread}</span>}
          </button>
        </div>
        {error && <p className="border-b border-red-500/30 bg-red-500/8 px-4 py-2 text-xs text-red-500">{error}</p>}
        <div className="min-h-0 flex-1 overflow-y-auto">{page}</div>
      </main>

      {route.task && (route.page === "mine" || current) && (
        <TaskPanel
          key={route.task}
          taskRef={route.task}
          entry={route.entry}
          me={me}
          members={members}
          projects={projects ?? []}
          onClose={closeTask}
        />
      )}

      {overlay === "notifications" && (
        <div
          ref={popover}
          className="fixed inset-x-2 top-14 z-40 max-h-[70vh] overflow-y-auto rounded-xl shadow-2xl md:left-[15.5rem] md:right-auto md:top-16 md:w-[26rem]"
        >
          <NotificationsPanel
            onCountChanged={setUnread}
            onClose={() => setOverlay(null)}
            onOpen={({ task, activity }) => {
              setOverlay(null);
              go({ project: task.project_key, task: task.identifier, entry: activity.id });
            }}
          />
        </div>
      )}
      {overlay === "new-task" && projects && (
        <NewTaskDialog
          projects={projects}
          project={current && !current.archived_at ? current : undefined}
          members={members}
          me={me}
          onClose={() => setOverlay(null)}
          onCreated={(task) => {
            setOverlay(null);
            go(route.page === "mine" ? { page: "mine", task: task.identifier } : { project: task.project_key, task: task.identifier });
          }}
        />
      )}
      {overlay === "new-project" && <NewProjectDialog onCreate={createProject} onClose={() => setOverlay(null)} />}
      {overlay === "members" && (
        <Dialog title="Members" onClose={() => setOverlay(null)} wide>
          <MembersPanel me={me} />
        </Dialog>
      )}
      {overlay === "profile" && (
        <Dialog title="Your profile" onClose={() => setOverlay(null)}>
          <ProfilePanel
            member={me}
            onSaved={(updated) => {
              onMemberChanged(updated);
              setOverlay(null);
            }}
            onClose={() => setOverlay(null)}
          />
        </Dialog>
      )}
    </div>
  );
}
