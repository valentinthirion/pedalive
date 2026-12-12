import { test } from "node:test";
import assert from "node:assert/strict";

import {
  formatCadence, formatClock, formatDate, formatDistance, formatEuros, formatKm, formatSpeed, parseDecimal,
} from "../../pedalive/static/js/format.js";

const NBSP = " ";

test("formatClock", () => {
  assert.equal(formatClock(null), "–");
  assert.equal(formatClock(0), "0:00");
  assert.equal(formatClock(245), "4:05");
  assert.equal(formatClock(299.2), "5:00");
  assert.equal(formatClock(3723), "1:02:03");
});

test("formatDistance", () => {
  assert.equal(formatDistance(0), "0 m");
  assert.equal(formatDistance(850.4), "850 m");
  assert.equal(formatDistance(999.6), "1,00 km");
  assert.equal(formatDistance(1250), "1,25 km");
});

test("formatKm", () => {
  assert.equal(formatKm(12.34), "12,3 km");
  assert.equal(formatKm(0), "0,0 km");
});

test("formatSpeed and formatCadence", () => {
  assert.equal(formatSpeed(21.6), "21,6 km/h");
  assert.equal(formatSpeed(0), "0,0 km/h");
  assert.equal(formatCadence(59.6), "60 tr/min");
});

test("formatEuros", () => {
  assert.equal(formatEuros(0), "0,00" + NBSP + "€");
  assert.equal(formatEuros(1234.56), "1" + NBSP + "234,56" + NBSP + "€");
  assert.equal(formatEuros(1234567.8), "1" + NBSP + "234" + NBSP + "567,80" + NBSP + "€");
  assert.equal(formatEuros(999.999), "1" + NBSP + "000,00" + NBSP + "€");
});

test("formatDate", () => {
  assert.equal(formatDate("2027-03-20"), "20/03/2027");
});

test("parseDecimal", () => {
  assert.equal(parseDecimal("5,5"), 5.5);
  assert.equal(parseDecimal(" 6.25 "), 6.25);
  assert.equal(parseDecimal("12"), 12);
  assert.ok(Number.isNaN(parseDecimal("abc")));
  assert.ok(Number.isNaN(parseDecimal("")));
  assert.ok(Number.isNaN(parseDecimal("5,5,5")));
});
