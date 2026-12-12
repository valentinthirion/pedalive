import { test } from "node:test";
import assert from "node:assert/strict";

import { LAP_M, approach, labelOnLeft, lapPosition, stadiumPoint } from "../../pedalive/static/js/track.js";

const BOX = { x: 0, y: 0, width: 1000, height: 400 };

test("lap length is 400 m", () => {
  assert.equal(LAP_M, 400);
});

test("lapPosition", () => {
  assert.deepEqual(lapPosition(0), { fraction: 0, laps: 0 });
  assert.deepEqual(lapPosition(500), { fraction: 0.25, laps: 1 });
  assert.deepEqual(lapPosition(800), { fraction: 0, laps: 2 });
});

test("stadiumPoint: start in the middle of the bottom straight, half lap in the middle of the top one", () => {
  const start = stadiumPoint(0, BOX, 0);
  assert.ok(Math.abs(start.x - 500) < 1e-9);
  assert.ok(start.y > 250, `start.y=${start.y}`);
  const half = stadiumPoint(0.5, BOX, 0);
  assert.ok(Math.abs(half.x - 500) < 1e-9);
  assert.ok(half.y < 150, `half.y=${half.y}`);
});

test("stadiumPoint: a quarter lap later the runner is on the right (counterclockwise on screen)", () => {
  assert.ok(stadiumPoint(0.25, BOX, 0).x > 700);
  assert.ok(stadiumPoint(0.75, BOX, 0).x < 300);
});

test("stadiumPoint: stays in the box and is continuous", () => {
  for (const lane of [0, 1, 2, 3]) {
    let previous = stadiumPoint(0, BOX, lane);
    for (let i = 1; i <= 1000; i++) {
      const p = stadiumPoint(i / 1000, BOX, lane);
      assert.ok(p.x >= 0 && p.x <= 1000 && p.y >= 0 && p.y <= 400, `out of box at ${i} lane ${lane}`);
      assert.ok(Math.hypot(p.x - previous.x, p.y - previous.y) < 5, `jump at ${i} lane ${lane}`);
      previous = p;
    }
  }
});

test("stadiumPoint: outer lanes are farther from the centre", () => {
  const distance = (p) => Math.hypot(p.x - 500, p.y - 200);
  for (const fraction of [0, 0.2, 0.5, 0.7]) {
    assert.ok(distance(stadiumPoint(fraction, BOX, 3)) > distance(stadiumPoint(fraction, BOX, 0)));
  }
});

test("approach: smooth forward, jump on reset or big gap", () => {
  const mid = approach(100, 106, 0.5);
  assert.ok(mid > 100 && mid < 106);
  assert.ok(Math.abs(approach(100, 106, 10) - 106) < 1e-6);
  assert.equal(approach(300, 6, 0.016), 6);      // new relay: back to the start line, no sliding backwards
  assert.equal(approach(0, 250, 0.016), 250);    // gap over 100 m: jump
  assert.equal(approach(50, 50, 0.016), 50);
});

test("labels go left of the runner on the right half, right of it on the left half", () => {
  const box = { x: 0, y: 0, width: 1000, height: 400 };
  assert.equal(labelOnLeft(stadiumPoint(0.25, box, 3), box), true);   // right bend
  assert.equal(labelOnLeft(stadiumPoint(0.75, box, 3), box), false);  // left bend
});
