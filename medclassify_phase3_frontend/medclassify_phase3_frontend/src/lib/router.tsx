// Hash router: works on any static host (and in Lovable previews) without server rewrites.
import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from "react";

const sub = (cb: () => void) => { window.addEventListener("hashchange", cb); return () => window.removeEventListener("hashchange", cb); };
const snap = () => window.location.hash.slice(1) || "/";

export function useLocation() {
  const full = useSyncExternalStore(sub, snap);
  const [path, query = ""] = full.split("?");
  return { path, params: new URLSearchParams(query) };
}

export function navigate(to: string) {
  window.location.hash = to;
  window.scrollTo({ top: 0 });
}

/** Match "/assessments/:id" against a path; returns params or null. */
export function match(pattern: string, path: string): Record<string, string> | null {
  const a = pattern.split("/").filter(Boolean);
  const b = path.split("/").filter(Boolean);
  if (a.length !== b.length) return null;
  const out: Record<string, string> = {};
  for (let i = 0; i < a.length; i++) {
    if (a[i].startsWith(":")) out[a[i].slice(1)] = decodeURIComponent(b[i]);
    else if (a[i] !== b[i]) return null;
  }
  return out;
}

export function Link({ to, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) {
  return (
    <a
      href={`#${to}`}
      onClick={(e: MouseEvent<HTMLAnchorElement>) => { onClick?.(e); if (!e.defaultPrevented) window.scrollTo({ top: 0 }); }}
      {...rest}
    />
  );
}
