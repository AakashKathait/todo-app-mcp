"use client";

import { useEffect, useState } from "react";

/**
 * Where the web app is, kept in the URL hash so a reload (or a shared link)
 * lands in the same place:
 *   `#/`                      My tasks (the home page)
 *   `#/projects`              the Project list
 *   `#/WEB`                   a Project
 *   `#/WEB/WEB-3`             …with one of its Tasks open
 *   `#/WEB/WEB-3/<entry id>`  …and one Activity entry picked out (from a Notification)
 */
export interface Route {
  page: "mine" | "projects" | "project";
  project: string | null;
  task: string | null;
  entry: string | null;
}

const PROJECTS = "projects"; // longer than any Project key, so never mistaken for one

function read(): Route {
  const [first, task, entry] = window.location.hash
    .replace(/^#\/?/, "")
    .split("/")
    .map((part) => decodeURIComponent(part).trim());
  if (!first) return { page: "mine", project: null, task: null, entry: null };
  if (first.toLowerCase() === PROJECTS) return { page: "projects", project: null, task: null, entry: null };
  return { page: "project", project: first.toUpperCase(), task: task ? task.toUpperCase() : null, entry: entry || null };
}

/** Where `navigate` can go: My tasks, the Project list, or a Project (and one of its Tasks, and an entry). */
export type Destination =
  | { page: "mine" }
  | { page: "projects" }
  | { project: string; task?: string | null; entry?: string | null };

export function navigate(to: Destination): void {
  if ("project" in to) {
    const path = [to.project, to.task, to.entry].filter((part): part is string => Boolean(part));
    window.location.hash = `/${path.map(encodeURIComponent).join("/")}`;
  } else {
    window.location.hash = to.page === "mine" ? "/" : `/${PROJECTS}`;
  }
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
