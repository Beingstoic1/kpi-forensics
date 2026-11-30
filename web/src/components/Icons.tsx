type P = { className?: string };
const base = "h-4 w-4 flex-none";
const svg = (d: React.ReactNode, className?: string) => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className={className ?? base} aria-hidden="true">
    {d}
  </svg>
);
export const IconLogo = ({ className }: P) => (
  <svg viewBox="0 0 32 32" className={className ?? "h-7 w-7"} aria-hidden="true">
    <rect width="32" height="32" rx="8" fill="var(--accent)" />
    <path d="M8 21l5-6 4 4 7-9" stroke="white" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);
export const IconSun = ({ className }: P) => svg(<><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>, className);
export const IconMoon = ({ className }: P) => svg(<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />, className);
export const IconMonitor = ({ className }: P) => svg(<><rect x="2" y="4" width="20" height="13" rx="2" /><path d="M8 21h8M12 17v4" /></>, className);
export const IconGithub = ({ className }: P) => (
  <svg viewBox="0 0 24 24" className={className ?? base} fill="currentColor" aria-hidden="true">
    <path d="M12 .5a11.5 11.5 0 0 0-3.6 22.4c.6.1.8-.3.8-.6v-2c-3.2.7-3.9-1.5-3.9-1.5-.5-1.3-1.3-1.7-1.3-1.7-1-.7.1-.7.1-.7 1.2.1 1.8 1.2 1.8 1.2 1 1.8 2.8 1.3 3.5 1 .1-.8.4-1.3.7-1.6-2.6-.3-5.3-1.3-5.3-5.7 0-1.3.5-2.3 1.2-3.1-.1-.3-.5-1.5.1-3.2 0 0 1-.3 3.3 1.2a11.4 11.4 0 0 1 6 0C17.3 4.7 18.3 5 18.3 5c.6 1.7.2 2.9.1 3.2.8.8 1.2 1.9 1.2 3.1 0 4.4-2.7 5.4-5.3 5.7.4.4.8 1.1.8 2.2v3.2c0 .3.2.7.8.6A11.5 11.5 0 0 0 12 .5z" />
  </svg>
);
export const IconArrow = ({ className }: P) => svg(<path d="M5 12h14M13 6l6 6-6 6" />, className);
export const IconCheck = ({ className }: P) => svg(<path d="M20 6 9 17l-5-5" />, className);
export const IconX = ({ className }: P) => svg(<path d="M18 6 6 18M6 6l12 12" />, className);
export const IconShield = ({ className }: P) => svg(<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />, className);
export const IconSearch = ({ className }: P) => svg(<><circle cx="11" cy="11" r="7" /><path d="m21 21-4.3-4.3" /></>, className);
export const IconBack = ({ className }: P) => svg(<path d="M19 12H5M11 18l-6-6 6-6" />, className);
