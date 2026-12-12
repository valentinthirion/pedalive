// Control page. Names typed by users are only ever shown with textContent.

import { api, connectLive } from "./api.js";
import {
  formatCadence, formatClock, formatDate, formatDistance, formatEuros, formatKm, formatSpeed, parseDecimal,
} from "./format.js";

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
const donationsInput = el("input", { inputmode: "decimal", placeholder: "Total des dons (€)", size: 14,
  "aria-label": "Total des dons" });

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
        if (!(state && state.event)) await api("POST", `/api/events/${id}/activate`);
        showNotice(`Événement « ${body.name} » créé`);
        name.value = "";  // keep date and durations for the next one
        goal.value = "";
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
        showNotice("Total des dons enregistré");
      });
    },
  }, "Enregistrer le total");

  $("event").append(
    el("h2", {}, "Événement"),
    el("div", { class: "row" }, eventSelect, activate),
    eventStatus,
    el("div", { class: "row event-actions", hidden: true }, startButton, donationsInput, saveDonations),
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

// --- Who is where ----------------------------------------------------------

function queuedIds() {
  return new Set((state ? state.queue : []).map((q) => q.participant_id));
}

/** participant id -> bike number, for riders (assigned or running). */
function ridingBikes() {
  const map = new Map();
  for (const bike of state ? state.bikes : []) {
    if (bike.participant_id !== null) map.set(bike.participant_id, bike.number);
  }
  return map;
}

// --- Section: registration (decision 2) -------------------------------------

const CATEGORY_KEY = "pedalive.category";
const nameInput = el("input", { class: "grow big", placeholder: "Prénom et nom", autocomplete: "off",
  "aria-label": "Nom", required: true });
const categoryButtons = el("div", { class: "row choices", role: "radiogroup", "aria-label": "Catégorie" });
const teamSelect = el("select", { "aria-label": "Équipe" });
let selectedCategory = Number(localStorage.getItem(CATEGORY_KEY)) || null;

function buildRegister() {
  const submit = el("button", { class: "primary", type: "submit" }, "Inscrire");
  const form = el("form", {
    onsubmit: (e) => {
      e.preventDefault();
      const name = nameInput.value.trim();
      if (!name) return showError("Nom obligatoire");
      if (!selectedCategory) return showError("Choisissez une catégorie");
      const body = { name, category_id: selectedCategory, enqueue: true };
      if (teamSelect.value) body.team_id = Number(teamSelect.value);
      nameInput.value = "";  // free the field now: the next name can be typed while the request runs
      nameInput.focus();
      act(submit, async () => {
        try {
          await api("POST", "/api/participants", body);
        } catch (error) {
          if (!nameInput.value) nameInput.value = name;  // give the name back to correct it
          throw error;
        }
        showNotice(`${name} inscrit et mis en file`);
      });
    },
  },
    el("div", { class: "row" }, nameInput),
    categoryButtons,
    el("div", { class: "row" }, el("label", {}, "Équipe ", teamSelect), submit),
  );
  $("register").append(form);
}

const renderCategoryButtons = onChange(() => {
  const ids = lists.categories.map((c) => c.id);
  if (!ids.includes(selectedCategory)) selectedCategory = ids[ids.length - 1] ?? null;  // default: last (Adultes)
  categoryButtons.replaceChildren(...lists.categories.map((c) => {
    const button = el("button", {
      type: "button", role: "radio", class: c.id === selectedCategory ? "choice selected" : "choice",
      "aria-checked": String(c.id === selectedCategory),
      onclick: () => {
        selectedCategory = c.id;
        localStorage.setItem(CATEGORY_KEY, String(c.id));
        for (const b of categoryButtons.children) {
          const on = b === button;
          b.classList.toggle("selected", on);
          b.setAttribute("aria-checked", String(on));
        }
        nameInput.focus();
      },
    }, c.name);
    return button;
  }));
});

/** Rebuild a <select>, keeping the current choice when it still exists. */
function fillSelect(select, options, emptyLabel) {
  const previous = select.value;
  select.replaceChildren(
    ...(emptyLabel === undefined ? [] : [el("option", { value: "" }, emptyLabel)]),
    ...options.map(([value, label]) => el("option", { value }, label)),
  );
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
}

const renderTeamSelect = onChange(() => {
  fillSelect(teamSelect, lists.teams.map((t) => [t.id, t.name]), "Sans équipe");
});
listRenderers.push(() => renderCategoryButtons(lists.categories));
listRenderers.push(() => renderTeamSelect(lists.teams));

// --- Section: queue -------------------------------------------------------

const queueList = el("ol", { class: "queue" });

const renderQueue = onChange(() => {
  if (!state.queue.length) {
    queueList.replaceChildren(el("li", { class: "muted empty" }, "Personne en attente."));
    return;
  }
  queueList.replaceChildren(...state.queue.map((q, i) => {
    const remove = el("button", {
      class: "small",
      onclick: () => act(remove, () => api("DELETE", `/api/queue/${q.participant_id}`)),
    }, "Retirer");
    return el("li", {}, el("span", { class: "muted" }, `${i + 1}.`), el("span", { class: "grow" }, q.name),
      i === 0 ? el("span", { class: "badge" }, "Prochain") : null, remove);
  }));
});
stateRenderers.push(() => renderQueue(state.queue));

// --- Section: participants --------------------------------------------------

const filterInput = el("input", { type: "search", class: "grow", placeholder: "Filtrer par nom",
  "aria-label": "Filtrer" });
const participantList = el("ul", { class: "people" });

function normalize(text) {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

const renderParticipants = onChange(() => {
  const queued = queuedIds();
  const riding = ridingBikes();
  const filter = normalize(filterInput.value.trim());
  const shown = lists.participants.filter((p) => normalize(p.name).includes(filter));
  if (!shown.length) {
    participantList.replaceChildren(el("li", { class: "muted empty" },
      lists.participants.length ? "Aucun nom ne correspond." : "Aucun participant inscrit."));
    return;
  }
  participantList.replaceChildren(...shown.map((p) => {
    let status;
    if (riding.has(p.id)) status = el("span", { class: "badge" }, `Sur le vélo ${riding.get(p.id)}`);
    else if (queued.has(p.id)) status = el("span", { class: "badge muted" }, "En file");
    else {
      status = el("button", {
        class: "small",
        onclick: () => act(status, () => api("POST", "/api/queue", { participant_id: p.id })),
      }, "Mettre en file");
    }
    const details = [p.category_name, p.team_name].filter(Boolean).join(" · ");
    return el("li", {}, el("span", { class: "grow" }, p.name, " ", el("span", { class: "muted" }, details)), status);
  }));
});
const participantsKey = () => [lists.participants, state && state.queue, state && state.bikes.map((b) => b.participant_id),
  filterInput.value];
listRenderers.push(() => renderParticipants(participantsKey()));
stateRenderers.push(() => renderParticipants(participantsKey()));
filterInput.addEventListener("input", () => renderParticipants(participantsKey()));

function buildLists() {
  $("queue").append(queueList);
  $("participants").append(el("div", { class: "row" }, filterInput), participantList);
}

// --- Section: bikes ----------------------------------------------------------

const bikeGrid = el("div", { class: "bikes" });
/** bike number -> { card, live: { remaining, distance, speed, cadence } } */
const bikeCards = new Map();

function raceBikes() {
  const race = state.race;
  if (!race || race.ended_at) return new Set();
  return new Set(race.entries.map((e) => e.bike_number));
}

/** People to offer for a free bike: the queue first, then everyone neither queued nor riding. */
function candidates() {
  const queued = queuedIds();
  const riding = ridingBikes();
  const waiting = state.queue.map((q) => [q.participant_id, `${q.name} (en file)`]);
  const others = lists.participants
    .filter((p) => !queued.has(p.id) && !riding.has(p.id))
    .sort((a, b) => a.name.localeCompare(b.name, "fr"))
    .map((p) => [p.id, p.name]);
  return [...waiting, ...others];
}

function liveValue(label) {
  const value = el("strong", {}, "–");
  return [el("div", { class: "fact" }, el("span", { class: "muted" }, label), value), value];
}

function buildBikeCard(bike, inRace, people) {
  const live = {};
  let select = null;
  const children = [el("div", { class: "bike-head" }, el("span", { class: "bike-number" }, `Vélo ${bike.number}`),
    inRace ? el("span", { class: "badge race" }, "Course") : null)];

  if (bike.status === "free") {
    select = el("select", { class: "grow", "aria-label": `Participant pour le vélo ${bike.number}` });
    fillSelect(select, people.map(([id, label]) => [id, label]), "Choisir…");
    const assign = el("button", {
      class: "primary",
      onclick: () => {
        if (!select.value) return showError("Choisissez un participant");
        act(assign, () => api("POST", "/api/relays", { participant_id: Number(select.value), bike_number: bike.number }));
      },
    }, "Attribuer");
    children.push(el("p", { class: "muted" }, "Libre"), el("div", { class: "row" }, select, assign));
  } else {
    children.push(el("p", { class: "big rider" }, bike.name));
    if (bike.status === "assigned") {
      children.push(el("p", { class: "muted" }, "En attente du premier coup de pédale"));
    } else {
      const facts = [];
      if (!inRace) {
        const [box, value] = liveValue("Reste"); live.remaining = value; facts.push(box);
      }
      for (const [key, label] of [["distance", "Distance"], ["speed", "Vitesse"], ["cadence", "Cadence"]]) {
        const [box, value] = liveValue(label); live[key] = value; facts.push(box);
      }
      children.push(el("div", { class: "facts live" }, ...facts));
    }
    const buttons = [];
    if (bike.status === "running" && !inRace) {
      const extend = el("button", {
        onclick: () => act(extend, () => api("POST", `/api/relays/${bike.relay_id}/extend`, { seconds: 60 })),
      }, "+1 min");
      buttons.push(extend);
    }
    const stop = el("button", {
      class: "danger",
      onclick: () => act(stop, () => api("POST", `/api/relays/${bike.relay_id}/stop`)),
    }, bike.status === "assigned" ? "Annuler" : "Arrêter");
    buttons.push(stop);
    children.push(el("div", { class: "row" }, ...buttons));
  }
  const card = el("article", { class: `bike-card bike-${bike.number}` }, ...children);
  card.style.borderColor = `var(--bike-${bike.number})`;
  return { card, live, select };
}

const renderBikeStructure = onChange(() => {
  const inRace = raceBikes();
  const people = candidates();
  // Keep a choice the operator was making on a free bike.
  const chosen = new Map([...bikeCards].filter(([, b]) => b.select).map(([n, b]) => [n, b.select.value]));
  bikeCards.clear();
  bikeGrid.replaceChildren(...state.bikes.map((bike) => {
    const built = buildBikeCard(bike, inRace.has(bike.number), people);
    const previous = chosen.get(bike.number);
    if (built.select && [...built.select.options].some((o) => o.value === previous)) built.select.value = previous;
    bikeCards.set(bike.number, built);
    return built.card;
  }));
});

function renderBikeValues() {
  for (const bike of state.bikes) {
    const built = bikeCards.get(bike.number);
    if (!built) continue;
    const { live } = built;
    if (live.remaining) {
      live.remaining.textContent = formatClock(bike.remaining_s);
      live.remaining.classList.toggle("warn", bike.remaining_s !== null && bike.remaining_s < 30);
    }
    if (live.distance) live.distance.textContent = formatDistance(bike.distance_m);
    if (live.speed) live.speed.textContent = formatSpeed(bike.speed_kmh);
    if (live.cadence) live.cadence.textContent = formatCadence(bike.cadence_rpm);
  }
}

const bikesKey = () => [
  state.bikes.map((b) => [b.number, b.status, b.relay_id, b.participant_id, b.name]),
  [...raceBikes()],
  state.bikes.some((b) => b.status === "free") ? candidates() : null,
];
stateRenderers.push(() => { renderBikeStructure(bikesKey()); renderBikeValues(); });
listRenderers.push(() => { if (state) { renderBikeStructure(bikesKey()); renderBikeValues(); } });

// --- Section: race ---------------------------------------------------------------

const raceStatus = el("div", { class: "race-status live" });
const raceForm = el("form", { class: "race-form" });
const raceKind = { value: "individual" };
const raceTarget = el("input", { type: "number", min: 1, step: 10, value: 500, size: 6, "aria-label": "Distance cible" });
const raceSelects = [1, 2, 3, 4].map((n) => el("select", { class: "grow", "aria-label": `Vélo ${n}` }));
const teamRaceHint = el("p", { class: "hint", hidden: true },
  "Course par équipes : retirez de la file les membres des équipes engagées, sinon ils peuvent partir sur un "
  + "vélo libre. Attribuez ensuite chaque coureur au vélo de son équipe depuis la carte du vélo.");
/** bike number -> progress bar and its label, for the running race */
const raceBars = new Map();

function buildRace() {
  const kinds = el("div", { class: "row choices", role: "radiogroup", "aria-label": "Type de course" },
    ...[["individual", "Individuelle"], ["team", "Équipes"]].map(([value, label]) => el("button", {
      type: "button", role: "radio", class: value === raceKind.value ? "choice selected" : "choice",
      onclick: (e) => {
        raceKind.value = value;
        for (const b of e.target.parentElement.children) b.classList.toggle("selected", b === e.target);
        teamRaceHint.hidden = value !== "team";
        for (const select of raceSelects) select.value = "";  // ids mean other things now
        renderRaceSelects([lists.participants, lists.teams, raceKind.value]);
      },
    }, label)));
  const prepare = el("button", { class: "primary", type: "submit" }, "Préparer la course");
  raceForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const key = raceKind.value === "team" ? "team_id" : "participant_id";
    const entries = raceSelects
      .map((select, i) => ({ bike_number: i + 1, [key]: Number(select.value) }))
      .filter((entry) => entry[key]);
    const target = Number(raceTarget.value);
    if (entries.length < 2) return showError("Choisissez au moins 2 coureurs");
    act(prepare, async () => {
      await api("POST", "/api/races", { kind: raceKind.value, target_m: target, entries });
      for (const select of raceSelects) select.value = "";
    });
  });
  raceForm.append(
    el("h3", {}, "Préparer une course"),
    kinds,
    el("div", { class: "row" }, el("label", {}, "Distance cible ", raceTarget, " m")),
    ...raceSelects.map((select, i) => el("div", { class: "row" },
      el("span", { class: "bike-number", style: `color: var(--bike-${i + 1})` }, `Vélo ${i + 1}`), select)),
    teamRaceHint,
    el("div", { class: "row" }, prepare),
  );
  $("race").append(raceStatus, raceForm);
}

