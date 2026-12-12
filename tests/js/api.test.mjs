import { mock, test } from "node:test";
import assert from "node:assert/strict";

import { connectLive, errorMessage } from "../../pedalive/static/js/api.js";

test("errorMessage: French detail is kept", () => {
  assert.equal(errorMessage(400, { detail: "Déjà dans la file" }), "Déjà dans la file");
});

test("errorMessage: validation errors name the field in French", () => {
  const detail = [{ loc: ["body", "relay_duration_s"], msg: "Input should be greater than 0" }];
  assert.equal(errorMessage(422, { detail }), "Valeur invalide : durée de relais");
  assert.equal(errorMessage(422, { detail: [{ loc: ["body", "unknown_field"] }] }), "Valeur invalide : unknown_field");
  assert.equal(errorMessage(500, null), "Erreur 500");
});

/** Minimal WebSocket stand-in: records instances, lets the test drive events. */
class FakeSocket {
  static instances = [];
  constructor(url) {
    this.url = url;
    this.closed = false;
    FakeSocket.instances.push(this);
  }
  close() {
    this.closed = true;
  }
}

test("connectLive reconnects when the server goes silent for 3 s", () => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"] });
  globalThis.WebSocket = FakeSocket;
  globalThis.location = { protocol: "http:", host: "mac.local:8000" };
  FakeSocket.instances = [];
  const statuses = [];
  const states = [];
  try {
    connectLive((s) => states.push(s), (connected) => statuses.push(connected));
    const first = FakeSocket.instances[0];
    assert.equal(first.url, "ws://mac.local:8000/ws");
    first.onopen();
    first.onmessage({ data: '{"n": 1}' });
    mock.timers.tick(2500);                    // still fresh
    assert.equal(FakeSocket.instances.length, 1);
    mock.timers.tick(1500);                    // 4 s without a message: dead link
    assert.ok(first.closed);
    assert.deepEqual(statuses, [true, false]);
    assert.equal(FakeSocket.instances.length, 2);
    first.onclose && first.onclose();          // a late close event must not open a third socket
    mock.timers.tick(2500);
    assert.equal(FakeSocket.instances.length, 2);
    assert.deepEqual(states, [{ n: 1 }]);
  } finally {
    mock.timers.reset();
  }
});

test("connectLive reconnects 2 s after the server closes the connection", () => {
  mock.timers.enable({ apis: ["setTimeout", "setInterval", "Date"] });
  globalThis.WebSocket = FakeSocket;
  globalThis.location = { protocol: "http:", host: "localhost:8000" };
  FakeSocket.instances = [];
  try {
    connectLive(() => {}, () => {});
    FakeSocket.instances[0].onopen();
    FakeSocket.instances[0].onclose();
    mock.timers.tick(1900);
    assert.equal(FakeSocket.instances.length, 1);
    mock.timers.tick(200);
    assert.equal(FakeSocket.instances.length, 2);
  } finally {
    mock.timers.reset();
  }
});
