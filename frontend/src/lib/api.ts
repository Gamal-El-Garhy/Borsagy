const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "/api/backend";

const TOKEN_KEY = "borsagy_token";
let redirectingAfterUnauthorized = false;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly detail?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  redirectingAfterUnauthorized = false;
}

export function clearAuthToken(): void {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(TOKEN_KEY);
  }
}

function handleUnauthorized(): void {
  if (typeof window === "undefined") return;
  clearAuthToken();
  if (redirectingAfterUnauthorized) return;
  redirectingAfterUnauthorized = true;
  if (window.location.pathname === "/login") {
    window.dispatchEvent(new Event("borsagy:session-invalidated"));
    window.setTimeout(() => {
      redirectingAfterUnauthorized = false;
    }, 1000);
    return;
  }
  window.alert("تم تسجيل الدخول من جهاز ثالث / Max 2 devices reached");
  window.dispatchEvent(new Event("borsagy:unauthorized"));
}

function requestHeaders(init: RequestInit): Headers {
  const headers = new Headers(init.headers);
  const token = getAuthToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (
    init.body &&
    !headers.has("Content-Type") &&
    !(typeof FormData !== "undefined" && init.body instanceof FormData)
  ) {
    headers.set("Content-Type", "application/json");
  }
  return headers;
}

async function checkedResponse(path: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: requestHeaders(init),
    cache: "no-store",
  });
  if (
    response.status === 401 &&
    path !== "/auth/login" &&
    path !== "/auth/register"
  ) {
    handleUnauthorized();
  }
  return response;
}

function formatDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return null;
  const messages = detail.flatMap((item) => {
    if (
      typeof item === "object" &&
      item !== null &&
      "msg" in item &&
      typeof item.msg === "string"
    ) {
      return [item.msg];
    }
    return [];
  });
  return messages.length ? messages.join("; ") : null;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await checkedResponse(path, init);
  if (!response.ok) {
    let detailValue: unknown;
    try {
      const body: unknown = await response.json();
      if (
        typeof body === "object" &&
        body !== null &&
        "detail" in body
      ) {
        detailValue = body.detail;
      }
    } catch {
      detailValue = undefined;
    }
    throw new ApiError(
      formatDetail(detailValue) ?? `API request failed (${response.status})`,
      response.status,
      detailValue,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function downloadFile(path: string, fileName: string): Promise<void> {
  const response = await checkedResponse(path, { method: "GET" });
  if (!response.ok) throw new ApiError(`API request failed (${response.status})`, response.status);
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = fileName;
  anchor.click();
  URL.revokeObjectURL(objectUrl);
}
