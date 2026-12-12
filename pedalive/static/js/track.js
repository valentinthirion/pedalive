// Track geometry and motion smoothing for the big screen. No DOM here:
// tested with `node --test tests/js/`.

/** One lap of the virtual track, in metres. */
export const LAP_M = 400;

/** Relay distance -> position on the lap (fraction in [0, 1[) and completed laps. */
export function lapPosition(distance_m) {
  const laps = Math.floor(distance_m / LAP_M);
  return { fraction: (distance_m - laps * LAP_M) / LAP_M, laps };
}

/**
 * Point on a stadium-shaped track (two straights, two half circles) inside box.
 * fraction 0 = middle of the bottom straight; runners go counterclockwise on
 * screen (right along the bottom, up the right bend). Lanes 0..3, inside out.
 */
export function stadiumPoint(fraction, box, lane) {
  const spacing = box.height / 14;
  const radius = box.height / 2 - spacing / 2 - (3 - lane) * spacing;
  const cy = box.y + box.height / 2;
  const leftCx = box.x + box.height / 2;
  const rightCx = box.x + box.width - box.height / 2;
  const straight = rightCx - leftCx;
  const bend = Math.PI * radius;
  let d = (((fraction % 1) + 1) % 1) * (2 * straight + 2 * bend);

  if (d < straight / 2) return { x: box.x + box.width / 2 + d, y: cy + radius };
  d -= straight / 2;
  if (d < bend) {
    const a = d / radius;
    return { x: rightCx + radius * Math.sin(a), y: cy + radius * Math.cos(a) };
  }
  d -= bend;
  if (d < straight) return { x: rightCx - d, y: cy - radius };
  d -= straight;
  if (d < bend) {
    const a = d / radius;
    return { x: leftCx - radius * Math.sin(a), y: cy - radius * Math.cos(a) };
  }
  d -= bend;
  return { x: leftCx + d, y: cy + radius };
}

/**
 * Move the displayed distance towards the real one. Data arrives every 0,5 s
 * in 6 m steps; this runs every frame so runners glide. Never slides backwards:
 * a lower target (new relay, restart) or a gap over 100 m is applied at once.
 */
export function approach(shown, target, dt_s) {
  if (target < shown || target - shown > 100) return target;
  return shown + (target - shown) * (1 - Math.exp(-4 * dt_s));
}

/** Draw the name on the left of a runner on the right half of the track, so it stays on screen. */
export function labelOnLeft(point, box) {
  return point.x > box.x + box.width / 2;
}