const renderRaceSelects = onChange(() => {
  const options = raceKind.value === "team"
    ? lists.teams.map((t) => [t.id, t.name])
    : [...lists.participants].sort((a, b) => a.name.localeCompare(b.name, "fr")).map((p) => [p.id, p.name]);
  for (const select of raceSelects) fillSelect(select, options, "- hors course -");
});
listRenderers.push(() => renderRaceSelects([lists.participants, lists.teams, raceKind.value]));

function raceButton(label, cls, path, question) {
  const button = el("button", {
    class: cls,
    onclick: () => {
      if (question && !confirm(question)) return;
      act(button, () => api("POST", path));
    },
  }, label);
  return button;
}

const renderRaceStructure = onChange(() => {
  const race = state.race;
  raceBars.clear();
  raceForm.hidden = Boolean(race && !race.ended_at);
  if (!race) {
    raceStatus.replaceChildren();
    return;
  }
  const kind = race.kind === "team" ? "par équipes" : "individuelle";
  const title = el("h3", {}, `Course ${kind} - ${formatDistance(race.target_m)}`);
  if (race.ended_at) {
    const winner = race.entries.find((e) => e.bike_number === race.winner_bike);
    raceStatus.replaceChildren(title, el("p", { class: "big" },
      winner ? `Vainqueur : ${winner.name} (vélo ${winner.bike_number})` : "Course annulée"));
    return;
  }
  const rows = race.entries.map((entry) => {
    const bar = el("progress", { max: race.target_m, value: 0 });
    bar.style.accentColor = `var(--bike-${entry.bike_number})`;
    const label = el("span", { class: "muted" });
    raceBars.set(entry.bike_number, { bar, label });
    return el("div", { class: "row race-entry" },
      el("span", { class: "bike-number", style: `color: var(--bike-${entry.bike_number})` }, `Vélo ${entry.bike_number}`),
      el("span", { class: "grow" }, entry.name), race.started_at ? bar : null, race.started_at ? label : null);
  });
  const buttons = race.started_at
    ? [raceButton("Annuler la course", "danger", "/api/races/cancel", "Annuler la course en cours ?")]
    : [raceButton("Départ !", "primary", "/api/races/start"),
       raceButton("Annuler la course", "danger", "/api/races/cancel", "Annuler la course préparée ?")];
  raceStatus.replaceChildren(title, el("p", { class: "muted" }, race.started_at ? "En cours" : "Prête, en attente du départ"),
    ...rows, el("div", { class: "row" }, ...buttons));
});

