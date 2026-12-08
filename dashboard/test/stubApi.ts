import { vi } from "vitest";

export interface Call {
  path: string;
  body: unknown;
}

/** Answer the dashboard's calls from a table of paths, in place of the backend. */
export function stubApi(routes: Record<string, unknown>): Call[] {
  const calls: Call[] = [];
  const answer = (path: string, init?: RequestInit) => {
    const sent = typeof init?.body === "string" ? init.body : "null";
    calls.push({ path, body: JSON.parse(sent) });
    const found = path in routes;
    const body = found ? routes[path] : { detail: `No answer for ${path}` };
    const status = found ? 200 : 404;
    return Promise.resolve(new Response(JSON.stringify(body), { status }));
  };
  vi.stubGlobal("fetch", vi.fn(answer));
  return calls;
}
