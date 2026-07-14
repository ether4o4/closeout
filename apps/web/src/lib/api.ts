// Typed API client. Talks same-origin to /api (proxied to the FastAPI worker).
// Handles CSRF (double-submit) automatically for mutating requests.

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(/(?:^|;\s*)closeout_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, path: string, body?: any, isForm = false): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET" && method !== "HEAD") headers["X-CSRF-Token"] = csrfToken();
  let payload: BodyInit | undefined;
  if (body !== undefined) {
    if (isForm) {
      payload = body as FormData;
    } else {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
  }
  const res = await fetch(`/api${path}`, { method, headers, body: payload, credentials: "same-origin" });
  if (res.status === 204) return undefined as T;
  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await res.json() : await res.blob();
  if (!res.ok) {
    const detail = isJson ? (data as any).detail || "Request failed" : `Error ${res.status}`;
    throw new ApiError(res.status, typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data as T;
}

export const api = {
  get: <T = any>(p: string) => request<T>("GET", p),
  post: <T = any>(p: string, b?: any) => request<T>("POST", p, b),
  del: <T = any>(p: string) => request<T>("DELETE", p),
  postForm: <T = any>(p: string, form: FormData) => request<T>("POST", p, form, true),

  // auth
  authStatus: () => request<import("./types").AuthStatus>("GET", "/auth/status"),
  register: (username: string, password: string, display_name?: string) =>
    request("POST", "/auth/register", { username, password, display_name }),
  login: (username: string, password: string) => request("POST", "/auth/login", { username, password }),
  logout: () => request("POST", "/auth/logout"),
  vaultStatus: () => request<{ unlocked: boolean; idle_timeout_seconds: number }>("GET", "/auth/vault"),
  unlockVault: (password: string) => request("POST", "/auth/vault/unlock", { password }),
  lockVault: () => request("POST", "/auth/vault/lock"),
};

// SSE helper (uses fetch stream so cookies + same-origin apply)
export function streamSSE(path: string, onMessage: (data: any) => void, onDone?: () => void): () => void {
  const ctrl = new AbortController();
  (async () => {
    try {
      const res = await fetch(`/api${path}`, { credentials: "same-origin", signal: ctrl.signal });
      if (!res.body) return;
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const part of parts) {
          const line = part.split("\n").find((l) => l.startsWith("data:"));
          if (line) {
            try {
              onMessage(JSON.parse(line.slice(5).trim()));
            } catch {
              /* ignore parse errors */
            }
          }
          if (part.includes("event: done")) onDone?.();
        }
      }
      onDone?.();
    } catch {
      /* aborted or network error */
    }
  })();
  return () => ctrl.abort();
}
