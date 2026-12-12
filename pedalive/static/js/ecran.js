// Big screen: no interaction, everything comes from the live state.
// Names are only ever shown with textContent or canvas fillText.

import { connectLive } from "./api.js";
import {
  formatCadence, formatClock, formatDistance, formatEuros, formatKm, formatSpeed,
} from "./format.js";
import { buildPanels, panelAt } from "./panels.js";
import { assignedLines } from "./tiles.js";
import { approach, labelOnLeft, lapPosition, stadiumPoint } from "./track.js";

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
  banner.remaining.textContent = event.status === "not_started" ? "Départ bientôt"
    : event.status === "finished" ? "Terminé" : formatClock(event.remaining_s);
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
    const [title, hint] = assignedLines(bike.name, inRace);
    body = [el("p", { class: "tile-name ellipsis" }, title), el("p", { class: "tile-hint" }, hint)];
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

// --- Animated track (decisions 2 and 3) ----------------------------------------

const canvas = $("track");
const ctx = canvas.getContext("2d");
/** bike number -> { relayId, distance } as displayed (smoothed). */
const shown = new Map();
let lastFrame = null;

function fitCanvas() {
  const dpr = window.devicePixelRatio || 1;
  const width = Math.round(canvas.clientWidth * dpr);
  const height = Math.round(canvas.clientHeight * dpr);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
}

/** Track area: as wide as possible, never taller than wide. */
function trackBox() {
  const pad = Math.min(canvas.width, canvas.height) * 0.04;
  const width = canvas.width - 2 * pad;
  const height = Math.min(canvas.height - 2 * pad, width);
  return { x: pad, y: (canvas.height - height) / 2, width, height };
}

