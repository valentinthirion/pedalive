# PédaLive - Bloc 4 : base de données et API - Plan d'implémentation

> **Pour les agents :** sous-skill requis : superpowers:subagent-driven-development ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`).

**Objectif :** un serveur qui enregistre l'événement, les participants, la file, les relais et les courses, fait tourner les relais automatiquement à partir des capteurs, et diffuse l'état en direct pour les pages régie (bloc 5) et grand écran (bloc 6).

**Architecture :** SQLite via le module `sqlite3` de Python, sans ORM. La logique est dans des classes testables avec une horloge injectée : `RelayManager` (file et relais), `RaceManager` (courses), `Live` (capteurs + état diffusé). FastAPI expose une API JSON et un WebSocket `/ws` qui envoie l'état toutes les 0,5 s. Une boucle `tick()` toutes les 0,5 s fait avancer relais et courses.

**Pile :** Python ≥ 3.11, FastAPI, uvicorn, sqlite3 (stdlib), pyserial (bloc 3). Tests : pytest, httpx (requis par le `TestClient` de FastAPI).

**Spec :** [docs/conception.md](conception.md), sections 3 (Données, Page régie, Page grand écran) et 4 (Modes de jeu). Bloc 3 : [docs/plan-bloc-3.md](plan-bloc-3.md).

## Contraintes globales

- « Rester simple » : dépendances ajoutées limitées à `fastapi`, `uvicorn` et `httpx` (dev).
- Code en anglais. Interfaces en français : messages d'erreur renvoyés par l'API (`{"detail": "…"}`), aide de la ligne de commande.
- Relais de 5 min par défaut (`relay_duration_s = 300`), prolongeable (+60 s par clic) ou arrêtable.
- File unique : le premier de la file est attribué automatiquement au premier vélo libre, modifiable à la main.
- **Un relais démarre au premier tour de pédale** (décision du 12/12/2026) : le chrono de 5 min et la distance partent quand le capteur voit un tour, pas à l'attribution.
- Distance d'un relais = tours × développement du vélo au moment de chaque tour. La distance compte pour le participant, son équipe et l'événement.
- Course : 2 à 4 coureurs, premier à X mètres. Variante équipes : les membres d'une équipe se relaient sur un même vélo jusqu'à la distance cible.
- Classements : par catégorie, par équipe, record de vitesse. Pas de handicap.
- Niveau de résistance : colonne prévue dans les relais, toujours vide (pas de capteur).
- Horodatages : secondes epoch (`time.time()`) en `REAL`. Dates d'événement : `AAAA-MM-JJ` en base, affichage JJ/MM/AAAA laissé aux pages.
- Hors périmètre : pages HTML (blocs 5 et 6), authentification (réseau local), export.

## Décisions de ce plan (à valider à la relecture)

1. **Objectif de l'événement** = distance en km (`goal_km`, facultatif). Les dons sont un montant séparé (`donations_eur`), saisi à la main.
2. **L'événement démarre au clic** « Démarrer » (`started_at`). Sa durée est un paramètre de l'événement (`duration_min`, 300 min par défaut, réglable à la création et modifiable ensuite). Avant le démarrage et après la fin de cette durée, aucune attribution (automatique ou manuelle). Un relais en cours à la fin se termine normalement. (Validé le 12/12/2026.)
3. **Un seul événement actif** à la fois. On ne peut pas changer d'événement actif si des relais sont ouverts.
4. **Catégories par défaut** à la création d'un événement : Enfants (≤ 11 ans), Ados (12-17), Adultes (18+), modifiables. Le participant choisit sa catégorie ; l'âge n'est pas saisi.
5. **Arrêter un relais attribué mais pas commencé** l'annule (ligne supprimée). Le participant n'est pas remis en file : l'animateur le fait s'il le souhaite.
6. **Course :** la préparer arrête les relais en cours sur les vélos choisis et réserve ces vélos (plus d'attribution automatique). Les relais de course préparés partent tous ensemble au clic « Départ », pas au premier tour. En course par équipes, l'animateur change de coureur en arrêtant le relais puis en attribuant le suivant de l'équipe au même vélo ; ce nouveau relais part au premier tour. Les relais de course n'ont pas de limite de durée. À l'arrivée, les vélos retournent à la file.
7. **Égalité dans une course** (deux vélos dépassent la cible au même tick) : la plus grande distance gagne, puis le plus petit numéro de vélo.
8. **Flux capteurs interrompu** (point différé du bloc 3) : si aucune ligne n'arrive pendant 3 s (horloge du Mac), l'état diffusé affiche cadence et vitesse à 0.
9. **Changement de coureur** (ajouté après relecture finale) : quand un relais vient de se terminer sur un vélo, le relais suivant ne peut démarrer qu'après 3 s sans tour de pédale, pour que les derniers tours du coureur précédent ne lancent pas le chrono du suivant. Sur un vélo libre depuis plus longtemps, il démarre au premier tour. La vitesse max d'un relais n'est retenue qu'après 5 s de relais (fenêtre de cadence). Une personne attribuée à un vélo réservé par une course, mais pas encore partie, retourne en tête de file.

## Points de vigilance (Review Focus)

1. **Redémarrage du serveur en plein événement** : les relais ouverts sont repris depuis la base, la distance déjà faite n'est ni perdue ni comptée deux fois. Test : Task 5.
2. **Double clic ou action incohérente** (inscrire deux fois en file, attribuer un vélo occupé, arrêter deux fois, préparer deux courses) : erreur 400 avec message français, état inchangé. Tests : Tasks 4, 5, 7, 10.
3. **Développement modifié pendant un relais** : la distance déjà faite ne change pas, seuls les tours suivants utilisent la nouvelle valeur. Test : Task 5.
4. **Flux capteurs interrompu** : cadence et vitesse à 0 après 3 s sans ligne, au lieu d'une valeur figée. Test : Task 9.
5. **Course : deux vélos franchissent la cible au même tick, ou course annulée** : un seul vainqueur selon la règle 7 ; après annulation, les vélos retournent à la file. Tests : Tasks 7 et 8.

---

## Structure des fichiers

```
pedalive/db.py          connect(), schéma SQLite, vélos initiaux
pedalive/store.py       accès aux données : événements, catégories, équipes, participants, vélos
pedalive/relays.py      RelayManager : file, attribution, cycle de vie des relais
pedalive/rankings.py    totaux de l'événement et classements
pedalive/races.py       RaceManager : courses individuelles et par équipes
pedalive/live.py        Live : lecture capteurs (thread), tick, état diffusé
pedalive/app.py         create_app(live) : API JSON + WebSocket
pedalive/__main__.py    python -m pedalive --sim | --port …
tests/conftest.py       fixtures communes (base en mémoire, horloge, faux Pico)
tests/test_<module>.py  un fichier par module
```

## Schéma SQLite (Task 1)

```sql
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, date TEXT NOT NULL,
  duration_min INTEGER NOT NULL DEFAULT 300, goal_km REAL,
  donations_eur REAL NOT NULL DEFAULT 0, relay_duration_s INTEGER NOT NULL DEFAULT 300,
  started_at REAL);
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  name TEXT NOT NULL, min_age INTEGER, max_age INTEGER);
CREATE TABLE IF NOT EXISTS teams (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id), name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS participants (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id), name TEXT NOT NULL,
  category_id INTEGER NOT NULL REFERENCES categories(id), team_id INTEGER REFERENCES teams(id));
