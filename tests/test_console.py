import pytest

from pedalive.console import format_snapshot, parse_args, process
from pedalive.metrics import Bikes


def test_process_ignores_invalid_lines():
    bikes = Bikes()
    lines = ["MicroPython v1.23", "0,0,0,0,0\n", "0,12,7", "1000,2,0,0,0\n"]
    assert process(lines, bikes) == 2
    assert bikes[1].revs == 2


def test_format_one_line_per_bike():
    text = format_snapshot(Bikes().snapshot())
    assert text.count("\n") == 3
    assert "Vélo 1" in text and "km/h" in text and "tr/min" in text


def test_format_values():
    snap = [{"number": 2, "revs": 20, "cadence_rpm": 60.0, "speed_kmh": 21.6, "distance_m": 120.0}]
    assert format_snapshot(snap) == "Vélo 2 |  60.0 tr/min |  21.6 km/h |    120.0 m"


def test_rollouts_accept_decimal_comma():
    args = parse_args(["--sim", "--developpements", "6", "6", "5,5", "4.5"])
    assert args.developpements == [6.0, 6.0, 5.5, 4.5]


def test_sim_and_port_are_exclusive_and_one_is_required():
    with pytest.raises(SystemExit):
        parse_args([])
    with pytest.raises(SystemExit):
        parse_args(["--sim", "--port", "/dev/x"])
