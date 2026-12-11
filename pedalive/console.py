"""Console demo: show live bike metrics from the simulator or the Pico.

    python -m pedalive.console --sim
    python -m pedalive.console --port /dev/cu.usbmodem1101
"""

import argparse
import time
from collections.abc import Iterable

from pedalive import NUM_BIKES
from pedalive.metrics import Bikes
from pedalive.protocol import parse_line
from pedalive.serial_reader import serial_lines
from pedalive.simulator import Simulator, simulated_lines

CLEAR_SCREEN = "\033[2J\033[H"


def process(lines: Iterable[str], bikes: Bikes) -> int:
    """Feed every valid line to bikes. Return the number of ignored lines."""
    ignored = 0
    for line in lines:
        sample = parse_line(line)
        if sample is None:
            ignored += 1
        else:
            bikes.add(sample)
    return ignored


def format_snapshot(snapshot: list[dict]) -> str:
    return "\n".join(
        f"Vélo {b['number']} | {b['cadence_rpm']:5.1f} tr/min | "
        f"{b['speed_kmh']:5.1f} km/h | {b['distance_m']:8.1f} m"
        for b in snapshot
    )


def _rollout(text: str) -> float:
    try:
        return float(text.replace(",", "."))  # accept the French decimal comma
    except ValueError:
        raise argparse.ArgumentTypeError(f"développement invalide : {text}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m pedalive.console",
        description="Affiche en direct la cadence, la vitesse et la distance des 4 vélos.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sim", action="store_true", help="utiliser le simulateur de vélos")
    source.add_argument("--port", help="port série du Pico, ex. /dev/cu.usbmodem1101")
    parser.add_argument(
        "--developpements", nargs=NUM_BIKES, type=_rollout, metavar="M",
        default=[6.0] * NUM_BIKES,
        help="développement de chaque vélo en mètres par tour (défaut : 6 6 6 6)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    bikes = Bikes(args.developpements)
    lines = simulated_lines(Simulator()) if args.sim else serial_lines(args.port)
    next_display = 0.0
    try:
        for line in lines:
            process([line], bikes)
            if time.monotonic() >= next_display:
                print(CLEAR_SCREEN + format_snapshot(bikes.snapshot()), flush=True)
                next_display = time.monotonic() + 1.0
    except KeyboardInterrupt:
        print("\nArrêt.")


if __name__ == "__main__":
    main()
