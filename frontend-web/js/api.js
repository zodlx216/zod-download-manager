// Authenticated local REST API client for ZDM daemon.

let sessionToken = location.hash.slice(1) || sessionStorage.zdm || "";
if (sessionToken) {
  sessionStorage.zdm = sessionToken;
  history.replaceState(null, "", "/");
}

export async function api(path, body = {}) {
  const res = await fetch("/api/" + path, {
    method: "POST",
    headers: { "X-Token": sessionToken },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text();
    let message = text;
    try {
      message = JSON.parse(text).error || text;
    } catch {
      // plain text error response
    }
    const err = new Error(message || `HTTP ${res.status}`);
    err.status = res.status;
    throw err;
  }
  return res.json();
}