CREATE TABLE IF NOT EXISTS bikes (
  number INTEGER PRIMARY KEY, color TEXT NOT NULL, rollout_m REAL NOT NULL);
CREATE TABLE IF NOT EXISTS queue (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  participant_id INTEGER NOT NULL UNIQUE REFERENCES participants(id));
CREATE TABLE IF NOT EXISTS races (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  kind TEXT NOT NULL CHECK (kind IN ('individual', 'team')), target_m REAL NOT NULL,
  created_at REAL NOT NULL, started_at REAL, ended_at REAL, winner_bike INTEGER);
CREATE TABLE IF NOT EXISTS race_entries (
  race_id INTEGER NOT NULL REFERENCES races(id), bike_number INTEGER NOT NULL REFERENCES bikes(number),
  participant_id INTEGER REFERENCES participants(id), team_id INTEGER REFERENCES teams(id),
  PRIMARY KEY (race_id, bike_number));
CREATE TABLE IF NOT EXISTS relays (
  id INTEGER PRIMARY KEY, event_id INTEGER NOT NULL REFERENCES events(id),
  participant_id INTEGER NOT NULL REFERENCES participants(id),
  bike_number INTEGER NOT NULL REFERENCES bikes(number),
  assigned_at REAL NOT NULL, started_at REAL, ended_at REAL, planned_s INTEGER NOT NULL,
  revs INTEGER NOT NULL DEFAULT 0, distance_m REAL NOT NULL DEFAULT 0,
  max_speed_kmh REAL NOT NULL DEFAULT 0, avg_cadence_rpm REAL NOT NULL DEFAULT 0,
  resistance INTEGER, race_id INTEGER REFERENCES races(id));
```

Vélos initiaux (si la table est vide) : 1 `#E53935`, 2 `#1E88E5`, 3 `#43A047`, 4 `#FDD835`, `rollout_m = 6.0`.
Un relais est **attribué** si `started_at` est vide, **en cours** si `started_at` est rempli et `ended_at` vide, **terminé** si `ended_at` est rempli. Un vélo est **libre** s'il n'a aucun relais non terminé.

---

### Task 1: dépendances et schéma SQLite

**Fichiers :**
- Modifier : `pyproject.toml` (dépendances), `.gitignore` (rien : `*.db` y est déjà)
- Créer : `pedalive/db.py`, `tests/test_db.py`

**Interfaces :**
- Produit : `connect(path: str = "pedalive.db") -> sqlite3.Connection` : `row_factory = sqlite3.Row`, `PRAGMA foreign_keys = ON`, `check_same_thread=False`, crée le schéma ci-dessus et les 4 vélos si absents. Idempotent.

- [ ] **Étape 1 :** `pyproject.toml` : `dependencies = ["pyserial>=3.5", "fastapi>=0.110", "uvicorn>=0.29"]`, `dev = ["pytest>=8", "httpx>=0.27"]`. `pip install -e ".[dev]"`.
- [ ] **Étape 2 : tests qui échouent**

