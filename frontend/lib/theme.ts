/**
 * The colour theme: Light, Dark, or System (follow the device). Kept per
 * browser in localStorage. An explicit choice is set as data-theme on <html>;
 * System leaves the attribute off so the stylesheet's prefers-color-scheme
 * rule decides, and follows the device if it switches while the page is open.
 */

export type ThemeChoice = "system" | "light" | "dark";

export const THEMES: ThemeChoice[] = ["system", "light", "dark"];

const KEY = "theme";

/** Storage can be missing or blocked, so fall back to System. */
export function storedTheme(): ThemeChoice {
  try {
    const value = window.localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch {
    return "system";
  }
}

export function applyTheme(choice: ThemeChoice) {
  if (choice === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", choice);
}

export function saveTheme(choice: ThemeChoice) {
  try {
    if (choice === "system") window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, choice);
  } catch {
    // Not remembered, but still applied for this visit.
  }
}

/**
 * Runs in <head> while the HTML is parsed, before the first paint, so a saved
 * choice never flashes the other theme first. Mirrors storedTheme and applyTheme.
 */
export const THEME_SCRIPT = `(function(){try{var t=localStorage.getItem("${KEY}");if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}})()`;
