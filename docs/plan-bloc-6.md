# PédaLive - Bloc 6 : page grand écran - Plan d'implémentation

> **Pour les agents :** sous-skill requis : superpowers:subagent-driven-development ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`).

**Objectif :** une page plein écran, sans interaction, affichée sur le grand écran via la sortie HDMI du Mac, qui montre en direct la piste avec les 4 coureurs, leurs chiffres, les totaux de l'événement, les classements et les prochains au départ.

**Architecture :** une page HTML, un Canvas pour la piste, des modules JavaScript natifs (sans compilation ni bibliothèque). L'état arrive par le WebSocket `/ws` (toutes les 0,5 s) via `connectLive` du bloc 5. La logique sans DOM (géométrie de la piste, lissage du mouvement, rotation des classements) est testée avec `node --test`. Le rendu est vérifié dans Chrome.

**Pile :** HTML, CSS, JavaScript natif, Canvas 2D ; FastAPI `StaticFiles` ; tests pytest et `node --test`.

**Spec :** [docs/conception.md](conception.md), section 3 « Page grand écran » et section 4 (modes de jeu). Bloc 5 : [docs/plan-bloc-5.md](plan-bloc-5.md).

## Contraintes globales

- Conception : « Chrome plein écran, sans interaction. Bandeau : dons récoltés, temps restant, km cumulés, nombre de relais. Centre : piste 2D avec les 4 coureurs. Bas : 4 tuiles vélo (nom, vitesse, cadence, distance, compte à rebours du relais). Côté : classements en rotation (par catégorie, par équipe, record de vitesse) et « Prochains au départ ». »
- Pages HTML/JS simples, sans compilation ; Canvas pour la piste (conception, section 3).
- Code en anglais ; texte affiché en français ; nombres à la française (`format.js` du bloc 5).
- Identité visuelle neutre PédaLive : couleurs des vélos (en base), police système, pas de logo.
- Aucune dépendance ajoutée. Noms affichés uniquement via `textContent` ou `fillText` (jamais `innerHTML`).

## Décisions de ce plan (à valider à la relecture)

1. **Adresse** `/ecran`. Fond sombre (lisible de loin, peu éblouissant), conçu pour 1920 × 1080, lisible jusqu'à 1280 × 720. Textes de 28 px minimum en 1080p.
2. **Piste :** un anneau de type stade, une ligne par vélo à sa couleur. **Un tour = 400 m.** La position d'un coureur = distance de son relais en cours modulo 400 m ; le nombre de tours bouclés s'affiche à côté de son pion. Un vélo libre n'a pas de pion ; un vélo attribué mais pas parti a son pion sur la ligne de départ, estompé.
3. **Mouvement fluide :** l'état arrive toutes les 0,5 s avec des sauts de 6 m ; chaque image (60 par seconde) rapproche la position affichée de la position réelle (lissage exponentiel), sans jamais reculer.
4. **Course en cours :** la piste est remplacée par un écran de course : une barre horizontale par engagé (distance / cible) à la couleur du vélo, la distance cible en titre. Course préparée : « Course dans un instant » avec les engagés. Arrivée : « Vainqueur : <nom> » en grand pendant les 30 s où l'API garde le résultat, puis retour à la piste. Course annulée : retour direct à la piste.
5. **Classements en rotation** toutes les 8 s, 5 lignes par panneau : un panneau par catégorie qui a au moins un relais, puis « Équipes » si une équipe a roulé, puis « Record de vitesse » s'il est supérieur à 0. Rien à classer : « Les classements arrivent au premier relais ».
6. **Prochains au départ :** les 5 premiers de la file, toujours visibles sous les classements.
7. **Tuiles vélo :** libre → « Libre » ; attribué → « À toi, <nom> ! » + « Pédale pour démarrer » ; en cours → nom, vitesse, cadence, distance, compte à rebours (en rouge sous 30 s) ; en course → « Course » au lieu du compte à rebours.
8. **États de l'événement :** aucun événement actif → écran d'accueil « PédaLive » ; pas démarré → bandeau « Départ bientôt » à la place du temps restant ; terminé → « Merci à tous ! » avec les totaux, piste figée.
9. **Connexion perdue :** une pastille discrète « Connexion perdue » en haut à droite, chiffres grisés ; reconnexion automatique (watchdog de `connectLive`).
10. **Plein écran :** pas de bouton (page sans interaction). Le README indique comment l'afficher sur l'écran HDMI et passer Chrome en plein écran (Cmd+Ctrl+F), et comment empêcher la mise en veille du Mac (`caffeinate -d`).

## Points de vigilance (Review Focus)

1. **5 heures d'affichage continu** : pas de fuite (le DOM est remplacé, pas empilé ; une seule boucle `requestAnimationFrame`). Vérification : Task 6 (compteur d'éléments stable après 10 min).
2. **Noms longs** (« Marie-Charlotte de la Fontaine-Dupont ») : tronqués proprement (points de suspension) dans les tuiles, les classements et sur la piste, sans casser la mise en page. Tasks 4, 5, 6.
3. **Saut d'état** (nouveau relais, redémarrage du serveur) : le pion d'un nouveau relais repart de la ligne de départ au lieu de glisser à reculons. Test : Task 2.
4. **Connexion perdue pendant 1 min** : rien n'a l'air en direct, puis tout reprend seul. Vérification manuelle.
5. **Événement pas démarré, terminé, ou aucun** : l'écran reste présentable devant le public. Task 7.

---

## Structure des fichiers

```
pedalive/static/ecran.html         la page
pedalive/static/css/ecran.css      styles du grand écran (fond sombre)
pedalive/static/js/track.js        géométrie de la piste et lissage, sans DOM (testé)
pedalive/static/js/panels.js       panneaux de classement et rotation, sans DOM (testé)
pedalive/static/js/ecran.js        rendu : bandeau, piste Canvas, tuiles, côté, course
tests/js/track.test.mjs, tests/js/panels.test.mjs
tests/test_app.py                  + service de /ecran
```

---

### Task 1: service de la page et squelette

**Fichiers :** modifier `pedalive/app.py`, `tests/test_app.py` ; créer `pedalive/static/ecran.html`, `pedalive/static/css/ecran.css`, `pedalive/static/js/ecran.js`

**Interfaces :**
- Produit : `GET /ecran` → `ecran.html`. Page : `<header id="banner">`, `<main>` avec `<canvas id="track">` et `<div id="race">` (masqué), `<aside id="side">` (`#rankings`, `#next`), `<footer id="tiles">`, `<div id="offline">`, `<div id="welcome">`. Grille CSS : bandeau en haut, piste à gauche (≈ 70 %), côté à droite, tuiles en bas. `ecran.js` branche `connectLive` et l'indicateur hors ligne.

