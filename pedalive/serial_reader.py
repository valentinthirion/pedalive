"""Read lines from the Pico's USB serial port, reconnecting if it is unplugged."""

import sys
import time
from collections.abc import Callable, Iterator


def _open_serial(port: str):
    import serial  # imported here so tests need no serial port

    # The baud rate is ignored over USB, but pyserial requires one.
    return serial.Serial(port, 115200, timeout=1)


def serial_lines(
    port: str,
    open_port: Callable | None = None,
    sleep: Callable[[float], None] = time.sleep,
    retry_s: float = 2.0,
) -> Iterator[str]:
    """Yield decoded lines forever. Invalid lines are left to parse_line to reject.

    On any error (port missing, cable unplugged), wait retry_s and reopen.
    serial.SerialException is a subclass of OSError.
    """
    open_port = open_port or _open_serial
    while True:
        conn = None
        try:
            conn = open_port(port)
            # Right after opening we may land mid-line ("15300,..." read as
            # "300,..."), which would look like a Pico reboot: drop it.
            conn.readline()
            while True:
                raw = conn.readline()
                # Empty = read timeout; no newline = partial line cut by the timeout.
                if raw.endswith(b"\n"):
                    yield raw.decode("ascii", errors="replace")
        except OSError:
            print(f"Port série {port} indisponible, nouvel essai dans {retry_s:g} s", file=sys.stderr)
            if conn is not None:
                try:
                    conn.close()
                except OSError:
                    pass  # the device is already gone
            sleep(retry_s)
