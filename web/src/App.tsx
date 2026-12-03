import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import Home from "./pages/Home";
import Inbox from "./pages/Inbox";
import Incident from "./pages/Incident";
import Evals from "./pages/Evals";
import How from "./pages/How";
import { REPO_URL } from "./data";
import { useTheme } from "./theme";
import { IconGithub, IconLogo, IconMonitor, IconMoon, IconSun } from "./components/Icons";

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-2 py-1.5 text-sm transition sm:px-3 ${isActive ? "bg-surface2 font-medium text-ink" : "text-ink2 hover:text-ink"}`;

export default function App() {
  const [theme, nextTheme] = useTheme();
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  const ThemeIcon = theme === "dark" ? IconMoon : theme === "light" ? IconSun : IconMonitor;
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-line backdrop-blur" style={{ background: "color-mix(in srgb, var(--bg) 88%, transparent)" }}>
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
          <NavLink to="/" className="flex flex-none items-center gap-2.5 whitespace-nowrap font-semibold tracking-tight">
            <IconLogo />
            <span className="hidden sm:inline">KPI Forensics</span>
          </NavLink>
          <nav className="flex min-w-0 items-center gap-0.5 whitespace-nowrap">
            <NavLink to="/inbox" className={link}>
              Incidents
            </NavLink>
            <NavLink to="/evals" className={link}>
              Evals
            </NavLink>
            <NavLink to="/how" className={link}>
              <span className="sm:hidden">How</span>
              <span className="hidden sm:inline">How it works</span>
            </NavLink>
            <button
              onClick={nextTheme}
              className="ml-1 rounded-lg p-2 text-ink2 transition hover:bg-surface2 hover:text-ink"
              title={`Theme: ${theme} (click to change)`}
              aria-label={`Theme: ${theme}. Click to change.`}
            >
              <ThemeIcon />
            </button>
            <a href={REPO_URL} className="rounded-lg p-2 text-ink2 transition hover:bg-surface2 hover:text-ink" aria-label="Source on GitHub" title="Source on GitHub">
              <IconGithub />
            </a>
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/inbox" element={<Inbox />} />
          <Route path="/incident/:id" element={<Incident />} />
          <Route path="/evals" element={<Evals />} />
          <Route path="/how" element={<How />} />
          <Route path="*" element={<p className="text-ink2">Page not found.</p>} />
        </Routes>
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-5 text-xs text-ink3">
          <span>Synthetic fintech data (seed 42), IEEE-CIS real payments, and the public PaySim and Sparkov sets. Every number on an incident page is a ledger value: hover it.</span>
          <a href={REPO_URL} className="hover:text-ink">
            Source on GitHub
          </a>
        </div>
      </footer>
    </div>
  );
}
