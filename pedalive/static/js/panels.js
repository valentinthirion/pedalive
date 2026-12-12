// Ranking panels for the big screen and their rotation. No DOM here:
// tested with `node --test tests/js/`.

import { formatDistance, formatSpeed } from "./format.js";

/** Rankings from the live state -> panels to rotate: [{title, rows: [{name, value}]}]. */
export function buildPanels(rankings, limit = 5) {
  if (!rankings) return [];
  const panels = [];
  for (const category of rankings.categories) {
    if (!category.rows.length) continue;
    panels.push({
      title: category.category,
      rows: category.rows.slice(0, limit).map((r) => ({ name: r.name, value: formatDistance(r.distance_m) })),
    });
  }
  if (rankings.teams.some((t) => t.distance_m > 0)) {
    panels.push({
      title: "Équipes",
      rows: rankings.teams.slice(0, limit).map((t) => ({ name: t.name, value: formatDistance(t.distance_m) })),
    });
  }
  if (rankings.speed.length && rankings.speed[0].max_speed_kmh > 0) {
    panels.push({
      title: "Record de vitesse",
      rows: rankings.speed.slice(0, limit).map((s) => ({ name: s.name, value: formatSpeed(s.max_speed_kmh) })),
    });
  }
  return panels;
}

/** The panel to show at now_ms: a new one every period_ms. */
export function panelAt(panels, now_ms, period_ms = 8000) {
  if (!panels.length) return null;
  return panels[Math.floor(now_ms / period_ms) % panels.length];
}
