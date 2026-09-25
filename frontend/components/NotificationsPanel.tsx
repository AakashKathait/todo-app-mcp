"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { STATUS_LABELS } from "@/lib/labels";
import type { Notification, TaskStatus } from "@/lib/types";

/** What happened, after the Actor's name: "assigned you to WEB-3". */
function describe(notification: Notification): string {
  const { identifier } = notification.task;
  switch (notification.kind) {
    case "assigned":
      return `assigned you to ${identifier}`;
    case "commented":
      return `commented on ${identifier}`;
    case "mentioned":
      return `mentioned you on ${identifier}`;
    case "blocker_cleared":
      return `cleared a blocker of ${identifier}, so it can go ahead`;
    case "status_changed":
      return `set ${identifier} to ${STATUS_LABELS[notification.activity.after as TaskStatus] ?? notification.activity.after}`;
  }
}

/**
 * The signed-in Member's Notifications, newest first. Opening one marks it
 * read and goes to its Task, with the Activity entry that caused it picked out.
 */
export default function NotificationsPanel({
  onOpen,
  onCountChanged,
  onClose,
}: {
  onOpen: (notification: Notification) => void;
  onCountChanged: (unread: number) => void;
  onClose: () => void;
}) {
  const [notifications, setNotifications] = useState<Notification[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setNotifications(await api.listNotifications());
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't load notifications.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const markRead = async (ids?: string[]) => {
    try {
      onCountChanged((await api.markRead(ids)).unread);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't mark them read.");
    }
  };

  const open = (notification: Notification) => {
    if (!notification.read_at) void markRead([notification.id]);
    onOpen(notification);
  };

  const unread = notifications?.filter((notification) => !notification.read_at).length ?? 0;

  return (
    <section className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4 text-xs">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium">Notifications</h2>
        <div className="flex gap-3 text-ink-soft">
          {unread > 0 && (
            <button onClick={() => void markRead()} className="hover:text-ink">
              Mark all read
            </button>
          )}
          <button onClick={onClose} className="hover:text-ink">
            Close
          </button>
        </div>
      </div>

      {error && <p className="text-red-500">{error}</p>}
      {!notifications && !error && <p className="text-ink-soft">Loading…</p>}
      {notifications?.length === 0 && (
        <p className="text-ink-soft">Nothing yet. You&apos;ll hear here when you&apos;re assigned, or when a task of yours changes.</p>
      )}

      <ul className="flex flex-col">
        {notifications?.map((notification) => (
          <li key={notification.id}>
            <button
              onClick={() => open(notification)}
              className="flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface-muted"
            >
              <span
                className={`mt-1.5 size-1.5 shrink-0 rounded-full ${notification.read_at ? "bg-transparent" : "bg-accent"}`}
                aria-label={notification.read_at ? undefined : "unread"}
              />
              <span className="min-w-0 flex-1">
                <span className={notification.read_at ? "text-ink-soft" : "text-ink"}>
                  {notification.activity.actor.display_name} {describe(notification)}
                </span>
                {notification.activity.source === "claude" && (
                  <span className="ml-1 rounded bg-accent/12 px-1 py-px text-[10px] text-accent">via Claude</span>
                )}
                <span className="block truncate text-ink-soft">{notification.task.title}</span>
              </span>
              <span className="shrink-0 text-[10px] text-ink-soft">
                {new Date(notification.created_at).toLocaleDateString()}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