/** Stadium outline of the given radius, centred like stadiumPoint's lanes. */
function stadiumPath(box, radius) {
  const cy = box.y + box.height / 2;
  const leftCx = box.x + box.height / 2;
  const rightCx = box.x + box.width - box.height / 2;
  ctx.beginPath();
  ctx.roundRect(leftCx - radius, cy - radius, rightCx - leftCx + 2 * radius, 2 * radius, radius);
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function drawTrack(box) {
  const spacing = box.height / 14;
  const outer = box.height / 2;
  ctx.fillStyle = cssVar("--grass");
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  stadiumPath(box, outer - 2 * spacing);
  ctx.lineWidth = 4 * spacing;
  ctx.strokeStyle = cssVar("--track");
  ctx.stroke();
  ctx.lineWidth = Math.max(1, spacing / 20);
  ctx.strokeStyle = cssVar("--line");
  for (let i = 0; i <= 4; i += 1) {
    stadiumPath(box, outer - i * spacing);
    ctx.stroke();
  }
  // Start line, middle of the bottom straight.
  const x = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  ctx.lineWidth = spacing / 6;
  ctx.beginPath();
  ctx.moveTo(x, cy + outer - 4 * spacing);
  ctx.lineTo(x, cy + outer);
  ctx.stroke();
}

function shortName(name) {
  return name.length > 14 ? `${name.slice(0, 13)}…` : name;
}

function drawRunner(bike, box, distance) {
  const spacing = box.height / 14;
  const { fraction, laps } = lapPosition(distance);
  const point = stadiumPoint(fraction, box, bike.number - 1);
  const radius = spacing * 0.48;
  ctx.globalAlpha = !connected || bike.status === "assigned" ? 0.4 : 1;
  ctx.beginPath();
  ctx.arc(point.x, point.y, radius, 0, 2 * Math.PI);
  ctx.fillStyle = bike.color;
  ctx.fill();
  ctx.lineWidth = spacing / 12;
  ctx.strokeStyle = "#11151c";
  ctx.stroke();
  ctx.fillStyle = "#11151c";
  ctx.font = `900 ${Math.round(radius * 1.25)}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(bike.number), point.x, point.y + radius * 0.05);

  const label = shortName(bike.name ?? "") + (laps >= 1 ? ` · ${laps} tour${laps > 1 ? "s" : ""}` : "");
  ctx.font = `700 ${Math.round(spacing * 0.62)}px system-ui, sans-serif`;
  const onLeft = labelOnLeft(point, box);
  const labelX = point.x + (onLeft ? -1 : 1) * radius * 1.3;
  ctx.textAlign = onLeft ? "right" : "left";
  ctx.lineWidth = spacing / 6;
  ctx.strokeStyle = "rgba(17, 21, 28, .85)";
  ctx.strokeText(label, labelX, point.y);
  ctx.fillStyle = "#f3f5f8";
  ctx.fillText(label, labelX, point.y);
  ctx.globalAlpha = 1;
}

function frame(now) {
  const dt = lastFrame === null ? 0 : Math.min(0.1, (now - lastFrame) / 1000);
  lastFrame = now;
  if (!canvas.hidden && state && state.event && state.event.status !== "finished") {
    fitCanvas();
    const box = trackBox();
    drawTrack(box);
    for (const bike of state.bikes) {
      if (bike.status === "free") {
        shown.delete(bike.number);
        continue;
      }
      let entry = shown.get(bike.number);
      if (!entry || entry.relayId !== bike.relay_id) {
        entry = { relayId: bike.relay_id, distance: 0 };
        shown.set(bike.number, entry);
      }
      const target = bike.status === "running" ? bike.distance_m : 0;
      entry.distance = approach(entry.distance, target, dt);
      drawRunner(bike, box, entry.distance);
    }
  }
  requestAnimationFrame(frame);
}

// --- Side: rankings in rotation (decision 5), next riders (decision 6) ----------

const renderRankings = onChange((panel) => {
  const box = $("rankings");
  if (!panel) {
    box.replaceChildren(el("h2", {}, "Classements"),
      el("p", { class: "muted" }, "Les classements arrivent au premier relais"));
    return;
  }
  box.replaceChildren(el("h2", { class: "ellipsis" }, panel.title),
    el("ol", { class: "ranking" }, panel.rows.map((row) =>
      el("li", {}, el("span", { class: "ellipsis" }, row.name), el("strong", {}, row.value)))));
});

const renderNext = onChange((queue) => {
  $("next").replaceChildren(el("h2", {}, "Prochains au départ"),
    queue.length
      ? el("ol", { class: "next-list" }, queue.map((name) => el("li", { class: "ellipsis" }, name)))
      : el("p", { class: "muted" }, "File vide"));
});

stateRenderers.push(() => {
  const panel = panelAt(buildPanels(state.rankings), Date.now());
  renderRankings(panel, panel);
  const queue = state.queue.slice(0, 5).map((q) => q.name);
  renderNext(queue, queue);
});

// --- Race screen (decision 4) ----------------------------------------------------

const KIND_LABELS = { individual: "Course individuelle", team: "Course par équipes" };
/** bike number -> { bar, value } nodes of the running race. */
const raceBars = new Map();

function racePhase(race) {
  if (!race) return "none";
  if (race.ended_at) return race.winner_bike ? "finished" : "none";  // cancelled: back to the track
  return race.started_at ? "running" : "prepared";
}

function buildRace(race, phase) {
  raceBars.clear();
  const title = `${KIND_LABELS[race.kind] ?? "Course"} - ${formatDistance(race.target_m)}`;
  if (phase === "finished") {
    const winner = race.entries.find((e) => e.bike_number === race.winner_bike);
    return [el("p", { class: "race-kind" }, title),
      el("p", { class: "race-winner" }, "Vainqueur"),
      el("p", { class: "race-winner-name" }, winner ? winner.name : `Vélo ${race.winner_bike}`)];
  }
  const rows = race.entries.map((entry) => {
    const bar = el("div", { class: "race-fill" });
    bar.style.background = `var(--bike-${entry.bike_number})`;
    const value = el("strong", { class: "race-value" }, "");
    raceBars.set(entry.bike_number, { bar, value });
    return el("div", { class: "race-row" },
      el("span", { class: "race-name ellipsis" }, entry.name ?? `Vélo ${entry.bike_number}`),
      el("div", { class: "race-track" }, bar), value);
  });
  return [el("h2", { class: "race-title" }, phase === "prepared" ? "Course dans un instant" : title),
    phase === "prepared" ? el("p", { class: "race-kind" }, title) : null,
    el("div", { class: "race-rows live" }, rows)];
}

const renderRaceStructure = onChange((race, phase) => {
  const box = $("race");
  box.hidden = phase === "none";
  canvas.hidden = phase !== "none";
  box.replaceChildren(...(phase === "none" ? [] : buildRace(race, phase).filter(Boolean)));
});

stateRenderers.push(() => {
  const race = state.race;
  const phase = racePhase(race);
  const key = phase === "none" ? null
    : [race.id, phase, race.entries.map((e) => [e.bike_number, e.name])];
  renderRaceStructure(key, race, phase);
  if (phase !== "running" && phase !== "prepared") return;
  for (const entry of race.entries) {
    const nodes = raceBars.get(entry.bike_number);
    if (!nodes) continue;
    nodes.bar.style.width = `${Math.min(100, (100 * entry.distance_m) / race.target_m)}%`;
    nodes.value.textContent = formatDistance(entry.distance_m);
  }
});

// --- Event states (decision 8) ---------------------------------------------------

const renderThanks = onChange((event) => {
  const box = $("thanks");
  box.hidden = !event;
  if (!event) return;
  box.replaceChildren(el("p", { class: "thanks-title" }, "Merci à tous !"),
    el("div", { class: "thanks-facts" },
      el("div", { class: "fact" }, el("strong", { class: "fact-value" }, formatKm(event.distance_km)),
        el("span", { class: "fact-label" }, "parcourus")),
      el("div", { class: "fact" }, el("strong", { class: "fact-value" }, formatEuros(event.donations_eur)),
        el("span", { class: "fact-label" }, "de dons")),
      el("div", { class: "fact" }, el("strong", { class: "fact-value" }, String(event.relay_count)),
        el("span", { class: "fact-label" }, "relais"))));
});

stateRenderers.push(() => {
  const event = state.event;
  $("welcome").hidden = Boolean(event);
  const finished = event && event.status === "finished" ? event : null;
  renderThanks(finished && [finished.distance_km, finished.donations_eur, finished.relay_count], finished);
});

function setConnected(isConnected) {
  connected = isConnected;
  $("offline").hidden = isConnected;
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
$("welcome").hidden = false;  // until the first state says otherwise
connectLive(onState, setConnected);
requestAnimationFrame(frame);