function renderRaceValues() {
  if (!state.race) return;
  for (const entry of state.race.entries) {
    const shown = raceBars.get(entry.bike_number);
    if (!shown) continue;
    shown.bar.value = Math.min(entry.distance_m, state.race.target_m);
    shown.label.textContent = formatDistance(entry.distance_m);
  }
}

stateRenderers.push(() => {
  const race = state.race;
  renderRaceStructure(race && [race.id, race.started_at, race.ended_at, race.winner_bike,
    race.entries.map((e) => [e.bike_number, e.name])]);
  renderRaceValues();
});

// --- Section: settings (built when opened, rebuilt after each save) ---------

function ageInput(value, label) {
  return el("input", { type: "number", min: 0, max: 120, size: 3, value: value ?? "", placeholder: "-",
    "aria-label": label });
}

function optionalInt(input) {
  return input.value === "" ? null : Number(input.value);
}

/** A save button that runs the action then rebuilds the settings. */
function saveButton(label, action) {
  const button = el("button", {
    type: "button",
    onclick: () => act(button, async () => {
      await action();
      showNotice("Enregistré");
      await refreshLists();  // buildSettings reads lists.categories and lists.teams
      await buildSettings();
    }),
  }, label);
  return button;
}

function eventSettings(event) {
  const name = el("input", { class: "grow", value: event.name, "aria-label": "Nom" });
  const date = el("input", { type: "date", value: event.date, "aria-label": "Date" });
  const hours = el("input", { type: "number", min: 0, size: 3, value: Math.floor(event.duration_min / 60), "aria-label": "Heures" });
  const minutes = el("input", { type: "number", min: 0, max: 59, size: 3, value: event.duration_min % 60, "aria-label": "Minutes" });
  const goal = el("input", { inputmode: "decimal", size: 8, value: event.goal_km ?? "", placeholder: "aucun",
    "aria-label": "Objectif" });
  const relayMin = el("input", { inputmode: "decimal", size: 4, value: String(event.relay_duration_s / 60).replace(".", ","),
    "aria-label": "Durée de relais" });
  const save = saveButton("Enregistrer l'événement", async () => {
    const goalKm = goal.value.trim() ? parseDecimal(goal.value) : null;
    const relay = parseDecimal(relayMin.value);
    if (Number.isNaN(goalKm) || Number.isNaN(relay)) throw new Error("Valeur invalide");
    await api("PATCH", `/api/events/${event.id}`, {
      name: name.value.trim(), date: date.value, goal_km: goalKm,
      duration_min: Number(hours.value) * 60 + Number(minutes.value), relay_duration_s: Math.round(relay * 60),
    });
  });
  return el("div", {}, el("h3", {}, "Événement actif"),
    el("div", { class: "row" }, name, date),
    el("div", { class: "row" }, "Durée", hours, "h", minutes, "min ·", "Relais", relayMin, "min ·",
      "Objectif", goal, "km"),
    el("div", { class: "row" }, save));
}

