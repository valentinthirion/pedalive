// French number, time and date formatting for the PédaLive pages. No DOM here:
// tested with `node --test tests/js/`.

const NBSP = " ";

/** Fixed decimals with a decimal comma: decimal(21.64, 1) -> "21,6". */
function decimal(value, digits) {
  return value.toFixed(digits).replace(".", ",");
}

/** Seconds -> "4:05" or "1:02:03" (rounded up: 299.2 s still shows 5:00). */
export function formatClock(seconds) {
  if (seconds === null || seconds === undefined) return "–";
  const total = Math.ceil(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** Metres -> "850 m" under 1 km, then "1,25 km". */
export function formatDistance(m) {
  const rounded = Math.round(m);
  return rounded < 1000 ? `${rounded} m` : `${decimal(m / 1000, 2)} km`;
}

export function formatKm(km) {
  return `${decimal(km, 1)} km`;
}

export function formatSpeed(kmh) {
  return `${decimal(kmh, 1)} km/h`;
}

export function formatCadence(rpm) {
  return `${Math.round(rpm)} tr/min`;
}

/** 1234.56 -> "1 234,56 €" with non-breaking spaces (written by hand: Intl spacing varies). */
export function formatEuros(amount) {
  const cents = Math.round(amount * 100);
  const units = String(Math.floor(cents / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  return `${units},${String(cents % 100).padStart(2, "0")}${NBSP}€`;
}

/** "2027-03-20" -> "20/03/2027". */
export function formatDate(iso) {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

/** "5,5" or "5.5" -> 5.5; NaN when empty or invalid. */
export function parseDecimal(text) {
  const cleaned = String(text).trim().replace(",", ".");
  return /^-?\d+(\.\d+)?$/.test(cleaned) ? Number(cleaned) : NaN;
}
