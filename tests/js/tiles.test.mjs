import { test } from "node:test";
import assert from "node:assert/strict";
import { assignedLines } from "../../pedalive/static/js/tiles.js";

test("an assigned rider is told to pedal to start", () => {
  assert.deepEqual(assignedLines("Léa", false), ["À toi, Léa !", "Pédale pour démarrer"]);
});

test("a rider in a prepared race waits for the signal", () => {
  assert.deepEqual(assignedLines("Léa", true), ["À toi, Léa !", "Départ au signal"]);
});
