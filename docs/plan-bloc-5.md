# PédaLive - Bloc 5 : page régie - Plan d'implémentation

> **Pour les agents :** sous-skill requis : superpowers:subagent-driven-development ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`).

**Objectif :** une page web de régie, servie par le serveur PédaLive, qui permet à l'animateur d'inscrire en quelques secondes, de suivre et piloter les 4 vélos, la file, les courses, les dons et l'événement.

**Architecture :** une page HTML, une feuille CSS et trois modules JavaScript natifs (ES modules, sans compilation ni bibliothèque). L'état en direct arrive par le WebSocket `/ws` (toutes les 0,5 s) ; les actions passent par l'API JSON du bloc 4. Les fonctions de mise en forme, sans DOM, sont testées avec `node --test`. Le reste de l'interface est vérifié à la main dans Chrome.

**Pile :** HTML, CSS, JavaScript natif ; FastAPI `StaticFiles` ; tests Python (pytest) et JavaScript (`node --test`, intégré à Node, aucun paquet npm).

**Spec :** [docs/conception.md](conception.md), section 3 « Page régie ». API : [docs/plan-bloc-4.md](plan-bloc-4.md).

## Contraintes globales

- Conception : « Pages web en HTML/JS simple, sans étape de compilation, utilisées dans Google Chrome. »
- Inscription en quelques secondes : nom, catégorie, équipe facultative. Saisie par l'animateur. La même page peut être ouverte sur un second appareil (`python -m pedalive --sim --host 0.0.0.0`).
- File unique, attribution automatique, modifiable à la main. Relais de 5 min par défaut, prolongeable (+1 min) ou arrêtable en un clic.
- Lancement des courses, saisie des dons, création et sélection des événements.
- Code en anglais ; tout texte affiché en français. Nombres à la française : `21,6 km/h`, `1 234,56 €`, dates `JJ/MM/AAAA`.
- Identité visuelle neutre PédaLive (décision du 12/12/2026) : couleurs des 4 vélos (en base), police système, pas de logo.
- Aucune dépendance ajoutée. Node.js sert uniquement à lancer les tests JavaScript.
- Sécurité de l'affichage : les noms saisis ne sont jamais insérés avec `innerHTML` ; toujours `textContent` ou `createElement`.

## Décisions de ce plan (à valider à la relecture)

1. **Une seule page** `/regie`, en sections. Sur grand écran de Mac : deux colonnes (à gauche inscription, file et participants ; à droite vélos et course). Sur un appareil étroit : une colonne. `/` redirige vers `/regie`.
2. **Inscription :** la catégorie se choisit avec 3 gros boutons (la dernière utilisée reste sélectionnée), l'équipe dans une liste facultative. Entrée valide, le champ nom se vide et garde le focus. Le participant est mis en file directement.
3. **Confirmation** demandée seulement pour les actions irréversibles : démarrer l'événement, annuler une course. « Arrêter » et « +1 min » restent en un clic, comme la conception le demande.
4. **Double clic :** un bouton est désactivé pendant sa requête. Toute erreur de l'API s'affiche dans un bandeau en haut de page pendant 6 s.
5. **Connexion perdue :** un indicateur passe à « Déconnecté - nouvelle tentative… », les valeurs en direct sont grisées, et la page se reconnecte toute seule toutes les 2 s.
6. **Listes hors état en direct** (participants, équipes, catégories, événements) : rechargées au chargement, après chaque action, et toutes les 5 s (pour voir les inscriptions faites sur le second appareil).
7. **Durcissement de l'API** (points différés du bloc 4, maintenant qu'un vrai client l'utilise) : valeur `null` sur un champ obligatoire → 400 en français au lieu de 500 ; durées, distance cible et prolongation strictement positives.
8. **Course par équipes** (point différé du bloc 4) : la section course rappelle que les membres d'une équipe en course doivent être retirés de la file pour ne pas partir sur un autre vélo.

## Points de vigilance (Review Focus)

1. **Serveur redémarré ou Wi-Fi coupé** : la page se reconnecte seule, et pendant la coupure rien n'a l'air « en direct ». Vérification manuelle (étape finale).
2. **Double clic sur Inscrire, Attribuer, Préparer** : une seule action part ; une erreur 400 s'affiche lisiblement sans bloquer la page. Tâches 4 à 7.
3. **Deux appareils ouverts** : une inscription sur l'un apparaît sur l'autre en moins de 5 s. Vérification manuelle.
4. **Nom avec caractères spéciaux** (`D'Hondt`, `Zoë`, `<b>Léa</b>`) : affiché tel quel, jamais interprété comme HTML. Tâche 5 et vérification manuelle.
5. **Aucun événement actif, ou pas encore démarré** : la page reste utilisable pour créer, choisir et démarrer un événement ; les autres sections expliquent pourquoi elles sont inactives. Tâche 4.