```python
from pedalive.db import connect

def test_schema_and_initial_bikes():
    conn = connect(":memory:")
    bikes = conn.execute("SELECT number, rollout_m FROM bikes ORDER BY number").fetchall()
    assert [tuple(b) for b in bikes] == [(1, 6.0), (2, 6.0), (3, 6.0), (4, 6.0)]

def test_foreign_keys_enforced():
    conn = connect(":memory:")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO teams (event_id, name) VALUES (999, 'x')")

def test_connect_twice_keeps_data(tmp_path):
    path = str(tmp_path / "t.db")
    conn = connect(path); conn.execute("UPDATE bikes SET color = '#000000' WHERE number = 1"); conn.commit(); conn.close()
    assert connect(path).execute("SELECT color FROM bikes WHERE number = 1").fetchone()[0] == "#000000"
```

- [ ] **Étape 3 :** `pytest tests/test_db.py -v` → FAIL (`ModuleNotFoundError`).
- [ ] **Étape 4 :** implémenter `pedalive/db.py` (schéma en `executescript`, insertion des vélos si `COUNT(*) = 0`).
- [ ] **Étape 5 :** `pytest -v` → tout passe.
- [ ] **Étape 6 : commit** `feat: schéma SQLite et dépendances du serveur`

---

### Task 2: événements et catégories

**Fichiers :** créer `pedalive/store.py`, `tests/test_store.py`, `tests/conftest.py`

**Interfaces :**
- Consomme : `connect` (Task 1).
- Produit (toutes les fonctions prennent `conn` en premier ; lignes renvoyées en `dict` ; erreurs = `ValueError` avec message français) :
  - `create_event(conn, name: str, date: str, duration_min: int = 300, goal_km: float | None = None, relay_duration_s: int = 300) -> int` : crée aussi les 3 catégories par défaut (`("Enfants", None, 11)`, `("Ados", 12, 17)`, `("Adultes", 18, None)`).
  - `list_events(conn) -> list[dict]`, `get_event(conn, event_id) -> dict` (`"Événement introuvable"`).
  - `update_event(conn, event_id, **fields) -> None` : champs autorisés `name, date, duration_min, goal_km, donations_eur, relay_duration_s`, sinon `ValueError`.
  - `set_active_event(conn, event_id) -> None` : refuse si un relais non terminé existe (`"Des relais sont en cours"`). Stocké dans `settings` (`active_event_id`).
  - `active_event(conn) -> dict` : `"Aucun événement actif"` si aucun.
  - `start_event(conn, event_id, now: float) -> None` : `"L'événement a déjà démarré"` si `started_at` rempli.
  - `remaining_s(event: dict, now: float) -> float` : `duration_min × 60` si pas démarré, sinon `max(0, fin − now)`.
  - `is_running(event: dict, now: float) -> bool` : démarré et `remaining_s > 0`.
  - `list_categories(conn, event_id)`, `create_category(conn, event_id, name, min_age=None, max_age=None) -> int`, `update_category(conn, category_id, **fields)` (champs `name, min_age, max_age`).
- Fixtures `tests/conftest.py` : `conn` (`connect(":memory:")`), `clock` (objet `FakeClock` avec `.now = 1_000_000.0`, appelable, `.advance(s)`).

- [ ] **Étape 1 : tests qui échouent**

```python
def test_create_event_with_default_categories(conn):
    eid = store.create_event(conn, "PédaLive 2027", "2027-03-20")
    ev = store.get_event(conn, eid)
    assert ev["duration_min"] == 300 and ev["relay_duration_s"] == 300 and ev["donations_eur"] == 0
    cats = store.list_categories(conn, eid)
    assert [(c["name"], c["min_age"], c["max_age"]) for c in cats] == [
        ("Enfants", None, 11), ("Ados", 12, 17), ("Adultes", 18, None)]

def test_update_event_donations(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    store.update_event(conn, eid, donations_eur=1234.56)
    assert store.get_event(conn, eid)["donations_eur"] == 1234.56

def test_update_event_rejects_unknown_field(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    with pytest.raises(ValueError):
        store.update_event(conn, eid, started_at=0)

def test_active_event(conn):
    with pytest.raises(ValueError, match="Aucun événement actif"):
        store.active_event(conn)
    eid = store.create_event(conn, "E", "2027-03-20")
    store.set_active_event(conn, eid)
    assert store.active_event(conn)["id"] == eid

def test_start_and_remaining(conn):
    eid = store.create_event(conn, "E", "2027-03-20", duration_min=300)
    ev = store.get_event(conn, eid)
    assert store.remaining_s(ev, 0) == 18_000 and not store.is_running(ev, 0)
    store.start_event(conn, eid, now=1000.0)
    ev = store.get_event(conn, eid)
    assert store.remaining_s(ev, 1060.0) == 17_940 and store.is_running(ev, 1060.0)
    assert store.remaining_s(ev, 1000.0 + 18_000 + 5) == 0 and not store.is_running(ev, 19_005.0)
    with pytest.raises(ValueError, match="déjà démarré"):
        store.start_event(conn, eid, now=2000.0)

def test_event_duration_is_a_parameter(conn):
    eid = store.create_event(conn, "E", "2027-03-20", duration_min=180)
    store.start_event(conn, eid, now=0.0)
    ev = store.get_event(conn, eid)
    assert store.is_running(ev, 10_799.0) and not store.is_running(ev, 10_800.0)

def test_update_category_age_range(conn):
    eid = store.create_event(conn, "E", "2027-03-20")
    cid = store.list_categories(conn, eid)[0]["id"]
    store.update_category(conn, cid, max_age=10)
    assert store.list_categories(conn, eid)[0]["max_age"] == 10
```

