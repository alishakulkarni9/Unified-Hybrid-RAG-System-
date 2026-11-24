// Light / dark theme: a class on <html>, persisted in localStorage (default: the OS preference).
export type Theme = "light" | "dark";
const KEY = "uia-theme";

export function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch { /* storage unavailable */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function applyTheme(t: Theme): void {
  document.documentElement.classList.toggle("dark", t === "dark");
  document.documentElement.style.colorScheme = t;
  try { localStorage.setItem(KEY, t); } catch { /* storage unavailable */ }
}
