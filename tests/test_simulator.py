import pytest

from pedalive.metrics import Bikes
from pedalive.protocol import parse_line
from pedalive.simulator import Simulator


def test_simulator_produces_valid_lines():
    sim = Simulator()
    sample = parse_line(sim.step())
    assert sample is not None
    assert sample.t_ms == 100 and sample.counts == (0, 0, 0, 0)


def test_simulator_counts_revolutions():
    sim = Simulator()
    sim.set_cadence(1, 60); sim.set_cadence(3, 90)
    for _ in range(100):                     # 10 s
        line = sim.step()
    assert parse_line(line).counts == (10, 0, 15, 0)


def test_simulator_end_to_end_with_metrics():
    sim, bikes = Simulator(), Bikes()
    sim.set_cadence(2, 75)
    for _ in range(100):
        bikes.add(parse_line(sim.step()))
    assert bikes[2].cadence_rpm() == pytest.approx(75, abs=3)


def test_simulator_reboot_does_not_reduce_distance():
    sim, bikes = Simulator(), Bikes()
    sim.set_cadence(1, 60)
    for _ in range(100):
        bikes.add(parse_line(sim.step()))
    before = bikes[1].revs
    sim.reboot()
    for _ in range(50):
        bikes.add(parse_line(sim.step()))
    assert bikes[1].revs >= before
