// Bike tile wording for the big screen. No DOM here: tested with `node --test tests/js/`.

/** Lines of an assigned bike's tile. A race rider starts on the operator's signal, not by pedalling. */
export function assignedLines(name, inRace) {
  return [`À toi, ${name} !`, inRace ? "Départ au signal" : "Pédale pour démarrer"];
}
