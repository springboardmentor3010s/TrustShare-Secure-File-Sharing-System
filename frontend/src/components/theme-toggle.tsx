"use client";

import { Sun, Moon, Monitor } from "lucide-react";
import { useTheme } from "next-themes";

export function ThemeToggle() {
  const { setTheme } = useTheme();

  return (
    <div
      className="flex items-center gap-1 rounded-lg border
                 border-border bg-surface p-1"
    >
      <button
        type="button"
        onClick={() => setTheme("light")}
        title="Light mode"
        aria-label="Light mode"
        className="rounded-md p-2 hover:bg-active"
      >
        <Sun size={17} />
      </button>

      <button
        type="button"
        onClick={() => setTheme("dark")}
        title="Dark mode"
        aria-label="Dark mode"
        className="rounded-md p-2 hover:bg-active"
      >
        <Moon size={17} />
      </button>

      <button
        type="button"
        onClick={() => setTheme("system")}
        title="System theme"
        aria-label="System theme"
        className="rounded-md p-2 hover:bg-active"
      >
        <Monitor size={17} />
      </button>
    </div>
  );
}
