// Thin fetch wrapper: JSON in/out, and one error type for every failure mode.

export class ApiError extends Error {
  constructor(message, status = 0, fields = {}) {
    super(message);
    this.status = status;   // 0 = network failure (server unreachable)
    this.fields = fields;   // per-field validation messages from the API
  }
}

export async function api(path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.");
  }

  if (res.status === 204) return null;

  let data = null;
  try { data = await res.json(); } catch { /* non-JSON response, e.g. a proxy error page */ }

  if (!res.ok) {
    const err = data && data.error;
    throw new ApiError(err?.message || `Request failed (${res.status}).`, res.status, err?.fields || {});
  }
  return data;
}