---

## Structure des fichiers

```
pedalive/static/regie.html        la page
pedalive/static/css/pedalive.css  styles (partagés avec le grand écran au bloc 6)
pedalive/static/js/format.js      mise en forme française, sans DOM (testée)
pedalive/static/js/api.js         appels JSON + connexion en direct avec reconnexion
pedalive/static/js/regie.js       interface de la régie
tests/js/format.test.mjs          tests node --test
tests/test_app.py                 + service des fichiers statiques, durcissement API
```

---

### Task 1: API - durcissement et participant dans l'état des vélos

**Fichiers :** modifier `pedalive/app.py`, `pedalive/live.py`, `tests/test_app.py`, `tests/test_live.py`

**Interfaces :**
- Produit :
  - chaque vélo de `state()["bikes"]` gagne `participant_id` (`None` si libre) : la régie en a besoin pour savoir qui roule.
  - `EventIn`/`EventPatch` : `duration_min`, `relay_duration_s` avec `Field(gt=0)` ; `RaceIn.target_m` `Field(gt=0)` ; `ExtendIn.seconds` `Field(gt=0)` ; `BikePatch.rollout_m` `Field(gt=0)`. Erreur Pydantic → 422 (comportement FastAPI par défaut, gardé).
  - `_fields()` : une valeur `None` envoyée explicitement pour un champ obligatoire (`name`, `date`, `duration_min`, `relay_duration_s`, `donations_eur`) lève `ValueError("Champ obligatoire : <nom>")` → 400. `goal_km`, `min_age`, `max_age` acceptent `null` (effacement).

- [ ] **Étape 1 : tests qui échouent**
  - `test_live.py::test_bike_state_has_participant_id` : vélo attribué → `participant_id` égal à celui d'Alice ; vélo libre → `None`.
  - `test_app.py::test_null_on_required_field_is_400` : `PATCH /api/events/{id}` `{"name": null}` → 400, `detail == "Champ obligatoire : name"`.
  - `test_app.py::test_goal_can_be_cleared` : `PATCH` `{"goal_km": null}` → 200 et `goal_km is None`.
  - `test_app.py::test_negative_values_rejected` : `extend` `{"seconds": -60}` → 422 ; `POST /api/events` avec `duration_min: 0` → 422.
- [ ] **Étape 2 :** `.venv/bin/pytest -q` → ces tests échouent.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 5 : commit** `fix: API plus stricte et participant dans l'état des vélos`

---

### Task 2: mise en forme française (format.js)

**Fichiers :** créer `pedalive/static/js/format.js`, `tests/js/format.test.mjs`

**Interfaces :**
- Produit (exports ES) :
  - `formatClock(seconds: number | null) -> string` : `null` → `"–"` ; arrondi vers le haut à la seconde ; `"4:05"`, `"0:00"`, `"1:02:03"` à partir d'une heure.
  - `formatDistance(m: number) -> string` : sous 1 000 m `"850 m"` (entier) ; sinon km à 2 décimales `"1,25 km"`.
  - `formatKm(km: number) -> string` : 1 décimale, `"12,3 km"`.
  - `formatSpeed(kmh: number) -> string` : `"21,6 km/h"`.
  - `formatCadence(rpm: number) -> string` : entier, `"60 tr/min"`.
  - `formatEuros(x: number) -> string` : `"1 234,56 €"` avec espaces insécables (` `) comme séparateur de milliers et avant `€`. Écrit à la main (pas `Intl`, dont les espaces varient selon la version).
  - `formatDate(iso: string) -> string` : `"2027-03-20"` → `"20/03/2027"`.
  - `parseDecimal(text: string) -> number` : accepte virgule ou point (`"5,5"` → `5.5`), `NaN` si invalide ou vide.

