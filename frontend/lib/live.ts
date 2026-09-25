import type { RealtimeChannel } from "@supabase/supabase-js";
import { supabase } from "./supabase";

// Must match backend/app/realtime.py.
const TOPIC = "tasks";
const EVENT = "changed";

export interface Change {
  taskIds: string[];
  projectIds: string[];
}

type Listener = (change: Change) => void;
type StatusListener = (live: boolean) => void;

// One channel for the whole page, shared by every component that listens.
const listeners = new Set<Listener>();
const statusListeners = new Set<StatusListener>();
let channel: RealtimeChannel | null = null;
let live = false;

function ids(value: unknown): string[] {
  return Array.isArray(value) ? (value as string[]) : [];
}

/**
 * Calls `onChange` with the ids of Tasks and Projects someone changed (here,
 * elsewhere, or through Claude). Events carry ids only; refetch through the API
 * to see what changed. `onStatus` hears whether the connection is live.
 * Returns an unsubscribe function.
 */
export function subscribeToChanges(onChange: Listener, onStatus?: StatusListener): () => void {
  listeners.add(onChange);
  if (onStatus) {
    statusListeners.add(onStatus);
    onStatus(live);
  }

  if (!channel) {
    channel = supabase
      .channel(TOPIC)
      .on("broadcast", { event: EVENT }, ({ payload }) => {
        const change = { taskIds: ids(payload?.task_ids), projectIds: ids(payload?.project_ids) };
        listeners.forEach((listener) => listener(change));
      })
      .subscribe((status) => {
        live = status === "SUBSCRIBED";
        statusListeners.forEach((listener) => listener(live));
      });
  }

  return () => {
    listeners.delete(onChange);
    if (onStatus) statusListeners.delete(onStatus);
    if (listeners.size === 0 && channel) {
      void supabase.removeChannel(channel);
      channel = null;
      live = false;
    }
  };
}
