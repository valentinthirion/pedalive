// Big screen: no interaction, everything comes from the live state.
// Names are only ever shown with textContent or canvas fillText.

import { connectLive } from "./api.js";
import {
  formatCadence, formatClock, formatDistance, formatEuros, formatKm, formatSpeed,
} from "./format.js";

const $ = (id) => document.getElementById(id);

/** Live state from the server (null until the first message). */
let state = null;
let connected = false;

/** Create an element: el("div", {class: "x"}, "text", child...). */
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** Run fn only when key changes (avoids rebuilding the DOM twice a second). */
function onChange(fn) {
  let last;
  return (key, ...args) => {
    const json = JSON.stringify(key);
    if (json === last) return;
    last = json;
    fn(...args);
  };
}

const stateRenderers = [];

// --- Banner -------------------------------------------------------------------

const banner = {};

function buildBanner() {
  const fact = (key, label) => {
    banner[key] = el("strong", { class: "fact-value" }, "–");
    return el("div", { class: "fact" }, el("span", { class: "fact-label" }, label), banner[key]);
  };
  banner.name = el("div", { class: "event-name ellipsis" });
  banner.goalBar = el("div", { class: "goal-fill" });
  banner.goal = el("div", { class: "goal", hidden: "" }, banner.goalBar);
  const distance = fact("distance", "Distance");
  distance.append(banner.goal);
  $("banner").append(banner.name,
    el("div", { class: "facts live" }, fact("donations", "Dons"), fact("remaining", "Temps restant"),
      distance, fact("relays", "Relais")));
}

function renderBanner() {
  const event = state.event;
  if (!event) return;
  banner.name.textContent = event.name;
  banner.donations.textContent = formatEuros(event.donations_eur);
  banner.remaining.textContent = event.status === "not_started" ? "Départ bientôt" : formatClock(event.remaining_s);
  banner.distance.textContent = formatKm(event.distance_km) + (event.goal_km ? ` / ${formatKm(event.goal_km)}` : "");
  banner.relays.textContent = String(event.relay_count);
  banner.goal.hidden = !event.goal_km;
  if (event.goal_km) banner.goalBar.style.width = `${Math.min(100, (100 * event.distance_km) / event.goal_km)}%`;
}
stateRenderers.push(renderBanner);

// --- Bike tiles (decision 7) ----------------------------------------------------

/** bike number -> { speed, cadence, distance, remaining } value nodes */
const tileValues = new Map();

function raceBikes() {
  const race = state.race;
  if (!race || race.ended_at) return new Set();
  return new Set(race.entries.map((e) => e.bike_number));
}

function buildTile(bike, inRace) {
  const values = {};
  const value = (key, label) => {
    values[key] = el("strong", {}, "–");
    return el("div", { class: "tile-fact" }, values[key], el("span", { class: "muted" }, label));
  };
  const head = el("div", { class: "tile-head" }, el("span", { class: "tile-number" }, String(bike.number)));
  let body;
  if (bike.status === "free") {
    body = [el("p", { class: "tile-name muted" }, "Libre")];
  } else if (bike.status === "assigned") {
    body = [el("p", { class: "tile-name ellipsis" }, `À toi, ${bike.name} !`),
      el("p", { class: "tile-hint" }, "Pédale pour démarrer")];
  } else {
    body = [
      el("p", { class: "tile-name ellipsis" }, bike.name),
      el("div", { class: "tile-facts live" }, value("speed", "km/h"), value("cadence", "tr/min"),
        value("distance", "distance"),
        inRace ? el("div", { class: "tile-fact" }, el("strong", {}, "Course"), el("span", { class: "muted" }, "en cours"))
          : value("remaining", "restant")),
    ];
  }
  tileValues.set(bike.number, values);
  const tile = el("article", { class: `tile tile-${bike.status}` }, head, ...body);
  tile.style.borderColor = `var(--bike-${bike.number})`;
  head.style.background = `var(--bike-${bike.number})`;
  return tile;
}

const renderTileStructure = onChange(() => {
  const inRace = raceBikes();
  tileValues.clear();
  $("tiles").replaceChildren(...state.bikes.map((bike) => buildTile(bike, inRace.has(bike.number))));
});

function renderTileValues() {
  for (const bike of state.bikes) {
    const v = tileValues.get(bike.number);
    if (!v) continue;
    if (v.speed) v.speed.textContent = formatSpeed(bike.speed_kmh).replace(" km/h", "");
    if (v.cadence) v.cadence.textContent = formatCadence(bike.cadence_rpm).replace(" tr/min", "");
    if (v.distance) v.distance.textContent = formatDistance(bike.distance_m);
    if (v.remaining) {
      v.remaining.textContent = formatClock(bike.remaining_s);
      v.remaining.classList.toggle("warn", bike.remaining_s !== null && bike.remaining_s < 30);
    }
  }
}

stateRenderers.push(() => {
  renderTileStructure([state.bikes.map((b) => [b.number, b.status, b.relay_id, b.name]), [...raceBikes()]]);
  renderTileValues();
});

function setConnected(isConnected) {
  connected = isConnected;
  $("offline").hidden = isConnected || state === null;
  document.body.classList.toggle("stale", !isConnected);
}

function onState(newState) {
  state = newState;
  for (const bike of state.bikes) {
    document.documentElement.style.setProperty(`--bike-${bike.number}`, bike.color);
  }
  for (const render of stateRenderers) render();
}

buildBanner();
connectLive(onState, setConnected);