- [ ] **Étape 2 :** `pytest tests/test_store.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter les fonctions (les champs autorisés de `update_*` sont listés en constantes : c'est aussi la protection contre l'injection SQL dans les noms de colonnes). `conn.commit()` après chaque écriture.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: événements et catégories`

---

### Task 3: équipes, participants, vélos

**Fichiers :** modifier `pedalive/store.py`, `tests/test_store.py`

**Interfaces :**
- Produit :
  - `create_team(conn, event_id, name) -> int`, `list_teams(conn, event_id) -> list[dict]`.
  - `create_participant(conn, event_id, name, category_id, team_id=None) -> int` : nom nettoyé (`strip`) et non vide (`"Nom obligatoire"`) ; catégorie et équipe doivent appartenir à l'événement (`"Catégorie inconnue pour cet événement"`, `"Équipe inconnue pour cet événement"`).
  - `get_participant(conn, participant_id) -> dict`, `list_participants(conn, event_id) -> list[dict]` (avec `category_name`, `team_name`).
  - `list_bikes(conn) -> list[dict]`, `update_bike(conn, number, color: str | None = None, rollout_m: float | None = None) -> None` : `rollout_m > 0` sinon `"Développement invalide"` ; numéro 1-4 sinon `"Vélo inconnu"`.

- [ ] **Étape 1 : tests qui échouent** : `test_create_participant_with_team` (vérifie `category_name` et `team_name` dans `list_participants`), `test_participant_name_required` (`"  "` → `ValueError`), `test_participant_category_from_other_event_rejected`, `test_update_bike_rollout` (`update_bike(conn, 3, rollout_m=4.5)` puis `list_bikes(conn)[2]["rollout_m"] == 4.5`), `test_update_bike_rejects_zero_rollout`, `test_update_unknown_bike`.
- [ ] **Étape 2 :** `pytest tests/test_store.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: équipes, participants et réglage des vélos`

---

### Task 4: file d'attente, attribution, départ au premier tour

**Fichiers :** créer `pedalive/relays.py`, `tests/test_relays.py` ; modifier `tests/conftest.py`