- [ ] **Étape 1 : tests qui échouent** (`tests/js/format.test.mjs`, `import { test } from "node:test"`, `import assert from "node:assert/strict"`, import relatif de `../../pedalive/static/js/format.js`) : un `test()` par fonction, avec les valeurs ci-dessus, plus `formatClock(299.2) === "5:00"`, `formatEuros(0) === "0,00 €"`, `formatEuros(1234567.8) === "1 234 567,80 €"`, `formatDistance(999.6) === "1,00 km"`, `parseDecimal("abc")` est `NaN`.
- [ ] **Étape 2 :** `node --test tests/js/` → FAIL (module introuvable).
- [ ] **Étape 3 :** implémenter `format.js`.
- [ ] **Étape 4 :** `node --test tests/js/` → tout passe ; `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 5 :** README, section Développement : ajouter `node --test tests/js/`.
- [ ] **Étape 6 : commit** `feat: mise en forme française pour les pages`

---

### Task 3: service des pages et squelette de la régie

**Fichiers :** modifier `pedalive/app.py`, `pyproject.toml`, `tests/test_app.py` ; créer `pedalive/static/regie.html`, `pedalive/static/css/pedalive.css`, `pedalive/static/js/api.js`, `pedalive/static/js/regie.js`

**Interfaces :**
- Produit :
  - `app.mount("/static", StaticFiles(directory=<dossier static du paquet>))`, `GET /regie` → `regie.html`, `GET /` → redirection 307 vers `/regie`. `pyproject.toml` : `[tool.setuptools.package-data] pedalive = ["static/**/*"]`.
  - `api.js` :
    - `api(method: string, path: string, body?: object) -> Promise<any>` : `fetch` JSON ; si la réponse n'est pas OK, lève `Error(detail)` (le `detail` français de l'API, ou un message lisible pour une erreur 422 : `"Valeur invalide : <champ>"`).
    - `connectLive(onState: (state) => void, onStatus: (connected: boolean) => void) -> void` : WebSocket vers `/ws` (même hôte que la page), reconnexion 2 s après une fermeture.
  - `regie.html` : en-tête (titre « PédaLive - Régie », indicateur de connexion, bandeau d'erreur), et une `<section>` vide par zone : `#event`, `#register`, `#queue`, `#participants`, `#bikes`, `#race`, `#settings` (repliée dans un `<details>`).
  - `regie.js` : `showError(message)`, `withButton(button, action)` (désactive le bouton pendant `action`, affiche l'erreur éventuelle), branchement de `connectLive` sur l'indicateur.
  - `pedalive.css` : variables `--bike-1` à `--bike-4` (remplies depuis l'état), mise en page 2 colonnes au-delà de 1 100 px, gros boutons tactiles (au moins 44 px de haut), bandeau d'erreur rouge, classe `.stale` qui grise les valeurs en direct.

- [ ] **Étape 1 : tests qui échouent** (`tests/test_app.py`)
  - `test_regie_page_served` : `GET /regie` → 200, `text/html`, contient `"PédaLive - Régie"`.
  - `test_root_redirects_to_regie` : `GET /` sans suivre la redirection → 307, `location == "/regie"`.
  - `test_static_js_served` : `GET /static/js/format.js` → 200, contient `export function formatClock`.
- [ ] **Étape 2 :** `.venv/bin/pytest -q` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `.venv/bin/pytest -q` et `node --test tests/js/` → tout passe ; `node --check` sur chaque fichier de `pedalive/static/js/`.
- [ ] **Étape 5 : contrôle rapide** : `python -m pedalive --sim`, `curl -s localhost:8000/regie | head` affiche la page.
- [ ] **Étape 6 : commit** `feat: service des pages et squelette de la régie`

---

### Task 4: section Événement

**Fichiers :** modifier `regie.html`, `regie.js`, `pedalive.css`

**Comportement :**
- Liste déroulante des événements (`GET /api/events`, libellé `"<nom> - JJ/MM/AAAA"`), bouton « Activer ». Formulaire replié « Nouvel événement » : nom, date (`<input type="date">`), durée en heures et minutes (converties en `duration_min`), objectif en km facultatif, durée de relais en minutes (5 par défaut).
- Bandeau d'état : statut (« Pas démarré » / « En cours » / « Terminé »), temps restant (`formatClock`), km cumulés, nombre de relais, objectif s'il existe.
- Bouton « Démarrer l'événement » visible seulement si pas démarré, avec `confirm("Démarrer l'événement maintenant ?")`.
- Dons : champ `parseDecimal` + bouton « Enregistrer », montant affiché avec `formatEuros`.
- Sans événement actif : les sections inscription, file, vélos et course affichent « Choisissez ou créez un événement » et leurs boutons sont désactivés. Avant le démarrage : « L'événement n'a pas démarré » dans les sections vélos et course.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check pedalive/static/js/*.js`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : contrôle par l'API** avec le serveur `--sim` : les appels faits par la page (créer, activer, démarrer, dons) répondent 200 quand on les rejoue avec `curl` avec les mêmes corps JSON que `regie.js`.
- [ ] **Étape 4 : commit** `feat: régie - section événement`

---

### Task 5: inscription, file et participants

**Fichiers :** modifier `regie.html`, `regie.js`, `pedalive.css`

**Comportement :**
- Inscription (décision 2) : `POST /api/participants` avec `enqueue: true`. Après succès : nom vidé, focus remis, message bref « <nom> inscrit et mis en file ».
- File (depuis l'état en direct) : liste numérotée, le premier marqué « Prochain », bouton « Retirer » par ligne (`DELETE /api/queue/{id}`).
- Participants (`GET /api/participants`, rechargé selon la décision 6) : champ de filtre par nom ; pour chaque personne : nom, catégorie, équipe, statut (« En file », « Sur le vélo N », ou bouton « Mettre en file »). Le statut se déduit de `state.queue` et de `state.bikes[].participant_id`.
- Tous les noms affichés via `textContent`.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe ; `grep -n "innerHTML" pedalive/static/js/` ne renvoie que des affectations à `""` (vidage).
- [ ] **Étape 3 : contrôle par l'API** : inscrire `D'Hondt`, `Zoë` et `<b>Léa</b>` via les mêmes appels que la page ; ils figurent tels quels dans `GET /api/participants`.
- [ ] **Étape 4 : commit** `feat: régie - inscription, file et participants`

---

### Task 6: vélos

**Fichiers :** modifier `regie.html`, `regie.js`, `pedalive.css`

**Comportement :** 4 cartes, bordure à la couleur du vélo.
- Libre : « Libre » + liste des participants ni en file ni en selle, triée, et des personnes en file (en tête), bouton « Attribuer » (`POST /api/relays`).
- Attribué : nom + « En attente du premier coup de pédale ».
- En cours : nom, temps restant (`formatClock`, en rouge sous 30 s), distance du relais, vitesse, cadence ; boutons « +1 min » (`extend`) et « Arrêter » (`stop`).
- En course : badge « Course », pas de temps restant.
- Valeurs en direct grisées (`.stale`) quand la connexion est perdue.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : commit** `feat: régie - vélos`

---

### Task 7: course

**Fichiers :** modifier `regie.html`, `regie.js`, `pedalive.css`

**Comportement :**
- Sans course : formulaire « Préparer une course » : type (Individuelle / Équipes), distance cible en mètres, une ligne par vélo avec une liste (participants ou équipes selon le type ; vide = vélo hors course). Rappel de la décision 8 pour le type Équipes. Bouton « Préparer » (`POST /api/races`).
- Course préparée : liste des engagés, bouton « Départ ! » (`POST /api/races/start`), bouton « Annuler la course » avec confirmation.
- Course en cours : barre de progression par vélo (distance / cible, couleur du vélo), bouton « Annuler la course ».
- Course terminée (affichée 30 s par l'API) : « Vainqueur : <nom> (vélo N) », ou « Course annulée ».

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : contrôle par l'API** : rejouer avec `curl` la préparation d'une course par équipes telle que la page l'envoie → 200.
- [ ] **Étape 4 : commit** `feat: régie - courses`

---

### Task 8: réglages

**Fichiers :** modifier `regie.html`, `regie.js`, `pedalive.css`

**Comportement** (section repliée « Réglages ») :
- Catégories : nom, âge min, âge max modifiables (`PATCH /api/categories/{id}`) ; ajout d'une catégorie.
- Équipes : liste et ajout.
- Vélos : couleur (`<input type="color">`) et développement en m/tour (`parseDecimal`) par vélo.
- Événement actif : nom, date, durée, objectif, durée de relais modifiables (`PATCH /api/events/{id}`).

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : README** : section « Régie » (adresse `http://127.0.0.1:8000/regie`, second appareil avec `--host 0.0.0.0` et l'adresse IP du Mac).
- [ ] **Étape 4 : commit** `feat: régie - réglages`

---

## Vérification finale dans Chrome (manuelle)

L'interface n'a pas de tests automatiques de navigateur (pas de dépendance ajoutée pour ça). À faire une fois, serveur lancé avec `python -m pedalive --sim --host 0.0.0.0` :

1. Créer, activer, démarrer un événement de 30 min. Saisir 50 € de dons.
2. Inscrire 6 personnes au clavier seul (nom, Entrée), dont `D'Hondt` et `<b>Léa</b>`. Moins de 5 s par personne.
3. Les 4 vélos se remplissent ; un « +1 min » et un « Arrêter » fonctionnent ; le suivant prend la place.
4. Double-cliquer « Inscrire » : une seule inscription.
5. Ouvrir la régie sur un téléphone : une inscription faite dessus apparaît sur le Mac en moins de 5 s.
6. Arrêter le serveur 10 s puis le relancer : indicateur « Déconnecté », valeurs grisées, puis reconnexion seule.
7. Course individuelle à 3 vélos sur 200 m : préparer, départ, vainqueur affiché.

## Fin du bloc 5

Critère de sortie : tests Python et JavaScript verts, vérification finale faite sans anomalie bloquante.