- [ ] **Étape 1 : test qui échoue** `test_ecran_page_served` : `GET /ecran` → 200, `text/html`, contient `"PédaLive - Grand écran"` et `<canvas id="track"`.
- [ ] **Étape 2 :** `.venv/bin/pytest -q` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `.venv/bin/pytest -q`, `node --test tests/js/`, `node --check` sur les fichiers JS → tout passe.
- [ ] **Étape 5 : commit** `feat: service et squelette de la page grand écran`

---

### Task 2: géométrie de la piste et lissage (track.js)

**Fichiers :** créer `pedalive/static/js/track.js`, `tests/js/track.test.mjs`

**Interfaces :**
- Produit (exports ES) :
  - `LAP_M = 400`
  - `lapPosition(distance_m) -> { fraction: number, laps: number }` : `fraction` dans [0, 1[, `laps` = tours bouclés.
  - `stadiumPoint(fraction, box, lane) -> { x, y }` : point sur une piste en stade inscrite dans `box = { x, y, width, height }` (deux lignes droites + deux demi-cercles, longueurs proportionnelles à leur longueur réelle, départ au milieu de la ligne droite du bas, sens antihoraire à l'écran) ; `lane` 0 à 3, de l'intérieur vers l'extérieur, écart `box.height / 14`.
  - `approach(shown, target, dt_s) -> number` : `target` si `target < shown` (nouveau relais ou redémarrage : pas de glissement à reculons) ou si l'écart dépasse 100 m (saut) ; sinon `shown + (target − shown) × (1 − e^(−4·dt_s))`.

- [ ] **Étape 1 : tests qui échouent**
  - `lapPosition(0)` → `{fraction: 0, laps: 0}` ; `lapPosition(500)` → `{fraction: 0.25, laps: 1}` ; `lapPosition(800)` → `{fraction: 0, laps: 2}`.
  - Boîte `{x: 0, y: 0, width: 1000, height: 400}`, couloir 0 : `stadiumPoint(0)` est au milieu de la droite du bas (`x = 500`, `y` près du bas) ; `stadiumPoint(0.5)` au milieu de la droite du haut (`x = 500`) ; tous les points de `fraction` 0 à 1 restent dans la boîte ; deux fractions voisines (écart 0,001) donnent des points à moins de 5 px (continuité) ; le couloir 3 est plus loin du centre que le couloir 0 pour une même fraction.
  - `approach(100, 106, 0.5)` est strictement entre 100 et 106 ; `approach(100, 106, 10)` ≈ 106 ; `approach(300, 6, 0.016) === 6` ; `approach(0, 250, 0.016) === 250`.
- [ ] **Étape 2 :** `node --test tests/js/` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `node --test tests/js/` → tout passe.
- [ ] **Étape 5 : commit** `feat: géométrie de la piste et lissage du mouvement`

---

### Task 3: panneaux de classement et rotation (panels.js)

**Fichiers :** créer `pedalive/static/js/panels.js`, `tests/js/panels.test.mjs`

**Interfaces :**
- Consomme : `state.rankings` (bloc 4 : `categories[{category, rows[{name, distance_m}]}]`, `teams[{name, distance_m}]`, `speed[{name, max_speed_kmh}]`).
- Produit :
  - `buildPanels(rankings, limit = 5) -> Array<{ title, rows: Array<{ name, value }> }>` selon la décision 5, `value` déjà formaté (`formatDistance`, `formatSpeed`). `rankings` `null` → `[]`.
  - `panelAt(panels, now_ms, period_ms = 8000) -> panel | null` : `panels[floor(now_ms / period_ms) % panels.length]`, `null` si vide.

- [ ] **Étape 1 : tests qui échouent**
  - catégorie sans relais absente ; catégorie avec relais présente avec titre `"Adultes"` et `value` `"1,50 km"` ;
  - panneau `"Équipes"` absent si toutes les équipes sont à 0 m, présent sinon ;
  - panneau `"Record de vitesse"` absent si la meilleure vitesse est 0 ; `value` `"32,0 km/h"` ;
  - 7 lignes en entrée → 5 en sortie ;
  - `panelAt` : 3 panneaux, `now = 0` → 1er, `8000` → 2e, `24000` → 1er ; liste vide → `null`.
- [ ] **Étape 2 :** `node --test tests/js/` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `node --test tests/js/` → tout passe.
- [ ] **Étape 5 : commit** `feat: panneaux de classement en rotation`

---

### Task 4: bandeau et tuiles vélo

**Fichiers :** modifier `ecran.js`, `ecran.css`

**Comportement :**
- Bandeau : nom de l'événement ; quatre chiffres en grand : dons (`formatEuros`), temps restant (`formatClock`), km cumulés (`formatKm`, avec « / objectif » et une fine barre de progression si `goal_km`), nombre de relais.
- Tuiles selon la décision 7, bordure épaisse à la couleur du vélo, numéro du vélo, nom tronqué (CSS `text-overflow: ellipsis`).
- Les tuiles ne sont reconstruites que si leur structure change (statut, relais, nom) ; les chiffres sont mis à jour en place (même principe qu'en régie).

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe ; `grep -n innerHTML pedalive/static/js/ecran.js` ne renvoie rien.
- [ ] **Étape 3 : commit** `feat: grand écran - bandeau et tuiles`

---

### Task 5: piste animée

**Fichiers :** modifier `ecran.js`, `ecran.css`

**Comportement :**
- Canvas à la taille de son conteneur × `devicePixelRatio` (net sur l'écran), redimensionné sur `resize`.
- Dessin à chaque image (`requestAnimationFrame`, une seule boucle) : gazon, piste, 4 couloirs, ligne de départ ; pour chaque vélo attribué ou en cours, un pion (disque à la couleur du vélo, numéro dedans) à `stadiumPoint(lapPosition(shown).fraction, box, lane)` ; à côté, le prénom tronqué à 14 caractères et, s'il a bouclé au moins un tour, « 2 tours ».
- `shown` par vélo mis à jour par `approach` (Task 2) ; remis à 0 quand le `relay_id` du vélo change.
- Pions estompés (`globalAlpha` 0,4) pour un vélo attribué pas encore parti, et pour tous quand la connexion est perdue.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : commit** `feat: grand écran - piste animée`

---

### Task 6: classements, prochains au départ, écran de course

**Fichiers :** modifier `ecran.js`, `ecran.css`

**Comportement :**
- Côté : panneau courant `panelAt(buildPanels(state.rankings), Date.now())`, reconstruit seulement quand le panneau affiché ou son contenu change ; sous lui, « Prochains au départ » (décision 6) ou « File vide ».
- Course (décision 4) : `#race` affiché à la place du canvas quand `state.race` existe et n'est pas une course annulée (`ended_at` rempli et `winner_bike` vide) ; barres mises à jour en place.
- **Vérification de fuite** (Review Focus 1) : ajouter temporairement un `console.log(document.getElementsByTagName("*").length)` toutes les 60 s, lancer 10 min avec le simulateur, constater un nombre stable, puis retirer la ligne.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : commit** `feat: grand écran - classements, prochains au départ et courses`

---

### Task 7: états de l'événement, hors ligne, README

**Fichiers :** modifier `ecran.js`, `ecran.css`, `ecran.html`, `README.md`

**Comportement :** décisions 8 et 9. README, section « Grand écran » : adresse `http://127.0.0.1:8000/ecran`, glisser la fenêtre Chrome sur l'écran HDMI, Cmd+Ctrl+F pour le plein écran, `caffeinate -d` dans un terminal pendant l'événement.

- [ ] **Étape 1 :** implémenter.
- [ ] **Étape 2 :** `node --check`, `node --test tests/js/`, `.venv/bin/pytest -q` → tout passe.
- [ ] **Étape 3 : commit** `feat: grand écran - états de l'événement et connexion perdue`

---

## Vérification finale dans Chrome (manuelle)

Serveur `python -m pedalive --sim`, régie et grand écran ouverts côte à côte (ou grand écran sur un second moniteur) :

1. Sans événement actif : écran d'accueil propre.
2. Événement activé, pas démarré : « Départ bientôt ». Démarré : temps restant qui défile.
3. Inscrire 6 personnes dont un nom très long : pions qui avancent en douceur, tuiles lisibles à 3 m, nom tronqué proprement.
4. Fin d'un relais : le nouveau coureur part de la ligne de départ, sans glisser en arrière.
5. Classements qui tournent toutes les 8 s ; « Prochains au départ » à jour.
6. Course individuelle : « Course dans un instant », barres pendant la course, vainqueur en grand, retour à la piste après 30 s.
7. Couper le Wi-Fi ou arrêter le serveur 1 min : « Connexion perdue », chiffres grisés, puis reprise seule.
8. Événement terminé (événement de 5 min pour l'essai) : « Merci à tous ! » avec les totaux.

## Fin du bloc 6

Critère de sortie : tests Python et JavaScript verts, vérification finale faite sans anomalie bloquante.
