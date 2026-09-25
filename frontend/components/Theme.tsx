"use client";

import { useLayoutEffect, useSyncExternalStore } from "react";
import { Segmented } from "./ui";
import { applyTheme, saveTheme, storedTheme, THEMES, type ThemeChoice } from "@/lib/theme";

const LABELS: Record<ThemeChoice, string> = { system: "System", light: "Light", dark: "Dark" };

// Told when the choice changes here; the storage event covers other tabs.
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

function choose(choice: ThemeChoice) {
  saveTheme(choice);
  applyTheme(choice);
  listeners.forEach((listener) => listener());
}

/**
 * Keeps <html> in step with the saved choice after the inline script's first
 * pass: when another tab changes it, and in development, where Strict Mode's
 * remount clears attributes React doesn't manage on <html>.
 */
export function ThemeSync() {
  useLayoutEffect(() => {
    const apply = () => applyTheme(storedTheme());
    apply();
    return subscribe(apply);
  }, []);
  return null;
}

/** Light, Dark, or follow the device. */
export function ThemePicker() {
  const theme = useSyncExternalStore(subscribe, storedTheme, () => "system" as const);
  return (
    <Segmented
      label="Theme"
      value={theme}
      onChange={choose}
      options={THEMES.map((value) => ({ value, label: LABELS[value] }))}
    />
  );
}
