// Big screen: no interaction, everything comes from the live state.
// Names are only ever shown with textContent or canvas fillText.

import { connectLive } from "./api.js";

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

connectLive(onState, setConnected);
