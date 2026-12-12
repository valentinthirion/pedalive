// Control page. Names typed by users are only ever shown with textContent.

import { api, connectLive } from "./api.js";
import { formatClock, formatDate, formatEuros, formatKm, parseDecimal } from "./format.js";

const $ = (id) => document.getElementById(id);

/** Live state from the server (null until the first message). */
let state = null;

// --- Small DOM helpers ----------------------------------------------------

/** Create an element: el("button", {class: "primary", onclick}, "Texte", child...). */
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

let errorTimer;
export function showError(message) {
  const box = $("error");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(errorTimer);
  errorTimer = setTimeout(() => { box.hidden = true; }, 6000);
}

let noticeTimer;
export function showNotice(message) {
  const box = $("notice");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { box.hidden = true; }, 3000);
}

/** Run an action with its button disabled (no double submit); show any error. */
export async function withButton(button, action) {
  if (button) button.disabled = true;
  try {
    await action();
  } catch (error) {
    showError(error.message);
  } finally {
    if (button) button.disabled = false;
  }
}

// --- Lists outside the live state (decision 6) ---------------------------

/** Events, categories, teams, participants: reloaded on load, after actions, every 5 s. */
const lists = { events: [], categories: [], teams: [], participants: [] };

async function refreshLists() {
  try {
    lists.events = await api("GET", "/api/events");
    if (state && state.event) {
      [lists.categories, lists.teams, lists.participants] = await Promise.all([
        api("GET", "/api/categories"), api("GET", "/api/teams"), api("GET", "/api/participants"),
      ]);
    } else {
      lists.categories = []; lists.teams = []; lists.participants = [];
    }
  } catch (error) {
    return;  // connection problems are already shown by the indicator
  }
  for (const render of listRenderers) render();
}

/** Renderers to call when lists change; renderers to call on every live state. */
const listRenderers = [];
const stateRenderers = [];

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

/** Do an action, then refresh the lists (state comes by itself). */
async function act(button, action) {
  await withButton(button, async () => {
    await action();
    await refreshLists();
  });
}

// --- Section: event --------------------------------------------------------

const eventSelect = el("select", { class: "grow", "aria-label": "Événement" });
const eventStatus = el("div", { class: "event-status" });
const startButton = el("button", { class: "primary" }, "Démarrer l'événement");
const donationsInput = el("input", { inputmode: "decimal", placeholder: "Dons (€)", size: 10 });

function buildEventSection() {
  const name = el("input", { class: "grow", placeholder: "Nom", required: true });
  const date = el("input", { type: "date", required: true, value: new Date().toISOString().slice(0, 10) });
  const hours = el("input", { type: "number", min: 0, value: 5, size: 3, "aria-label": "Heures" });
  const minutes = el("input", { type: "number", min: 0, max: 59, value: 0, size: 3, "aria-label": "Minutes" });
  const goal = el("input", { inputmode: "decimal", placeholder: "Objectif (km, facultatif)", size: 14 });
  const relayMin = el("input", { type: "number", min: 1, value: 5, size: 3, "aria-label": "Durée de relais" });
  const create = el("button", { class: "primary", type: "submit" }, "Créer");
  const form = el("form", {
    onsubmit: (e) => {
      e.preventDefault();
      const duration = Number(hours.value) * 60 + Number(minutes.value);
      const body = {
        name: name.value.trim(), date: date.value, duration_min: duration,
        relay_duration_s: Math.round(Number(relayMin.value) * 60),
      };
      const goalKm = parseDecimal(goal.value);
      if (goal.value.trim() && Number.isNaN(goalKm)) return showError("Objectif invalide");
      if (!Number.isNaN(goalKm)) body.goal_km = goalKm;
      act(create, async () => {
        const { id } = await api("POST", "/api/events", body);
        if (!state.event) await api("POST", `/api/events/${id}/activate`);
        showNotice(`Événement « ${body.name} » créé`);
        form.reset();
      });
    },
  },
    el("div", { class: "row" }, name, date),
    el("div", { class: "row" }, "Durée", hours, "h", minutes, "min", " Relais", relayMin, "min", goal),
    el("div", { class: "row" }, create),
  );
  const activate = el("button", {
    onclick: () => act(activate, () => api("POST", `/api/events/${eventSelect.value}/activate`)),
  }, "Activer");
  startButton.addEventListener("click", () => {
    if (!confirm("Démarrer l'événement maintenant ?")) return;
    act(startButton, () => api("POST", `/api/events/${state.event.id}/start`));
  });
  const saveDonations = el("button", {
    onclick: () => {
      const amount = parseDecimal(donationsInput.value);
      if (Number.isNaN(amount) || amount < 0) return showError("Montant invalide");
      act(saveDonations, async () => {
        await api("PATCH", `/api/events/${state.event.id}`, { donations_eur: amount });
        donationsInput.value = "";
        showNotice("Dons enregistrés");
      });
    },
  }, "Enregistrer les dons");

  $("event").append(
    el("h2", {}, "Événement"),
    el("div", { class: "row" }, eventSelect, activate),
    eventStatus,
    el("div", { class: "row event-actions" }, startButton, donationsInput, saveDonations),
    el("details", {}, el("summary", {}, "Nouvel événement"), form),
  );
}

