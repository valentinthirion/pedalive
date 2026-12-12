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

/** French labels for API field names, used in validation messages. */
const FIELD_LABELS = {
  name: "nom", date: "date", duration_min: "durée", relay_duration_s: "durée de relais",
  goal_km: "objectif", donations_eur: "dons", target_m: "distance cible", rollout_m: "développement",
  seconds: "prolongation", min_age: "âge minimum", max_age: "âge maximum", bike_number: "vélo",
  participant_id: "participant", team_id: "équipe", category_id: "catégorie", kind: "type de course",
};

export function errorMessage(status, data) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    // Pydantic validation error (422): name the field.
    const loc = detail[0].loc || [];
    const field = loc[loc.length - 1] ?? "?";
    return `Valeur invalide : ${FIELD_LABELS[field] ?? field}`;
  }
  return `Erreur ${status}`;
}

/**
 * Receive the live state. Reconnect 2 s after the server closes the connection,
 * and at once when nothing arrived for timeoutMs (the server sends every 0,5 s):
 * a Wi-Fi drop may never close the socket, so silence is the only sign.
 */
export function connectLive(onState, onStatus, timeoutMs = 3000) {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  let ws = null;
  let lastMessage = 0;

  const drop = () => {
    if (!ws) return;
    ws.onopen = ws.onmessage = ws.onclose = ws.onerror = null;
    ws.close();
    ws = null;
    onStatus(false);
  };

  const open = () => {
    const socket = new WebSocket(`${protocol}//${location.host}/ws`);
    ws = socket;
    lastMessage = Date.now();
    socket.onopen = () => onStatus(true);
    socket.onmessage = (message) => {
      lastMessage = Date.now();
      onState(JSON.parse(message.data));
    };
    socket.onclose = () => {
      drop();
      setTimeout(open, 2000);
    };
    socket.onerror = () => socket.close();
  };

  setInterval(() => {
    if (ws && Date.now() - lastMessage > timeoutMs) {
      drop();
      open();
    }
  }, 1000);
  open();
}
