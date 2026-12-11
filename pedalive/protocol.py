"""Serial line format sent by the Pico: ``t_ms,c1,c2,c3,c4``.

See docs/protocole-serie.md.
"""

from dataclasses import dataclass

from pedalive import NUM_BIKES


@dataclass(frozen=True)
class Sample:
    """One reading: Pico uptime in ms and cumulative pulse count per bike."""

    t_ms: int
    counts: tuple[int, ...]


def parse_line(line: str) -> Sample | None:
    """Parse one serial line. Return None for anything that is not a valid sample."""
    fields = [f.strip() for f in line.split(",")]
    if len(fields) != 1 + NUM_BIKES:
        return None
    # isascii() rules out Unicode digits such as "²" that int() rejects.
    if not all(f.isascii() and f.isdigit() for f in fields):
        return None
    values = [int(f) for f in fields]
    return Sample(values[0], tuple(values[1:]))


def format_line(sample: Sample) -> str:
    """Format a sample exactly as the Pico sends it."""
    return ",".join(str(v) for v in (sample.t_ms, *sample.counts)) + "\n"