const renderEventSelect = onChange(() => {
  const active = state && state.event ? state.event.id : null;
  eventSelect.replaceChildren(
    ...lists.events.map((e) => el("option", { value: e.id, selected: e.id === active },
      `${e.name} - ${formatDate(e.date)}`)),
  );
});
listRenderers.push(() => renderEventSelect([lists.events, state && state.event && state.event.id]));

const STATUS_LABELS = { not_started: "Pas démarré", running: "En cours", finished: "Terminé" };

function renderEvent() {
  const event = state.event;
  document.querySelector(".event-actions").hidden = !event;
  if (!event) {
    eventStatus.replaceChildren(el("p", { class: "hint" }, "Aucun événement actif : choisissez-en un ou créez-le."));
    return;
  }
  startButton.hidden = event.status !== "not_started";
  const facts = [
    ["Statut", STATUS_LABELS[event.status]],
    ["Temps restant", formatClock(event.remaining_s)],
    ["Distance", formatKm(event.distance_km) + (event.goal_km ? ` / ${formatKm(event.goal_km)}` : "")],
    ["Relais", String(event.relay_count)],
    ["Dons", formatEuros(event.donations_eur)],
  ];
  eventStatus.replaceChildren(
    el("p", { class: "big" }, `${event.name} - ${formatDate(event.date)}`),
    el("div", { class: "facts live" }, ...facts.map(([label, value]) =>
      el("div", { class: "fact" }, el("span", { class: "muted" }, label), el("strong", {}, value)))),
  );
}
stateRenderers.push(renderEvent);

// --- Gating: sections that need an active, running event -------------------

const SECTIONS = { register: "Inscription", queue: "File d'attente", participants: "Participants",
  bikes: "Vélos", race: "Course" };

function buildSectionTitles() {
  for (const [id, title] of Object.entries(SECTIONS)) {
    $(id).append(el("h2", {}, title), el("p", { class: "hint", hidden: true }));
  }
}

function renderGating() {
  const event = state.event;
  for (const id of Object.keys(SECTIONS)) {
    let reason = null;
    if (!event) reason = "Choisissez ou créez un événement.";
    else if (["bikes", "race"].includes(id) && event.status === "not_started") reason = "L'événement n'a pas démarré.";
    else if (["bikes", "race"].includes(id) && event.status === "finished") reason = "L'événement est terminé.";
    const section = $(id);
    section.classList.toggle("inactive", reason !== null);
    const hint = section.querySelector(":scope > .hint");
    hint.hidden = reason === null;
    hint.textContent = reason || "";
  }
}
stateRenderers.push(renderGating);

// --- Live connection ------------------------------------------------------

function setConnected(connected) {
  const badge = $("connection");
  badge.textContent = connected ? "Connecté" : "Déconnecté - nouvelle tentative…";
  badge.className = `connection ${connected ? "on" : "off"}`;
  document.body.classList.toggle("stale", !connected);
  if (connected) refreshLists();
}

let lastEventId;
function onState(newState) {
  state = newState;
  for (const bike of state.bikes) {
    document.documentElement.style.setProperty(`--bike-${bike.number}`, bike.color);
  }
  const eventId = state.event ? state.event.id : null;
  if (eventId !== lastEventId) {  // event activated elsewhere: reload its lists now
    lastEventId = eventId;
    refreshLists();
  }
  for (const render of stateRenderers) render();
}

buildEventSection();
buildSectionTitles();
connectLive(onState, setConnected);
setInterval(refreshLists, 5000);
