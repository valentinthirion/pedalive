# PédaLive - Bloc 3 : lecture série, simulateur, calculs - Plan d'implémentation

> **Pour les agents :** sous-skill requis : superpowers:subagent-driven-development (recommandé) ou superpowers:executing-plans pour exécuter ce plan tâche par tâche. Les étapes utilisent des cases à cocher (`- [ ]`).

**Objectif :** transformer les lignes envoyées par le Pico (ou par un simulateur) en cadence, vitesse et distance par vélo, affichables en console.

**Architecture :** une source de lignes texte (port série réel ou simulateur) alimente un parseur, qui alimente un objet `Velos` (4 × `Velo`) chargé des calculs. Les sources et les calculs ne se connaissent pas : le bloc 4 (FastAPI + WebSocket) branchera `Velos.instantane()` sans rien changer ici. Une petite commande console sert de démonstration.

**Pile :** Python ≥ 3.11 (3.13 installé sur le Mac), pyserial, pytest. Rien d'autre.

**Spec :** [docs/conception.md](conception.md) - sections 1 (Matériel), 2 (Calculs), 3 (Serveur).

## Contraintes globales

- Projet de bricolage : « rester simple ». Pas de dépendance au-delà de `pyserial` (exécution) et `pytest` (développement).
- 4 vélos, 1 impulsion par tour de pédale.
- Le Pico envoie les compteurs « plusieurs fois par seconde » : période retenue 100 ms.
- Cadence (tr/min) sur une fenêtre glissante de « quelques secondes » : 5 s par défaut.
- Vitesse virtuelle = cadence × développement. Développement par défaut 6 m par tour, réglable par vélo. Repère : 60 tr/min × 6 m = 21,6 km/h.
- Distance = nombre de tours × développement.
- Niveau de résistance : pas de capteur, donc absent du protocole série (il sera un champ de la table Relais au bloc 4).
- **Code en anglais** (identifiants, commentaires, docstrings, noms de tests). **Interfaces en français** (sortie console, messages d'erreur affichés, options et aide de la ligne de commande, futures pages web). Les noms français utilisés dans ce plan sont traduits à l'implémentation selon la table ci-dessous.

| Plan (FR) | Code (EN) |
|---|---|
| `NB_VELOS` | `NUM_BIKES` |
| `protocole.py`, `Echantillon(t_ms, compteurs)` | `protocol.py`, `Sample(t_ms, counts)` |
| `lire_ligne`, `ecrire_ligne` | `parse_line`, `format_line` |
| `calculs.py`, `Velo`, `Velos` | `metrics.py`, `Bike`, `Bikes` |
| `developpement_m`, `fenetre_s`, `arret_s` | `rollout_m`, `window_s`, `stop_s` |
| `ajouter`, `tours`, `distance_m()` | `add`, `revs`, `distance_m()` |
| `cadence_tr_min()`, `vitesse_km_h()` | `cadence_rpm()`, `speed_kmh()` |
| `instantane()`, clés `numero, tours, cadence_tr_min, vitesse_km_h, distance_m` | `snapshot()`, clés `number, revs, cadence_rpm, speed_kmh, distance_m` |
| `simulateur.py`, `Simulateur(periode_ms)` | `simulator.py`, `Simulator(period_ms)` |
| `regler_cadence`, `etape`, `redemarrer`, `lignes_simulees` | `set_cadence`, `step`, `reboot`, `simulated_lines` |
| `serie.py`, `lignes_serie(port, ouvrir, attendre, pause_s)` | `serial_reader.py`, `serial_lines(port, open_port, sleep, retry_s)` (pas `serial.py` : masquerait pyserial) |
| `console.py` : `traiter`, `formater` | `console.py` : `process`, `format_snapshot` |
| helpers de test `pedaler`, `FauxPort` | `pedal`, `FakePort` |

Restent en français : le texte produit par `format_snapshot` (`Vélo 1 | 60.0 tr/min | …`), le message de reconnexion série, l'option `--developpements` et l'aide `argparse`.
- FastAPI, SQLite et WebSocket : bloc 4, hors de ce plan.

## Protocole série (décision de ce plan)

Une ligne ASCII par envoi, terminée par `\n` :

```
t_ms,c1,c2,c3,c4
```

- `t_ms` : millisecondes depuis le démarrage du Pico (`time.ticks_ms()`), entier ≥ 0.
- `c1..c4` : nombre **cumulé** d'impulsions de chaque vélo depuis le démarrage, entier ≥ 0.
- Compteurs cumulés plutôt que deltas : une ligne perdue ne fait perdre aucun tour.
- Toute ligne qui ne respecte pas ce format (bannière MicroPython, ligne tronquée, ligne vide) est ignorée.
- Si `t_ms` diminue, le Pico a redémarré : on repart des nouvelles valeurs sans perdre la distance déjà acquise.
- Si un compteur diminue alors que `t_ms` augmente, la ligne est corrompue : elle est ignorée.
- Côté serveur, la première ligne lue après l'ouverture du port et toute ligne sans `\n` final sont ignorées (lignes coupées).

## Points de vigilance (Review Focus)

1. **Redémarrage ou rebranchement du Pico en cours d'événement** (compteurs et `t_ms` repartent de 0) : la distance ne recule pas et ne fait pas de saut. Test : tâche 3.
2. **Lignes parasites** (bannière REPL, première ligne tronquée, octets non ASCII, ligne vide) : ignorées sans plantage. Tests : tâches 2 et 6.
3. **Câble USB débranché** : la lecture attend et réessaie toutes les 2 s, sans arrêter le programme. Test : tâche 6.
4. **Arrêt de pédalage** : la cadence baisse dès que le tour suivant tarde, et tombe à 0 après 3 s sans impulsion, au lieu de rester figée sur la dernière valeur. Test : tâche 4.
5. **Vélo jamais pédalé ou une seule impulsion** : cadence 0, pas de division par zéro. Test : tâche 4.

---

## Structure des fichiers

```
pyproject.toml              métadonnées, dépendances, config pytest
.gitignore                  (renommage du fichier actuel « gitignore »)
pedalive/__init__.py        NB_VELOS = 4
pedalive/protocole.py       Echantillon, lire_ligne(), ecrire_ligne()
pedalive/calculs.py         Velo, Velos
pedalive/simulateur.py      Simulateur, lignes_simulees()
pedalive/serie.py           lignes_serie()
pedalive/console.py         commande de démonstration
docs/protocole-serie.md     format de ligne, pour le bloc 2 (firmware)
tests/test_*.py             un fichier de test par module
```

---

### Tâche 1 : squelette du projet

**Fichiers :**
- Créer : `pyproject.toml`, `pedalive/__init__.py`, `tests/test_projet.py`
- Renommer : `gitignore` → `.gitignore` (sans le point, Git l'ignore)

**Interfaces :**
- Produit : `pedalive.NB_VELOS: int = 4`

- [ ] **Étape 1 : renommer `gitignore` en `.gitignore`.** Vérifier : `git status --short` ne montre plus `.venv/` une fois le venv créé.
- [ ] **Étape 2 : écrire `pyproject.toml`.** Build setuptools, `name = "pedalive"`, `version = "0.1.0"`, `requires-python = ">=3.11"`, `dependencies = ["pyserial>=3.5"]`, `[project.optional-dependencies] dev = ["pytest>=8"]`, `[tool.setuptools] packages = ["pedalive"]`, `[tool.pytest.ini_options] testpaths = ["tests"]`.
- [ ] **Étape 3 : créer le venv et installer.**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

- [ ] **Étape 4 : écrire le test qui échoue** (`tests/test_projet.py`)

```python
import pedalive

def test_nombre_de_velos():
    assert pedalive.NB_VELOS == 4
```

- [ ] **Étape 5 :** `pytest -v` → FAIL (`ModuleNotFoundError` ou `AttributeError`).
- [ ] **Étape 6 :** créer `pedalive/__init__.py` avec `NB_VELOS = 4`.
- [ ] **Étape 7 :** `pytest -v` → 1 passed.
- [ ] **Étape 8 : ajouter au README une section « Développement »** (les 3 commandes de l'étape 3 + `pytest`).
- [ ] **Étape 9 : commit**

```bash
git add .gitignore pyproject.toml pedalive/__init__.py tests/test_projet.py README.md
git commit -m "chore: squelette du projet Python (pyproject, venv, pytest)"
```

---

### Tâche 2 : protocole série (lecture et écriture de ligne)

**Fichiers :**
- Créer : `pedalive/protocole.py`, `tests/test_protocole.py`, `docs/protocole-serie.md`

**Interfaces :**
- Produit :
  - `@dataclass(frozen=True) class Echantillon: t_ms: int; compteurs: tuple[int, ...]`
  - `lire_ligne(ligne: str) -> Echantillon | None` : `None` si la ligne est invalide.
  - `ecrire_ligne(ech: Echantillon) -> str` : renvoie `"t_ms,c1,c2,c3,c4\n"`.

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
from pedalive.protocole import Echantillon, lire_ligne, ecrire_ligne

def test_lire_ligne_valide():
    assert lire_ligne("1500,3,0,12,7\n") == Echantillon(1500, (3, 0, 12, 7))

def test_lire_ligne_tolere_espaces_et_crlf():
    assert lire_ligne(" 1500, 3,0,12,7 \r\n") == Echantillon(1500, (3, 0, 12, 7))

import pytest
@pytest.mark.parametrize("ligne", [
    "", "\n", "MicroPython v1.23.0 on 2024-06-02; Raspberry Pi Pico",
    ">>> ", "500,3,0,12",            # 4 champs au lieu de 5
    "00,3,0,12,7,9",                 # 6 champs
    "1500,3,x,12,7", "1500,3,-1,12,7", "1500,3.5,0,12,7",
    "0,12,7",                        # ligne tronquée au branchement
])
def test_lire_ligne_invalide_renvoie_none(ligne):
    assert lire_ligne(ligne) is None

def test_aller_retour():
    ech = Echantillon(42, (1, 2, 3, 4))
    assert ecrire_ligne(ech) == "42,1,2,3,4\n"
    assert lire_ligne(ecrire_ligne(ech)) == ech
```

- [ ] **Étape 2 :** `pytest tests/test_protocole.py -v` → FAIL (`ModuleNotFoundError`).
- [ ] **Étape 3 : implémenter `pedalive/protocole.py`.** Exactement `1 + NB_VELOS` champs, chacun composé uniquement de chiffres après `strip()` (`str.isdigit()`), sinon `None`. Pas d'exception qui sort de `lire_ligne`.
- [ ] **Étape 4 :** `pytest tests/test_protocole.py -v` → tout passe.
- [ ] **Étape 5 : écrire `docs/protocole-serie.md`** : recopier la section « Protocole série » de ce plan (c'est la référence pour le firmware du bloc 2).
- [ ] **Étape 6 : commit**

```bash
git add pedalive/protocole.py tests/test_protocole.py docs/protocole-serie.md
git commit -m "feat: format de ligne série t_ms,c1,c2,c3,c4"
```

---

### Tâche 3 : `Velo` - tours et distance, y compris redémarrage du Pico

**Fichiers :**
- Créer : `pedalive/calculs.py`, `tests/test_calculs.py`

**Interfaces :**
- Produit :
  - `class Velo(developpement_m: float = 6.0, fenetre_s: float = 5.0, arret_s: float = 3.0)`
  - `Velo.ajouter(t_ms: int, compteur: int) -> None`
  - `Velo.tours: int` (tours cumulés depuis la création de l'objet)
  - `Velo.distance_m() -> float` = `tours × developpement_m`

Règles de `ajouter` (corrigées après relecture finale) :
- Premier appel : mémorise `t_ms` et `compteur` comme référence, `tours` reste 0 (un Pico déjà allumé envoie des compteurs non nuls : ils ne comptent pas).
- Appels suivants : `delta = compteur − compteur_precedent`.
- Si `t_ms < t_ms_precedent` (redémarrage) : `delta = compteur` (le nouveau compteur part de 0). Si seul le compteur diminue : échantillon ignoré (ligne corrompue).
- `tours += delta`.

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
from pedalive.calculs import Velo

def test_premier_echantillon_sert_de_reference():
    v = Velo()
    v.ajouter(10_000, 250)
    assert v.tours == 0

def test_tours_et_distance():
    v = Velo(developpement_m=6.0)
    v.ajouter(0, 0); v.ajouter(1000, 1); v.ajouter(2000, 3)
    assert v.tours == 3
    assert v.distance_m() == 18.0

def test_ligne_perdue_ne_perd_pas_de_tour():
    v = Velo()
    v.ajouter(0, 0); v.ajouter(100, 1); v.ajouter(900, 5)  # lignes 200..800 perdues
    assert v.tours == 5

def test_redemarrage_du_pico_conserve_la_distance():
    v = Velo(developpement_m=6.0)
    v.ajouter(0, 0); v.ajouter(60_000, 100)     # 100 tours
    v.ajouter(500, 2)                            # Pico redémarré : t_ms et compteur repartis à 0
    v.ajouter(1500, 3)
    assert v.tours == 103
    assert v.distance_m() == 618.0

def test_developpement_reglable():
    v = Velo(developpement_m=4.5)
    v.ajouter(0, 0); v.ajouter(1000, 2)
    assert v.distance_m() == 9.0
```

- [ ] **Étape 2 :** `pytest tests/test_calculs.py -v` → FAIL.
- [ ] **Étape 3 : implémenter `Velo.__init__`, `ajouter` (partie tours), `tours`, `distance_m`** selon les règles ci-dessus.
- [ ] **Étape 4 :** `pytest tests/test_calculs.py -v` → tout passe.
- [ ] **Étape 5 : commit**

```bash
git add pedalive/calculs.py tests/test_calculs.py
git commit -m "feat: comptage des tours et distance par vélo"
```

---

### Tâche 4 : `Velo` - cadence et vitesse

**Fichiers :**
- Modifier : `pedalive/calculs.py`, `tests/test_calculs.py`

**Interfaces :**
- Consomme : `Velo` (tâche 3).
- Produit :
  - `Velo.cadence_tr_min() -> float`
  - `Velo.vitesse_km_h() -> float` = `cadence_tr_min() × developpement_m × 60 / 1000`

**Algorithme de cadence** (non déterminé par la signature) : avec 1 impulsion par tour, compter les impulsions sur 5 s donne une résolution de 12 tr/min, trop grossière pour l'écran. On mesure plutôt le temps entre impulsions.

- Dans `ajouter`, à chaque `delta > 0`, ajouter `t_ms` à une `deque` des instants d'impulsion (une entrée par échantillon suffit). Au redémarrage du Pico, vider la `deque` (les anciens `t_ms` ne sont plus comparables).
- `maintenant` = `t_ms` du dernier échantillon reçu (pas l'horloge du Mac : les tests restent déterministes).
- Retirer les instants plus anciens que `maintenant − fenetre_s`.
- Si moins de 2 instants, ou si le dernier est plus vieux que `arret_s` : cadence 0.
- Sinon : `cadence = 60000 × (tours entre le premier et le dernier instant) / (dernier − premier)`.
- Décroissance à l'arrêt : `ecoule = maintenant − dernier`. Si `ecoule > 0`, `cadence = min(cadence, 60000 / ecoule)`.

Pour compter les tours entre deux instants quand un échantillon porte plusieurs tours, stocker dans la `deque` des couples `(t_ms, tours_cumules)` et faire la différence des `tours_cumules`.

- [ ] **Étape 1 : écrire les tests qui échouent.** Fonction utilitaire de test qui simule un Pico à 10 Hz :

```python
import pytest

def pedaler(v, rpm, duree_s, t0_ms=0, c0=0):
    """Envoie un échantillon toutes les 100 ms à cadence constante. Renvoie (t_ms, compteur) final."""
    t, c = t0_ms, c0
    for i in range(int(duree_s * 10) + 1):
        t = t0_ms + i * 100
        c = c0 + int(rpm * (t - t0_ms) / 60_000)
        v.ajouter(t, c)
    return t, c

def test_cadence_60_et_vitesse_21_6():
    v = Velo(developpement_m=6.0)
    pedaler(v, 60, 10)
    assert v.cadence_tr_min() == pytest.approx(60, abs=2)
    assert v.vitesse_km_h() == pytest.approx(21.6, abs=0.8)

def test_cadence_90():
    v = Velo()
    pedaler(v, 90, 10)
    assert v.cadence_tr_min() == pytest.approx(90, abs=3)

def test_vitesse_depend_du_developpement():
    v = Velo(developpement_m=3.0)
    pedaler(v, 60, 10)
    assert v.vitesse_km_h() == pytest.approx(10.8, abs=0.4)

def test_velo_jamais_pedale():
    v = Velo()
    assert v.cadence_tr_min() == 0
    v.ajouter(0, 0); v.ajouter(100, 0)
    assert v.cadence_tr_min() == 0

def test_une_seule_impulsion_donne_zero():
    v = Velo()
    v.ajouter(0, 0); v.ajouter(100, 1)
    assert v.cadence_tr_min() == 0

def test_arret_la_cadence_baisse_puis_tombe_a_zero():
    v = Velo()
    t, c = pedaler(v, 60, 10)
    v.ajouter(t + 2000, c)                 # 2 s sans nouveau tour
    assert v.cadence_tr_min() <= 31
    v.ajouter(t + 3100, c)                 # plus de 3 s
    assert v.cadence_tr_min() == 0

def test_cadence_apres_redemarrage_du_pico():
    v = Velo()
    pedaler(v, 60, 10, t0_ms=50_000)
    pedaler(v, 80, 10, t0_ms=0)            # t_ms est reparti de 0
    assert v.cadence_tr_min() == pytest.approx(80, abs=3)
```

- [ ] **Étape 2 :** `pytest tests/test_calculs.py -v` → les nouveaux tests échouent.
- [ ] **Étape 3 : implémenter** `cadence_tr_min` et `vitesse_km_h`, et compléter `ajouter` (`deque` des impulsions, vidée au redémarrage).
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit**

```bash
git add pedalive/calculs.py tests/test_calculs.py
git commit -m "feat: cadence sur fenêtre glissante et vitesse virtuelle"
```

---

### Tâche 5 : `Velos` - les 4 vélos ensemble

**Fichiers :**
- Modifier : `pedalive/calculs.py`, `tests/test_calculs.py`

**Interfaces :**
- Consomme : `Velo` (tâches 3-4), `Echantillon` (tâche 2), `NB_VELOS`.
- Produit :
  - `class Velos(developpements_m: list[float] | None = None)` : `None` → `[6.0] * NB_VELOS`. Lève `ValueError` si la liste n'a pas `NB_VELOS` éléments.
  - `Velos.ajouter(ech: Echantillon) -> None` : distribue `ech.compteurs[i]` au vélo `i + 1`.
  - `Velos.__getitem__(numero: int) -> Velo` : numérotation 1 à 4, comme sur les vélos.
  - `Velos.instantane() -> list[dict]` : un dict par vélo, clés `numero`, `tours`, `cadence_tr_min`, `vitesse_km_h`, `distance_m`, valeurs arrondies à 1 décimale. C'est ce que le bloc 4 diffusera par WebSocket.

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
from pedalive.calculs import Velos
from pedalive.protocole import Echantillon

def test_velos_distribue_les_compteurs():
    vs = Velos([6.0, 6.0, 5.0, 4.0])
    vs.ajouter(Echantillon(0, (0, 0, 0, 0)))
    vs.ajouter(Echantillon(1000, (1, 2, 3, 0)))
    assert [vs[n].tours for n in (1, 2, 3, 4)] == [1, 2, 3, 0]
    assert vs[3].distance_m() == 15.0

def test_velos_instantane():
    vs = Velos()
    vs.ajouter(Echantillon(0, (0, 0, 0, 0)))
    vs.ajouter(Echantillon(1000, (2, 0, 0, 0)))
    inst = vs.instantane()
    assert len(inst) == 4
    assert inst[0] == {"numero": 1, "tours": 2, "cadence_tr_min": 0.0,
                       "vitesse_km_h": 0.0, "distance_m": 12.0}

def test_velos_refuse_mauvais_nombre_de_developpements():
    with pytest.raises(ValueError):
        Velos([6.0, 6.0])
```

- [ ] **Étape 2 :** `pytest tests/test_calculs.py -v` → FAIL.
- [ ] **Étape 3 : implémenter `Velos`.**
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit**

```bash
git add pedalive/calculs.py tests/test_calculs.py
git commit -m "feat: regroupement des 4 vélos et instantané"
```

---

### Tâche 6 : simulateur de vélos

**Fichiers :**
- Créer : `pedalive/simulateur.py`, `tests/test_simulateur.py`

**Interfaces :**
- Consomme : `Echantillon`, `ecrire_ligne` (tâche 2), `NB_VELOS`.
- Produit :
  - `class Simulateur(periode_ms: int = 100)` : tous les vélos à 0 tr/min au départ, `t_ms = 0`.
  - `Simulateur.regler_cadence(numero: int, rpm: float) -> None` (numero 1 à 4)
  - `Simulateur.etape() -> str` : avance de `periode_ms`, renvoie une ligne au format du Pico.
  - `Simulateur.redemarrer() -> None` : remet `t_ms` et les compteurs à 0, comme un Pico qu'on rebranche (sert à tester la tâche 3 de bout en bout).
  - `lignes_simulees(sim: Simulateur, rng: random.Random | None = None) -> Iterator[str]` : boucle infinie, `time.sleep(periode_ms / 1000)` entre deux lignes. Toutes les 10 s simulées, chaque vélo prend une nouvelle cadence tirée au hasard dans `[0, 0, 45..95]` (un vélo sur trois environ à l'arrêt, pour voir les relais). Pas testé : c'est la boucle de démo.

Calcul dans `etape` : garder par vélo une phase en « tr·ms/min », `phase += rpm × periode_ms`, compteur = `int(phase // 60000)`. Ne pas accumuler `rpm × periode_ms / 60000` : 0,1 additionné 100 fois donne 9,999… et le test attend 10.

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
from pedalive.simulateur import Simulateur
from pedalive.protocole import lire_ligne
from pedalive.calculs import Velos

def test_simulateur_produit_des_lignes_valides():
    sim = Simulateur()
    ech = lire_ligne(sim.etape())
    assert ech is not None
    assert ech.t_ms == 100 and ech.compteurs == (0, 0, 0, 0)

def test_simulateur_compte_les_tours():
    sim = Simulateur()
    sim.regler_cadence(1, 60); sim.regler_cadence(3, 90)
    for _ in range(100):                     # 10 s
        ligne = sim.etape()
    assert lire_ligne(ligne).compteurs == (10, 0, 15, 0)

def test_simulateur_bout_en_bout_avec_les_calculs():
    sim, vs = Simulateur(), Velos()
    sim.regler_cadence(2, 75)
    for _ in range(100):
        vs.ajouter(lire_ligne(sim.etape()))
    assert vs[2].cadence_tr_min() == pytest.approx(75, abs=3)

def test_simulateur_redemarrage_ne_fait_pas_reculer_la_distance():
    sim, vs = Simulateur(), Velos()
    sim.regler_cadence(1, 60)
    for _ in range(100): vs.ajouter(lire_ligne(sim.etape()))
    avant = vs[1].tours
    sim.redemarrer()
    for _ in range(50): vs.ajouter(lire_ligne(sim.etape()))
    assert vs[1].tours >= avant
```

- [ ] **Étape 2 :** `pytest tests/test_simulateur.py -v` → FAIL.
- [ ] **Étape 3 : implémenter `pedalive/simulateur.py`.**
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit**

```bash
git add pedalive/simulateur.py tests/test_simulateur.py
git commit -m "feat: simulateur de vélos au format du Pico"
```

---

### Tâche 7 : lecture du port série

**Fichiers :**
- Créer : `pedalive/serie.py`, `tests/test_serie.py`

**Interfaces :**
- Produit : `lignes_serie(port: str, ouvrir=None, attendre=time.sleep, pause_s: float = 2.0) -> Iterator[str]`
  - `ouvrir` : fonction `(port) -> objet avec .readline() -> bytes et .close()`. Par défaut `lambda p: serial.Serial(p, 115200, timeout=1)` (le débit est ignoré en USB, mais pyserial l'exige).
  - Boucle infinie. Décode chaque ligne en ASCII avec `errors="replace"` et la renvoie telle quelle (le filtrage est le travail de `lire_ligne`). Ligne vide (timeout) : ne rien renvoyer, continuer.
  - Sur `serial.SerialException` ou `OSError` à l'ouverture ou à la lecture : afficher un message court sur stderr (`port série indisponible, nouvel essai dans 2 s`), fermer si ouvert, `attendre(pause_s)`, rouvrir.

- [ ] **Étape 1 : écrire les tests qui échouent** (faux port, aucun matériel nécessaire)

```python
import itertools
from pedalive.serie import lignes_serie

class FauxPort:
    def __init__(self, lignes): self.lignes = list(lignes); self.ferme = False
    def readline(self):
        if not self.lignes: raise OSError("débranché")
        return self.lignes.pop(0)
    def close(self): self.ferme = True

def test_lit_et_decode_les_lignes():
    port = FauxPort([b"100,0,0,0,0\r\n", b"", b"200,1,0,0,0\r\n"])
    lignes = lignes_serie("x", ouvrir=lambda p: port, attendre=lambda s: None)
    assert list(itertools.islice(lignes, 2)) == ["100,0,0,0,0\r\n", "200,1,0,0,0\r\n"]

def test_octets_invalides_ne_plantent_pas():
    port = FauxPort([b"\xff\xfe1,2\n"])
    lignes = lignes_serie("x", ouvrir=lambda p: port, attendre=lambda s: None)
    assert isinstance(next(lignes), str)

def test_debranchement_puis_reprise():
    ports = [FauxPort([b"100,0,0,0,0\n"]), FauxPort([b"50,0,0,0,0\n"])]
    pauses = []
    def ouvrir(p):
        return ports.pop(0)
    lignes = lignes_serie("x", ouvrir=ouvrir, attendre=pauses.append)
    assert list(itertools.islice(lignes, 2)) == ["100,0,0,0,0\n", "50,0,0,0,0\n"]
    assert pauses == [2.0]

def test_port_absent_au_demarrage():
    essais = []
    def ouvrir(p):
        essais.append(p)
        if len(essais) < 3: raise OSError("absent")
        return FauxPort([b"100,0,0,0,0\n"])
    lignes = lignes_serie("x", ouvrir=ouvrir, attendre=lambda s: None)
    assert next(lignes) == "100,0,0,0,0\n"
    assert len(essais) == 3
```

- [ ] **Étape 2 :** `pytest tests/test_serie.py -v` → FAIL.
- [ ] **Étape 3 : implémenter `pedalive/serie.py`.** Importer `serial` dans la fonction d'ouverture par défaut, pour que les tests n'aient pas besoin d'un port.
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : commit**

```bash
git add pedalive/serie.py tests/test_serie.py
git commit -m "feat: lecture du port série avec reconnexion automatique"
```

---

### Tâche 8 : commande console de démonstration

**Fichiers :**
- Créer : `pedalive/console.py`, `tests/test_console.py`
- Modifier : `README.md` (section « Développement »)

**Interfaces :**
- Consomme : `lire_ligne`, `Velos`, `Simulateur`, `lignes_simulees`, `lignes_serie`.
- Produit :
  - `traiter(lignes: Iterable[str], velos: Velos) -> int` : envoie chaque ligne valide à `velos`, ignore les autres, renvoie le nombre de lignes ignorées. Testé.
  - `formater(instantane: list[dict]) -> str` : une ligne par vélo, ex. `Vélo 1 |  60.0 tr/min |  21.6 km/h |    120.0 m`. Testé.
  - `main(argv: list[str] | None = None) -> None` : `argparse`, options `--sim` ou `--port PORT` (exclusives, une obligatoire) et `--developpements 6,6,6,6`. Affiche `formater(...)` une fois par seconde (horloge du Mac). Ctrl+C quitte proprement. Pas testé automatiquement : vérification manuelle à l'étape 5.
  - Lancement : `python -m pedalive.console --sim`

- [ ] **Étape 1 : écrire les tests qui échouent**

```python
from pedalive.console import traiter, formater
from pedalive.calculs import Velos

def test_traiter_ignore_les_lignes_invalides():
    vs = Velos()
    lignes = ["MicroPython v1.23", "0,0,0,0,0\n", "0,12,7", "1000,2,0,0,0\n"]
    assert traiter(lignes, vs) == 2
    assert vs[1].tours == 2

def test_formater_une_ligne_par_velo():
    vs = Velos()
    texte = formater(vs.instantane())
    assert texte.count("\n") == 3
    assert "Vélo 1" in texte and "km/h" in texte
```

- [ ] **Étape 2 :** `pytest tests/test_console.py -v` → FAIL.
- [ ] **Étape 3 : implémenter `pedalive/console.py`** (avec `if __name__ == "__main__": main()`).
- [ ] **Étape 4 :** `pytest -v` → tout passe.
- [ ] **Étape 5 : vérification manuelle.** `python -m pedalive.console --sim` pendant 30 s : les vitesses changent toutes les 10 s, un vélo à l'arrêt affiche 0 en moins de 3 s, les distances ne reculent jamais. `python -m pedalive.console --port /dev/cu.inexistant` : message de nouvel essai toutes les 2 s, pas de plantage.
- [ ] **Étape 6 : README** : ajouter `python -m pedalive.console --sim` et la commande pour trouver le port du Pico (`python -m serial.tools.list_ports`).
- [ ] **Étape 7 : commit**

```bash
git add pedalive/console.py tests/test_console.py README.md
git commit -m "feat: commande console de démonstration (simulateur ou Pico)"
```

---

## Fin du bloc 3

Critère de sortie : `pytest -v` tout vert, et `python -m pedalive.console --sim` affiche 4 vélos qui bougent. Le bloc 4 importera `Velos`, `lire_ligne`, `lignes_serie` et `lignes_simulees` sans les modifier.
