// Fetch wrapper: CSRF header, JSON in/out, consistent error objects.
const csrfToken = () => document.querySelector('meta[name="csrf-token"]')?.content ?? "";

export class ApiError extends Error {
  constructor(message, status = 0, field = null) {
    super(message);
    this.status = status;
    this.field = field;
  }
}

export async function request(method, url, body) {
  const opts = { method, headers: { "X-CSRFToken": csrfToken(), Accept: "application/json" }, credentials: "same-origin" };
  if (body instanceof FormData) {
    opts.body = body;
  } else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(url, opts);
  } catch {
    throw new ApiError("Network error — check your connection and try again.");
  }

  if (res.redirected && res.url.includes("/login")) {
    window.location.href = res.url;
    throw new ApiError("Your session has ended. Please sign in again.", 401);
  }

  let data = null;
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) data = await res.json().catch(() => null);

  if (!res.ok || (data && data.ok === false)) {
    const message = data?.error || (res.status === 413 ? "File is too large." : `Request failed (${res.status}).`);
    throw new ApiError(message, res.status, data?.field ?? null);
  }
  return data ?? {};
}

export const api = {
  get: (url, params) => {
    const qs = params ? `?${new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null))}` : "";
    return request("GET", url + qs);
  },
  post: (url, body) => request("POST", url, body ?? {}),
  put: (url, body) => request("PUT", url, body),
  patch: (url, body) => request("PATCH", url, body),
  del: (url) => request("DELETE", url),
};