function categorySettings(categories) {
  const rows = categories.map((c) => {
    const name = el("input", { class: "grow", value: c.name, "aria-label": "Nom de la catégorie" });
    const min = ageInput(c.min_age, "Âge minimum");
    const max = ageInput(c.max_age, "Âge maximum");
    const save = saveButton("Enregistrer", () => api("PATCH", `/api/categories/${c.id}`,
      { name: name.value.trim(), min_age: optionalInt(min), max_age: optionalInt(max) }));
    return el("div", { class: "row" }, name, "de", min, "à", max, "ans", save);
  });
  const newName = el("input", { class: "grow", placeholder: "Nouvelle catégorie", "aria-label": "Nouvelle catégorie" });
  const newMin = ageInput(null, "Âge minimum");
  const newMax = ageInput(null, "Âge maximum");
  const add = saveButton("Ajouter", () => {
    if (!newName.value.trim()) throw new Error("Nom obligatoire");
    return api("POST", "/api/categories",
      { name: newName.value.trim(), min_age: optionalInt(newMin), max_age: optionalInt(newMax) });
  });
  return el("div", {}, el("h3", {}, "Catégories (tranches d'âge, indicatives)"), ...rows,
    el("div", { class: "row" }, newName, "de", newMin, "à", newMax, "ans", add));
}

