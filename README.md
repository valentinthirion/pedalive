# PédaLive

Relais vélo caritatif en direct : 4 vélos d'appartement connectés, un jeu affiché sur grand écran, une régie dans le navigateur.

Projet de bricolage pour l'ASBL des parents de l'école.

- Conception : [docs/conception.md](docs/conception.md)

## Pile technique

- Capteurs : aimant + capteur Hall par vélo, Raspberry Pi Pico (MicroPython) en USB.
- Serveur : Python, FastAPI, SQLite, WebSocket.
- Interface : pages web (régie, grand écran) dans Google Chrome.

## Développement

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
node --test tests/js/   # tests JavaScript (Node.js, sans paquet npm)
```

Démonstration en console (Ctrl+C pour arrêter) :

```bash
python -m pedalive.console --sim                          # sans matériel
python -m serial.tools.list_ports                          # trouver le port du Pico
python -m pedalive.console --port /dev/cu.usbmodem1101     # avec le Pico
python -m pedalive.console --sim --developpements 6 6 5,5 4  # développement par vélo (m/tour)
```

Format des données série : [docs/protocole-serie.md](docs/protocole-serie.md).

## Régie

Ouvrir http://127.0.0.1:8000/regie dans Google Chrome (`/` y redirige).

Pour ouvrir la régie aussi sur un téléphone ou une tablette du même réseau : lancer le serveur avec `--host 0.0.0.0`, puis ouvrir `http://<adresse IP du Mac>:8000/regie` (adresse IP : Réglages Système > Réseau).

## Grand écran

1. Ouvrir http://127.0.0.1:8000/ecran dans une nouvelle fenêtre Google Chrome.
2. Glisser la fenêtre sur l'écran branché en HDMI.
3. Passer en plein écran : Cmd+Ctrl+F.
4. Pendant tout l'événement, laisser tourner `caffeinate -d` dans un terminal : le Mac et l'écran ne se mettent pas en veille (Ctrl+C pour arrêter).

La page n'a aucun bouton : tout vient de la régie. Si la connexion au serveur est perdue, une pastille « Connexion perdue » apparaît et la page se reconnecte seule.

## Lancer le serveur

```bash
python -m pedalive --sim                                   # sans matériel
python -m pedalive --port /dev/cu.usbmodem1101             # avec le Pico
python -m pedalive --sim --host 0.0.0.0                     # régie accessible depuis un autre appareil
```

- Documentation de l'API : http://127.0.0.1:8000/docs
- État en direct : `GET /api/state` ou WebSocket `ws://127.0.0.1:8000/ws` (toutes les 0,5 s)
- Les données sont dans `pedalive.db` (option `--db` pour un autre fichier).
