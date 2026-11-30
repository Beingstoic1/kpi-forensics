import { NavLink, Route, Routes } from "react-router-dom";
import Inbox from "./pages/Inbox";
import Incident from "./pages/Incident";
import Evals from "./pages/Evals";
import How from "./pages/How";

const link = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-1.5 rounded-md text-sm ${isActive ? "bg-zinc-900 text-white" : "text-zinc-600 hover:text-zinc-900"}`;

export default function App() {
  return (
    <div className="min-h-screen">
      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2 font-semibold tracking-tight">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-indigo-600" />
            KPI Forensics
          </NavLink>
          <nav className="flex gap-1">
            <NavLink to="/" end className={link}>
              Inbox
            </NavLink>
            <NavLink to="/evals" className={link}>
              Evals
            </NavLink>
            <NavLink to="/how" className={link}>
              How it works
            </NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">
        <Routes>
          <Route path="/" element={<Inbox />} />
          <Route path="/incident/:id" element={<Incident />} />
          <Route path="/evals" element={<Evals />} />
          <Route path="/how" element={<How />} />
          <Route path="*" element={<p className="text-zinc-500">Page not found.</p>} />
        </Routes>
      </main>
      <footer className="mx-auto max-w-6xl px-4 pb-8 text-xs text-zinc-500">
        Synthetic data, seed 42. Every number on an incident page is a ledger value: hover it for its
        ev_id, formula and inputs.
      </footer>
    </div>
  );
}