function teamSettings(teams) {
  const newName = el("input", { class: "grow", placeholder: "Nouvelle équipe", "aria-label": "Nouvelle équipe" });
  const add = saveButton("Ajouter", () => {
    if (!newName.value.trim()) throw new Error("Nom obligatoire");
    return api("POST", "/api/teams", { name: newName.value.trim() });
  });
  return el("div", {}, el("h3", {}, "Équipes"),
    el("p", {}, teams.length ? teams.map((t) => t.name).join(", ") : el("span", { class: "muted" }, "Aucune équipe.")),
    el("div", { class: "row" }, newName, add));
}

function bikeSettings(bikes) {
  return el("div", {}, el("h3", {}, "Vélos"), ...bikes.map((b) => {
    const color = el("input", { type: "color", value: b.color, "aria-label": `Couleur du vélo ${b.number}` });
    const rollout = el("input", { inputmode: "decimal", size: 5, value: String(b.rollout_m).replace(".", ","),
      "aria-label": `Développement du vélo ${b.number}` });
    const save = saveButton("Enregistrer", () => {
      const value = parseDecimal(rollout.value);
      if (Number.isNaN(value) || value <= 0) throw new Error("Développement invalide");
      return api("PATCH", `/api/bikes/${b.number}`, { color: color.value, rollout_m: value });
    });
    return el("div", { class: "row" }, el("span", { class: "bike-number" }, `Vélo ${b.number}`), color,
      "Développement", rollout, "m/tour", save);
  }));
}

async function buildSettings() {
  const body = $("settings-body");
  try {
    const bikes = await api("GET", "/api/bikes");
    const parts = [];
    if (state && state.event) {
      const event = (await api("GET", "/api/events")).find((e) => e.id === state.event.id);
      parts.push(eventSettings(event), categorySettings(lists.categories), teamSettings(lists.teams));
    } else {
      parts.push(el("p", { class: "hint" }, "Activez un événement pour régler ses catégories et ses équipes."));
    }
    parts.push(bikeSettings(bikes));
    body.replaceChildren(...parts);
  } catch (error) {
    showError(error.message);
  }
}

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
buildRegister();
buildLists();
$("bikes").append(bikeGrid);
buildRace();
$("settings").addEventListener("toggle", () => { if ($("settings").open) buildSettings(); });
connectLive(onState, setConnected);
setInterval(refreshLists, 5000);
