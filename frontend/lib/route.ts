"use client";

import { useEffect, useState } from "react";

/**
 * Where the web app is, kept in the URL hash so a reload (or a shared link)
 * lands in the same place:
 *   `#/`                            My tasks (the home page)
 *   `#/my-tasks/WEB-3`              …with a Task open beside it
 *   `#/projects`                    the Project list
 *   `#/WEB`                         a Project
 *   `#/WEB/WEB-3`                   …with one of its Tasks open
 *   `#/WEB/WEB-3/<entry id>`        …and one Activity entry picked out (from a Notification)
 */
export interface Route {
  page: "mine" | "projects" | "project";
  project: string | null;
  task: string | null;
  entry: string | null;
}

// Longer than any Project key, or with a hyphen, so never mistaken for one.
const PROJECTS = "projects";
const MINE = "my-tasks";

function read(): Route {
  const [first, task, entry] = window.location.hash
    .replace(/^#\/?/, "")
    .split("/")
    .map((part) => decodeURIComponent(part).trim());
  const open = { task: task ? task.toUpperCase() : null, entry: entry || null };
  if (!first || first.toLowerCase() === MINE) return { page: "mine", project: null, ...open };
  if (first.toLowerCase() === PROJECTS) return { page: "projects", project: null, task: null, entry: null };
  return { page: "project", project: first.toUpperCase(), ...open };
}

/** Where `navigate` can go: My tasks or a Project (each optionally with a Task open), or the Project list. */
export type Destination =
  | { page: "mine"; task?: string | null; entry?: string | null }
  | { page: "projects" }
  | { project: string; task?: string | null; entry?: string | null };

export function navigate(to: Destination): void {
  const parts =
    "project" in to
      ? [to.project, to.task, to.entry]
      : to.page === "mine"
        ? to.task
          ? [MINE, to.task, to.entry]
          : []
        : [PROJECTS];
  const path = parts.filter((part): part is string => Boolean(part)).map(encodeURIComponent);
  window.location.hash = `/${path.join("/")}`;
}

export function useRoute(): [Route, typeof navigate] {
  const [route, setRoute] = useState<Route>({ page: "mine", project: null, task: null, entry: null });

  useEffect(() => {
    const sync = () => setRoute(read());
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  return [route, navigate];
}