**Interfaces :**
- Consomme : `store` (Tasks 2-3), `Bikes` (bloc 3).
- Produit :
  - `class RelayManager(conn, bikes: Bikes, clock: Callable[[], float] = time.time)`
  - `enqueue(participant_id) -> None` : refus si déjà en file (`"Déjà dans la file"`) ou sur un vélo (`"Déjà sur un vélo"`).
  - `dequeue(participant_id) -> None`, `queue() -> list[dict]` (`participant_id`, `name`, dans l'ordre).
  - `assign(participant_id, bike_number) -> int` : relais attribué (`planned_s` = `relay_duration_s` de l'événement). Refus si l'événement n'est pas en cours (`"L'événement n'est pas en cours"`), si le vélo est occupé (`"Vélo occupé"`) ou si le participant roule déjà. Retire le participant de la file. Si le vélo est réservé par une course (`self.reserved: dict[int, int]`, vélo → id de course), le relais reçoit ce `race_id` et `planned_s = 0`.
  - `open_relays() -> dict[int, dict]` : vélo → relais non terminé (avec `name`).
  - `tick() -> None` : voir l'algorithme ci-dessous.
- Fixtures ajoutées : `event` (événement créé, actif, démarré à `clock.now`, renvoie son id), `bikes` (`Bikes()`), `pico` (`FakePico(bikes)` : `pedal(number, revs=1)` incrémente le compteur, avance `t_ms` de 100 et envoie un `Sample` ; un premier échantillon à zéro est envoyé à la création), `manager` (`RelayManager(conn, bikes, clock)`), `make_participant(name)` (crée dans `event`, catégorie Adultes).

**Algorithme de `tick()`** (mémoire : `self._last_revs: dict[relay_id, int]`, initialisé à `bikes[n].revs` à l'attribution) :
1. Relais attribués : si `bikes[n].revs > _last_revs` → `started_at = now`, puis traiter comme en cours (le premier tour compte). Exception : relais de course dont la course n'a pas démarré (Task 7).
2. Relais en cours : `delta = revs − _last_revs` ; `revs += delta` ; `distance_m += delta × bikes[n].rollout_m` ; `max_speed_kmh = max(…, bikes[n].speed_kmh())` ; `avg_cadence_rpm = revs / ((now − started_at) / 60)` si durée > 0 ; écrire en base.
3. Relais en cours hors course avec `now − started_at ≥ planned_s` → `ended_at = now`.
4. Si l'événement est en cours : pour chaque vélo libre et non réservé, par numéro croissant, attribuer le premier de la file.

- [ ] **Étape 1 : tests qui échouent**

```python
def test_enqueue_then_auto_assign_to_first_free_bike(manager, make_participant):
    a, b = make_participant("Alice"), make_participant("Bob")
    manager.enqueue(a); manager.enqueue(b)
    manager.tick()
    relays = manager.open_relays()
    assert relays[1]["participant_id"] == a and relays[2]["participant_id"] == b
    assert relays[1]["started_at"] is None
    assert manager.queue() == []

def test_relay_starts_at_first_pedal_stroke(manager, make_participant, pico, clock):
    manager.enqueue(make_participant("Alice")); manager.tick()
    clock.advance(20); manager.tick()
    assert manager.open_relays()[1]["started_at"] is None
    pico.pedal(1); manager.tick()
    relay = manager.open_relays()[1]
    assert relay["started_at"] == clock.now and relay["distance_m"] == 6.0

def test_enqueue_twice_rejected(manager, make_participant):
    a = make_participant("Alice"); manager.enqueue(a)
    with pytest.raises(ValueError, match="Déjà dans la file"):
        manager.enqueue(a)

def test_assign_busy_bike_rejected(manager, make_participant):
    manager.assign(make_participant("Alice"), 1)
    with pytest.raises(ValueError, match="Vélo occupé"):
        manager.assign(make_participant("Bob"), 1)

def test_manual_assign_removes_from_queue(manager, make_participant):
    a = make_participant("Alice"); manager.enqueue(a)
    manager.assign(a, 3)
    assert manager.queue() == [] and manager.open_relays()[3]["participant_id"] == a

def test_no_assignment_before_event_start(conn, bikes, clock):
    eid = store.create_event(conn, "E", "2027-03-20"); store.set_active_event(conn, eid)
    m = RelayManager(conn, bikes, clock)
    pid = store.create_participant(conn, eid, "Alice", store.list_categories(conn, eid)[2]["id"])
    m.enqueue(pid); m.tick()
    assert m.open_relays() == {}
    with pytest.raises(ValueError, match="pas en cours"):
        m.assign(pid, 1)
```

- [ ] **Étape 2 :** `pytest tests/test_relays.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter (étapes 1, 2 et 4 de l'algorithme ; l'étape 3 arrive en Task 5).
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: file d'attente et attribution automatique des vélos`

---

### Task 5: fin, prolongation, arrêt, reprise après redémarrage

**Fichiers :** modifier `pedalive/relays.py`, `tests/test_relays.py`

**Interfaces :**
- Produit :
  - `extend(relay_id, seconds: int = 60) -> None` : `planned_s += seconds` ; refus si relais terminé (`"Relais terminé"`).
  - `stop(relay_id) -> None` : en cours → `ended_at = now` ; attribué → suppression ; terminé → `"Relais terminé"`.
  - À la construction : charge les relais non terminés de l'événement actif ; `_last_revs = bikes[n].revs` (un `Bikes` neuf ne compte que les tours à venir, donc rien n'est compté deux fois).

- [ ] **Étape 1 : tests qui échouent**

```python
def test_relay_ends_after_planned_duration_and_next_takes_bike(manager, make_participant, pico, clock):
    riders = [make_participant(n) for n in ("Alice", "Bob", "Chloé", "David", "Emma")]
    for p in riders:
        manager.enqueue(p)
    manager.tick(); pico.pedal(1); manager.tick()   # bikes 1-4 taken, Emma waits
    clock.advance(299); manager.tick()
    assert manager.open_relays()[1]["participant_id"] == riders[0]
    clock.advance(1); manager.tick()
    assert manager.open_relays()[1]["participant_id"] == riders[4]

def test_extend_adds_60_seconds(manager, make_participant, pico, clock):
    manager.enqueue(make_participant("Alice")); manager.tick(); pico.pedal(1); manager.tick()
    rid = manager.open_relays()[1]["id"]
    manager.extend(rid)
    clock.advance(330); manager.tick()
    assert 1 in manager.open_relays()

def test_stop_running_relay_keeps_distance(manager, make_participant, pico, conn):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=3); manager.tick()
    rid = manager.open_relays()[1]["id"]
    manager.stop(rid)
    row = conn.execute("SELECT ended_at, distance_m, revs FROM relays WHERE id = ?", (rid,)).fetchone()
    assert row["ended_at"] is not None and row["distance_m"] == 18.0 and row["revs"] == 3
    with pytest.raises(ValueError, match="Relais terminé"):
        manager.stop(rid)

def test_stop_assigned_relay_cancels_it(manager, make_participant, conn):
    manager.assign(make_participant("Alice"), 2)
    manager.stop(manager.open_relays()[2]["id"])
    assert conn.execute("SELECT COUNT(*) FROM relays").fetchone()[0] == 0

def test_rollout_change_does_not_rewrite_past_distance(manager, make_participant, pico, bikes):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=10); manager.tick()          # 60 m
    bikes[1].rollout_m = 3.0
    pico.pedal(1, revs=10); manager.tick()          # + 30 m
    assert manager.open_relays()[1]["distance_m"] == 90.0

def test_server_restart_resumes_open_relays(conn, clock, make_participant, manager, pico):
    manager.enqueue(make_participant("Alice")); manager.tick()
    pico.pedal(1, revs=10); manager.tick()          # 60 m
    new_bikes = Bikes(); new_pico = FakePico(new_bikes)   # new process: counters seen from 0
    restarted = RelayManager(conn, new_bikes, clock)
    new_pico.pedal(1, revs=5); restarted.tick()
    assert restarted.open_relays()[1]["distance_m"] == 90.0
```

- [ ] **Étape 2 :** `pytest tests/test_relays.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter `extend`, `stop`, l'étape 3 de `tick()` et le chargement initial.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: fin, prolongation et arrêt des relais, reprise après redémarrage`

---

### Task 6: totaux et classements

**Fichiers :** créer `pedalive/rankings.py`, `tests/test_rankings.py`

**Interfaces :**
- Produit :
  - `totals(conn, event_id) -> dict` : `{"distance_km": float, "relay_count": int}` (relais démarrés, en cours compris).
  - `rankings(conn, event_id, limit: int = 10) -> dict` :
    `{"categories": [{"category": str, "rows": [{"name", "distance_m"}]}], "teams": [{"name", "distance_m"}], "speed": [{"name", "max_speed_kmh"}]}`, tris décroissants. Une catégorie sans relais apparaît avec `rows: []`. Un participant compte la somme de ses relais ; une équipe, la somme des relais de ses membres. `speed` : meilleure vitesse max par participant.

- [ ] **Étape 1 : tests qui échouent.** Insérer directement des lignes `relays` (pas besoin du manager) : Alice (Adultes, équipe Rouge) 2 relais 1 000 m + 500 m, vitesse max 30 ; Bob (Enfants, équipe Rouge) 800 m, 25 km/h ; Chloé (Adultes, sans équipe) 1 200 m, 32 km/h ; un relais attribué non démarré pour Bob.
  - `test_totals` : `{"distance_km": 3.5, "relay_count": 4}`.
  - `test_rankings_by_category` : Adultes = `[Alice 1500, Chloé 1200]`, Enfants = `[Bob 800]`, Ados = `[]`.
  - `test_rankings_by_team` : `[{"name": "Rouge", "distance_m": 2300}]`.
  - `test_speed_record` : `[Chloé 32, Alice 30, Bob 25]`.
- [ ] **Étape 2 :** `pytest tests/test_rankings.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter en SQL (`SUM`, `MAX`, `GROUP BY`).
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: totaux et classements`

---

### Task 7: course individuelle

**Fichiers :** créer `pedalive/races.py`, `tests/test_races.py` ; modifier `pedalive/relays.py`

**Interfaces :**
- Consomme : `RelayManager` (`assign`, `stop`, `open_relays`, `reserved`).
- Produit :
  - `class RaceManager(conn, relays: RelayManager, clock = time.time)`
  - `prepare(kind: str, target_m: float, entries: list[dict]) -> int` : `kind` `"individual"` ou `"team"` ; 2 à 4 entrées `{"bike_number", "participant_id"}` ou `{"bike_number", "team_id"}` ; vélos distincts ; `target_m > 0`. Refus si une course non terminée existe (`"Une course est déjà en cours"`). Arrête les relais ouverts sur ces vélos, remplit `relays.reserved`, enregistre `race_entries`, et en individuel attribue chaque coureur à son vélo.
  - `start() -> None` : `started_at = now` ; les relais de course attribués partent maintenant (`RelayManager.start_now(relay_id)`, à ajouter : `started_at = now`, `_last_revs` = tours actuels). Refus sans course préparée (`"Aucune course préparée"`).
  - `tick() -> None` : course en cours → distance par vélo = somme des `distance_m` de ses relais de course ; si une ou plusieurs ≥ `target_m` → vainqueur (règle 7), `ended_at`, `winner_bike`, arrêt des relais de course, libération des vélos.
  - `current() -> dict | None` : course non terminée, ou la dernière terminée depuis moins de 30 s (pour afficher le vainqueur), avec `entries: [{"bike_number", "name", "distance_m"}]` et `winner_bike`.
- Modifie `RelayManager.tick()` étape 1 : un relais de course dont la course n'a pas démarré ne part pas au premier tour.

- [ ] **Étape 1 : tests qui échouent** (fixture `races = RaceManager(conn, manager, clock)`)
  - `test_prepare_stops_relays_and_reserves_bikes` : Zoé roule sur le vélo 1 ; préparer une course vélos 1-2 → relais de Zoé terminé, `manager.reserved == {1: rid, 2: rid}`, vélos 1-2 attribués aux coureurs de la course ; un participant en file part sur le vélo 3 au tick suivant, pas sur 1 ou 2.
  - `test_pedalling_before_start_does_not_count` : `pico.pedal(1, 5)` avant `start()` puis `tick` → distance 0, relais non démarré.
  - `test_first_to_target_wins` : cible 60 m, après `start()` vélo 1 fait 10 tours, vélo 2 fait 8 → `current()["winner_bike"] == 1`, relais terminés, `manager.reserved == {}`.
  - `test_tie_goes_to_larger_distance_then_lower_bike` : vélos 1 et 2 franchissent au même tick avec 11 et 12 tours → vainqueur 2 ; à 12 et 12 → vainqueur 1.
  - `test_second_race_rejected` : `ValueError` « déjà en cours ».
- [ ] **Étape 2 :** `pytest tests/test_races.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: course individuelle`

---

### Task 8: course par équipes et annulation

**Fichiers :** modifier `pedalive/races.py`, `tests/test_races.py`

**Interfaces :**
- Produit : `cancel() -> None` : arrête les relais de course ouverts, `ended_at = now`, pas de vainqueur, libère les vélos. Refus sans course ouverte.
- Course par équipes : `prepare` n'attribue personne ; l'animateur utilise `RelayManager.assign(membre, vélo)` (le vélo réservé donne le `race_id`). Le nom affiché dans `current()` est celui de l'équipe.

- [ ] **Étape 1 : tests qui échouent**
  - `test_team_race_members_take_turns` : équipes A et B sur vélos 1 et 2, cible 120 m. Membre A1 sur vélo 1, départ, 10 tours ; arrêt de A1, attribution de A2 au vélo 1, 10 tours → vainqueur vélo 1 (A : 120 m), alors que B a fait 15 tours (90 m).
  - `test_assign_non_member_in_team_race_rejected` : un participant d'une autre équipe sur le vélo de l'équipe A → `"Ce participant n'est pas dans l'équipe de ce vélo"`.
  - `test_cancel_releases_bikes_to_queue` : course préparée, `cancel()`, un participant en file est attribué au vélo 1 au tick suivant ; `current()["winner_bike"] is None`.
- [ ] **Étape 2 :** `pytest tests/test_races.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter (la vérification d'équipe se fait dans `RelayManager.assign` via `race_entries`).
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: course par équipes et annulation`

---

### Task 9: état en direct

**Fichiers :** créer `pedalive/live.py`, `tests/test_live.py`

**Interfaces :**
- Consomme : `connect`, `store`, `Bikes`, `parse_line`, `RelayManager`, `RaceManager`, `rankings`.
- Produit :
  - `class Live(conn, clock = time.time, monotonic = time.monotonic)` : crée `Bikes` avec les développements de la table `bikes`, puis `self.relays`, `self.races`. Un `threading.Lock` (`self.lock`) protège `bikes` entre le thread de lecture et la boucle.
  - `feed(line: str) -> None` : `parse_line`, `bikes.add`, mémorise `monotonic()`.
  - `run_reader(lines: Iterable[str]) -> None` : boucle `feed` (cible du thread).
  - `tick() -> None` : `relays.tick()` puis `races.tick()`, sous verrou. Sans événement actif : ne fait rien.
  - `set_rollout(number, rollout_m) -> None` : `store.update_bike` + `bikes[number].rollout_m`.
  - `state() -> dict` :

```python
{"event": None | {"id", "name", "date", "goal_km", "donations_eur", "remaining_s",
                  "status": "not_started" | "running" | "finished", "distance_km", "relay_count"},
 "bikes": [{"number", "color", "status": "free" | "assigned" | "running",
            "relay_id", "name", "cadence_rpm", "speed_kmh", "distance_m", "remaining_s"}],
 "queue": [{"participant_id", "name"}],
 "race": None | {...},          # RaceManager.current()
 "rankings": {...}}             # rankings.rankings()
```

  `distance_m` et `remaining_s` d'un vélo sont ceux de son relais (`remaining_s = planned_s − écoulé`, `None` en course ou si non démarré). **Flux interrompu :** si `monotonic() − dernière ligne > 3.0`, `cadence_rpm` et `speed_kmh` valent 0.

- [ ] **Étape 1 : tests qui échouent**
  - `test_state_without_event` : `state()["event"] is None`, 4 vélos `free`, file vide.
  - `test_feed_and_state` : événement démarré, Alice en file, `feed` de lignes à 60 tr/min sur le vélo 1 pendant 10 s (via `Simulator` du bloc 3), `tick()` → vélo 1 `running`, `name == "Alice"`, `cadence_rpm ≈ 60`, `distance_m > 0`, `event["distance_km"] > 0`.
  - `test_stale_stream_zeroes_speed` : après le test précédent, `monotonic` avance de 3,1 s sans `feed` → `cadence_rpm == 0` et `speed_kmh == 0`, distance inchangée.
  - `test_set_rollout_updates_live_bike_and_db`.
- [ ] **Étape 2 :** `pytest tests/test_live.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: état en direct et détection de flux interrompu`

---

### Task 10: API JSON

**Fichiers :** créer `pedalive/app.py`, `tests/test_app.py`

**Interfaces :**
- Consomme : `Live` (Task 9), `store`.
- Produit : `create_app(live: Live, tick_s: float = 0.5) -> FastAPI`. Toutes les routes en `async def` (exécutées sur la boucle, donc pas d'accès concurrent à SQLite). Un gestionnaire d'exception transforme `ValueError` en HTTP 400 `{"detail": message}`. Corps JSON validés par des modèles Pydantic courts.

| Méthode et chemin | Corps | Effet |
|---|---|---|
| `GET /api/events` | | `list_events` |
| `POST /api/events` | `name, date, duration_min?, goal_km?, relay_duration_s?` | crée, renvoie `{"id"}` |
| `PATCH /api/events/{id}` | champs de `update_event` | dons, objectif… |
| `POST /api/events/{id}/activate` | | `set_active_event` |
| `POST /api/events/{id}/start` | | `start_event(now)` |
| `GET/POST /api/categories`, `PATCH /api/categories/{id}` | | sur l'événement actif |
| `GET/POST /api/teams` | `name` | sur l'événement actif |
| `GET/POST /api/participants` | `name, category_id, team_id?, enqueue = true` | inscription + mise en file en un appel |
| `GET /api/bikes`, `PATCH /api/bikes/{n}` | `color?, rollout_m?` | `rollout_m` via `live.set_rollout` |
| `GET /api/queue`, `POST /api/queue`, `DELETE /api/queue/{participant_id}` | `participant_id` | file |
| `POST /api/relays` | `participant_id, bike_number` | attribution manuelle |
| `POST /api/relays/{id}/extend` | `seconds = 60` | prolonger |
| `POST /api/relays/{id}/stop` | | arrêter |
| `GET /api/state` | | `live.state()` |

- [ ] **Étape 1 : tests qui échouent** (`TestClient(create_app(Live(connect(":memory:"), clock=clock)))`)
  - `test_full_registration_flow` : créer, activer, démarrer l'événement ; `POST /api/participants` avec `enqueue=true` → 200 ; `POST /api/relays` n'est pas nécessaire : après `live.tick()`, `GET /api/state` montre le participant sur le vélo 1.
  - `test_error_is_400_in_french` : `POST /api/participants` sans événement actif → 400, `detail == "Aucun événement actif"`.
  - `test_donations_update` : `PATCH /api/events/{id}` `{"donations_eur": 250.5}` → `state.event.donations_eur == 250.5`.
  - `test_double_enqueue_is_400`.
  - `test_patch_bike_rollout` : `PATCH /api/bikes/2` `{"rollout_m": 5}` → `live.bikes[2].rollout_m == 5`.
  - `test_extend_and_stop_relay`.
- [ ] **Étape 2 :** `pytest tests/test_app.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit** `feat: API JSON de la régie`

---

### Task 11: courses dans l'API, WebSocket, lancement du serveur

**Fichiers :** modifier `pedalive/app.py`, `tests/test_app.py`, `README.md` ; créer `pedalive/__main__.py`

**Interfaces :**
- Produit :
  - `POST /api/races` (`kind, target_m, entries`), `POST /api/races/start`, `POST /api/races/cancel`, `GET /api/races` (historique de l'événement actif).
  - `WS /ws` : envoie `live.state()` en JSON dès la connexion puis toutes les `tick_s` secondes.
  - Boucle de fond (lifespan FastAPI) : `live.tick()` toutes les `tick_s` secondes.
  - `python -m pedalive` : `argparse` en français, `--sim` | `--port PORT` (exclusifs, un obligatoire), `--db pedalive.db`, `--host 127.0.0.1`, `--http-port 8000`. Lance la lecture dans un thread `daemon` (`simulated_lines(Simulator())` ou `serial_lines(port)`), puis `uvicorn.run(create_app(live), host, port)`. `--host 0.0.0.0` permet d'ouvrir la régie depuis un second appareil (conception, page régie).

- [ ] **Étape 1 : tests qui échouent**
  - `test_race_flow_via_api` : préparer une course individuelle à 2 vélos, `start`, `cancel` → 200 à chaque étape, `GET /api/races` contient la course avec `ended_at` rempli.
  - `test_second_race_is_400`.
  - `test_websocket_sends_state` : `with client.websocket_connect("/ws") as ws: data = ws.receive_json()` → `"bikes" in data and len(data["bikes"]) == 4`.
- [ ] **Étape 2 :** `pytest tests/test_app.py -v` → FAIL.
- [ ] **Étape 3 :** implémenter les routes, le WebSocket, la boucle de fond et `__main__.py`.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : vérification manuelle** avec `python -m pedalive --sim --db /tmp/essai.db` et `curl` : créer, activer, démarrer un événement, inscrire 6 participants. Au bout de 30 s, `GET /api/state` montre 4 vélos attribués, ceux qui pédalent `running` avec une distance qui augmente, 2 personnes en file. `GET /docs` affiche l'API.
- [ ] **Étape 6 : README** : section « Lancer le serveur » (`python -m pedalive --sim`, `http://127.0.0.1:8000/docs`).
- [ ] **Étape 7 : commit** `feat: courses dans l'API, WebSocket et lancement du serveur`

---

## Fin du bloc 4

Critère de sortie : `pytest -v` tout vert, et un événement complet se joue en simulation via l'API : inscriptions, rotation automatique des relais, une course, classements dans `/api/state`. Les blocs 5 et 6 n'ont plus qu'à consommer l'API et `/ws`.
