const API_BASE = "";

export function safeRedirectPath(candidate, fallback = "/") {
  if (typeof candidate !== "string") return fallback;
  if (!candidate.startsWith("/") || candidate.startsWith("//")) return fallback;
  return candidate;
}

function formatError(status, detail) {
  if (status === 405 || (status === 404 && (!detail || detail === "Not Found"))) {
    return "This feature isn’t available on the server yet.";
  }
  if (Array.isArray(detail)) {
    return detail.map((e) => `${e.loc?.at(-1) ?? "field"}: ${e.msg}`).join(". ");
  }
  return detail || "Something went wrong. Try again.";
}

export async function apiRequest(path, { method = "GET", body } = {}) {
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      credentials: "same-origin",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("Can’t reach the server. Check that it’s running.");
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(formatError(res.status, data.detail));
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}
