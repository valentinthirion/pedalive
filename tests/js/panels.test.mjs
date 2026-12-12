import { test } from "node:test";
import assert from "node:assert/strict";

import { buildPanels, panelAt } from "../../pedalive/static/js/panels.js";

const rankings = {
  categories: [
    { category: "Enfants", rows: [] },
    { category: "Adultes", rows: [{ name: "Alice", distance_m: 1500 }, { name: "Chloé", distance_m: 850 }] },
  ],
  teams: [{ name: "Rouge", distance_m: 0 }],
  speed: [{ name: "Chloé", max_speed_kmh: 32 }],
};

test("buildPanels: categories with relays, then teams, then speed record", () => {
  const panels = buildPanels(rankings);
  assert.deepEqual(panels.map((p) => p.title), ["Adultes", "Record de vitesse"]);
  assert.deepEqual(panels[0].rows, [{ name: "Alice", value: "1,50 km" }, { name: "Chloé", value: "850 m" }]);
  assert.deepEqual(panels[1].rows, [{ name: "Chloé", value: "32,0 km/h" }]);
});

test("buildPanels: teams shown once a team has ridden", () => {
  const withTeam = { ...rankings, teams: [{ name: "Rouge", distance_m: 2300 }, { name: "Bleu", distance_m: 0 }] };
  const teams = buildPanels(withTeam).find((p) => p.title === "Équipes");
  assert.deepEqual(teams.rows, [{ name: "Rouge", value: "2,30 km" }, { name: "Bleu", value: "0 m" }]);
});

test("buildPanels: no speed record panel at 0 km/h, nothing when rankings is null", () => {
  assert.equal(buildPanels({ ...rankings, speed: [{ name: "A", max_speed_kmh: 0 }] })
    .some((p) => p.title === "Record de vitesse"), false);
  assert.deepEqual(buildPanels(null), []);
});

test("buildPanels: at most 5 rows per panel", () => {
  const rows = Array.from({ length: 7 }, (_, i) => ({ name: `P${i}`, distance_m: 1000 - i }));
  const panels = buildPanels({ categories: [{ category: "Adultes", rows }], teams: [], speed: [] });
  assert.equal(panels[0].rows.length, 5);
});

test("panelAt rotates every 8 s", () => {
  const panels = [{ title: "A" }, { title: "B" }, { title: "C" }];
  assert.equal(panelAt(panels, 0).title, "A");
  assert.equal(panelAt(panels, 8000).title, "B");
  assert.equal(panelAt(panels, 24000).title, "A");
  assert.equal(panelAt([], 1000), null);
});
