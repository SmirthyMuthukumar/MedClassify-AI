import { useState, type ReactNode } from "react";
import { Link, useLocation } from "../lib/router";
import { IconBook, IconFolder, IconLedger, IconMenu, IconPlus, IconSettings } from "./icons";
import { cx } from "./ui";

const NAV = [
  { to: "/", label: "Work queue", icon: IconLedger, match: (p: string) => p === "/" },
  { to: "/new", label: "New assessment", icon: IconPlus, match: (p: string) => p === "/new" },
  { to: "/assessments", label: "All assessments", icon: IconFolder, match: (p: string) => p.startsWith("/assessments") },
  { to: "/reference", label: "Regulatory reference", icon: IconBook, match: (p: string) => p.startsWith("/reference") },
  { to: "/settings", label: "Settings", icon: IconSettings, match: (p: string) => p === "/settings" },
];

function Mark() {
  return (
    <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="#5FB3AB" strokeWidth="1.5" strokeDasharray="3 2" />
      <text x="16" y="21" textAnchor="middle" fontFamily="var(--font-serif)" fontSize="14" fontWeight="600" fill="#fff">M</text>
    </svg>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const { path } = useLocation();
  const [open, setOpen] = useState(false);
  const nav = (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {NAV.map(({ to, label, icon: Icon, match }) => (
        <Link key={to} to={to} onClick={() => setOpen(false)}
              aria-current={match(path) ? "page" : undefined}
              className={cx("flex items-center gap-3 rounded-md px-3 py-2 text-sm",
                match(path) ? "bg-white/12 font-medium text-white" : "text-white/70 hover:bg-white/6 hover:text-white")}>
          <Icon /> {label}
        </Link>
      ))}
    </nav>
  );
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[15.5rem_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <div className="bg-ink">
      <aside className="bg-ink text-white lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto">
        <div className="flex items-center justify-between px-4 py-4 lg:block lg:px-5 lg:py-6">
          <Link to="/" className="flex items-center gap-2.5">
            <Mark />
            <span className="leading-tight">
              <span className="block text-[15px] font-semibold">MedClassify AI</span>
              <span className="block text-xs text-white/60">CDSCO risk classification</span>
            </span>
          </Link>
          <button className="rounded p-2 text-white lg:hidden" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(!open)}>
            <IconMenu />
          </button>
        </div>
        <div className={cx("px-3 pb-4 lg:block", open ? "block" : "hidden")}>{nav}</div>
        <p className="mx-5 mt-6 hidden border-t border-white/12 pt-4 text-xs leading-relaxed text-white/55 lg:block">
          Decision support only. Every proposed class needs review by a qualified regulatory professional before it is relied on.
        </p>
      </aside>
      </div>
      <main id="main" className="min-w-0 px-4 py-6 sm:px-8 lg:py-8">
        <div className="mx-auto max-w-[76rem]">{children}</div>
      </main>
    </div>
  );
}
