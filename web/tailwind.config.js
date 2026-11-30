/** @type {import('tailwindcss').Config} */
const v = (name) => `var(--${name})`;
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      colors: {
        bg: v("bg"),
        surface: v("surface"),
        surface2: v("surface-2"),
        line: v("line"),
        ink: v("ink"),
        ink2: v("ink-2"),
        ink3: v("ink-3"),
        accent: v("accent"),
        accentsoft: v("accent-soft"),
        accentink: v("accent-ink"),
        neg: v("neg"),
        good: v("good"),
        goodsoft: v("good-soft"),
        crit: v("crit"),
        critsoft: v("crit-soft"),
        warnsoft: v("warn-soft"),
      },
      boxShadow: {
        card: "0 1px 2px rgba(0,0,0,0.04), 0 1px 1px rgba(0,0,0,0.02)",
        pop: "0 12px 32px -8px rgba(0,0,0,0.25)",
      },
    },
  },
  plugins: [],
};
