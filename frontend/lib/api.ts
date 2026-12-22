import { auth, isFirebaseConfigured } from "@/lib/firebase";

function normalizeApiBase(raw?: string): string {
  const cleaned = (raw || "http://localhost:8000/api").trim().replace(/\/+$/, "");
  return cleaned.endsWith("/api") ? cleaned : `${cleaned}/api`;
}

function buildApiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE}${normalizedPath}`;
}

const API_BASE = normalizeApiBase(process.env.NEXT_PUBLIC_API_URL);

export interface AuthHeadersProvider {
  devUserId?: string | null;
  devUserEmail?: string | null;
}

let _authCtx: AuthHeadersProvider = {};
let _onAuthFailure: (() => void) | null = null;

export function setApiAuthContext(ctx: AuthHeadersProvider) {
  _authCtx = ctx;
}

export function setApiAuthFailureHandler(handler: (() => void) | null) {
  _onAuthFailure = handler;
}

async function resolveAuthHeaders(isJson = true, forceRefresh = false): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};
  if (isJson) {
    headers["Content-Type"] = "application/json";
  }

  if (isFirebaseConfigured && auth) {
    await auth.authStateReady();
    if (auth.currentUser) {
      const token = await auth.currentUser.getIdToken(forceRefresh);
      headers["Authorization"] = `Bearer ${token}`;
      return headers;
    }
  }

  if (_authCtx.devUserId) {
    headers["X-Dev-User-Id"] = _authCtx.devUserId;
    if (_authCtx.devUserEmail) {
      headers["X-Dev-User-Email"] = _authCtx.devUserEmail;
    }
  }
  return headers;
}

const DEFAULT_TIMEOUT_MS = 60000;

async function fetchWithTimeout(
  url: string,
  options: RequestInit,
  timeoutMs = DEFAULT_TIMEOUT_MS
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  if (options.signal) {
    if (options.signal.aborted) {
      clearTimeout(timer);
      controller.abort();
    } else {
      options.signal.addEventListener("abort", () => controller.abort(), { once: true });
    }
  }
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error("Request timed out. Please try again.");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function fetchWithAuthRetry(
  path: string,
  options: RequestInit = {},
  isJson = true
): Promise<Response> {
  const baseHeaders = await resolveAuthHeaders(isJson, false);
  const url = buildApiUrl(path);
  let res = await fetchWithTimeout(url, {
    ...options,
    headers: {
      ...baseHeaders,
      ...(options.headers as Record<string, string> | undefined),
    },
  });

  if (res.status === 401 && isFirebaseConfigured && auth?.currentUser) {
    console.warn(`[DataLens API] 401 on ${path}; refreshing Firebase ID token and retrying.`);
    try {
      const refreshedHeaders = await resolveAuthHeaders(isJson, true);
      res = await fetchWithTimeout(url, {
        ...options,
        headers: {
          ...refreshedHeaders,
          ...(options.headers as Record<string, string> | undefined),
        },
      });
    } catch (refreshErr) {
      console.error("[DataLens API] Firebase token refresh failed:", refreshErr);
    }

    if (res.status === 401) {
      console.error(`[DataLens API] Authentication failed after token refresh on ${path}.`);
      _onAuthFailure?.();
    }
  }

  return res;
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const res = await fetchWithAuthRetry(path, options, !isFormData);

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore non-json
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  const res = await fetchWithAuthRetry(path, {}, false);
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
