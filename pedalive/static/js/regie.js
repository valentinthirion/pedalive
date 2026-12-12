// Control page. Names typed by users are only ever shown with textContent.

import { connectLive } from "./api.js";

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

// --- Live connection ------------------------------------------------------

function setConnected(connected) {
  const badge = $("connection");
  badge.textContent = connected ? "Connecté" : "Déconnecté - nouvelle tentative…";
  badge.className = `connection ${connected ? "on" : "off"}`;
  document.body.classList.toggle("stale", !connected);
}

function onState(newState) {
  state = newState;
  for (const bike of state.bikes) {
    document.documentElement.style.setProperty(`--bike-${bike.number}`, bike.color);
  }
}

connectLive(onState, setConnected);
