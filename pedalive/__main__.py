"""Start the PédaLive server.

    python -m pedalive --sim
    python -m pedalive --port /dev/cu.usbmodem1101 --host 0.0.0.0
"""

import argparse
import threading

import uvicorn

from pedalive.app import create_app
from pedalive.db import connect
from pedalive.live import Live
from pedalive.serial_reader import serial_lines
from pedalive.simulator import Simulator, simulated_lines


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m pedalive", description="Serveur PédaLive.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sim", action="store_true", help="utiliser le simulateur de vélos")
    source.add_argument("--port", help="port série du Pico, ex. /dev/cu.usbmodem1101")
    parser.add_argument("--db", default="pedalive.db", help="fichier de base de données (défaut : pedalive.db)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="adresse d'écoute ; 0.0.0.0 pour ouvrir la régie depuis un autre appareil")
    parser.add_argument("--http-port", type=int, default=8000, help="port HTTP (défaut : 8000)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    live = Live(connect(args.db))
    lines = simulated_lines(Simulator()) if args.sim else serial_lines(args.port)
    threading.Thread(target=live.run_reader, args=(lines,), daemon=True).start()
    uvicorn.run(create_app(live), host=args.host, port=args.http_port)


if __name__ == "__main__":
    main()
