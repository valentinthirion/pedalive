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
```
