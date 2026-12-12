// JSON API calls and the live connection (WebSocket /ws, auto-reconnect).

/** Call the API. Throws an Error carrying the server's French message. */
export async function api(method, path, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Serveur injoignable");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(errorMessage(response.status, data));
  return data;
}

function errorMessage(status, data) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    // Pydantic validation error (422): name the field.
    const loc = detail[0].loc || [];
    return `Valeur invalide : ${loc[loc.length - 1] ?? "?"}`;
  }
  return `Erreur ${status}`;
}

/** Receive the live state; reconnect 2 s after any disconnection. */
export function connectLive(onState, onStatus) {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const open = () => {
    const ws = new WebSocket(`${protocol}//${location.host}/ws`);
    ws.onopen = () => onStatus(true);
    ws.onmessage = (message) => onState(JSON.parse(message.data));
    ws.onclose = () => {
      onStatus(false);
      setTimeout(open, 2000);
    };
    ws.onerror = () => ws.close();
  };
  open();
}
