// Small data-fetching layer (cache + invalidation) so the app needs no extra libraries.
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

type Entry = { data?: unknown; error?: Error; promise?: Promise<unknown>; at: number };
const cache = new Map<string, Entry>();
const listeners = new Set<() => void>();
let version = 0;
const emit = () => { version++; listeners.forEach((l) => l()); };
const subscribe = (l: () => void) => { listeners.add(l); return () => listeners.delete(l); };

/** Drop cached results whose key starts with `prefix` and refetch anything mounted. */
export function invalidate(prefix: string) {
  for (const k of [...cache.keys()]) if (k.startsWith(prefix)) cache.delete(k);
  emit();
}

export function useQuery<T>(key: string | null, fn: () => Promise<T>, staleMs = 30_000) {
  useSyncExternalStore(subscribe, () => version);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const entry = key ? cache.get(key) : undefined;

  useEffect(() => {
    if (!key) return;
    const e = cache.get(key);
    if (e && (e.promise || (e.data !== undefined && Date.now() - e.at < staleMs) || e.error)) return;
    const promise = fnRef.current()
      .then((data) => { cache.set(key, { data, at: Date.now() }); emit(); })
      .catch((error: Error) => { cache.set(key, { error, at: Date.now() }); emit(); });
    cache.set(key, { ...(e || {}), promise, at: e?.at ?? 0 });
  });

  const refetch = useCallback(() => { if (key) invalidate(key); }, [key]);
  return {
    data: entry?.data as T | undefined,
    error: entry?.error,
    loading: !!key && entry?.data === undefined && !entry?.error,
    refetch,
  };
}

export function useMutation<A extends unknown[], T>(fn: (...args: A) => Promise<T>) {
  const [state, setState] = useState<{ loading: boolean; error?: Error }>({ loading: false });
  const run = useCallback(async (...args: A) => {
    setState({ loading: true });
    try {
      const r = await fn(...args);
      setState({ loading: false });
      return r;
    } catch (e) {
      setState({ loading: false, error: e as Error });
      throw e;
    }
  }, [fn]);
  return { run, ...state, reset: () => setState({ loading: false }) };
}

export function useDebounced<T>(value: T, ms: number) {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}
