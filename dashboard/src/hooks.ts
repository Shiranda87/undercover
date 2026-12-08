import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { get } from "./api";

export interface Loaded<T> {
  data: T | undefined;
  error: string | undefined;
  reload: () => void;
}

interface Answer<T> {
  path: string;
  data?: T;
  error?: string;
}

/** Read a path of the API, and again every so often if asked to. */
export function useApi<T>(path: string, everyMs = 0): Loaded<T> {
  const [answer, setAnswer] = useState<Answer<T>>({ path });

  const reload = useCallback(() => {
    get<T>(path).then(
      (data) => {
        setAnswer({ path, data });
      },
      (error: unknown) => {
        setAnswer({ path, error: String(error).replace(/^Error: /, "") });
      },
    );
  }, [path]);

  useEffect(() => {
    reload();
    if (everyMs === 0) return;
    const timer = setInterval(reload, everyMs);
    return () => {
      clearInterval(timer);
    };
  }, [reload, everyMs]);

  const current = answer.path === path ? answer : { path };
  return { data: current.data, error: current.error, reload };
}

function watchHash(changed: () => void): () => void {
  window.addEventListener("hashchange", changed);
  return () => {
    window.removeEventListener("hashchange", changed);
  };
}

/** The part of the address after the #, which names the page. */
export function useHash(): string {
  return useSyncExternalStore(watchHash, () => window.location.hash);
}
