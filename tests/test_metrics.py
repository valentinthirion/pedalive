import pytest

from pedalive.metrics import Bike, Bikes
from pedalive.protocol import Sample


def test_first_sample_is_the_reference():
    bike = Bike()
    bike.add(10_000, 250)
    assert bike.revs == 0


def test_revs_and_distance():
    bike = Bike(rollout_m=6.0)
    bike.add(0, 0); bike.add(1000, 1); bike.add(2000, 3)
    assert bike.revs == 3
    assert bike.distance_m() == 18.0


def test_lost_line_loses_no_revolution():
    bike = Bike()
    bike.add(0, 0); bike.add(100, 1); bike.add(900, 5)  # lines 200..800 lost
    assert bike.revs == 5


def test_pico_reboot_keeps_distance():
    bike = Bike(rollout_m=6.0)
    bike.add(0, 0); bike.add(60_000, 100)   # 100 revolutions
    bike.add(500, 2)                         # Pico rebooted: t_ms and count back near 0
    bike.add(1500, 3)
    assert bike.revs == 103
    assert bike.distance_m() == 618.0


def test_rollout_is_configurable():
    bike = Bike(rollout_m=4.5)
    bike.add(0, 0); bike.add(1000, 2)
    assert bike.distance_m() == 9.0


def pedal(bike, rpm, duration_s, t0_ms=0, c0=0):
    """Send one sample every 100 ms at constant cadence. Return the final (t_ms, count)."""
    t, c = t0_ms, c0
    for i in range(int(duration_s * 10) + 1):
        t = t0_ms + i * 100
        c = c0 + int(rpm * (t - t0_ms) / 60_000)
        bike.add(t, c)
    return t, c


def test_cadence_60_gives_21_6_kmh():
    bike = Bike(rollout_m=6.0)
    pedal(bike, 60, 10)
    assert bike.cadence_rpm() == pytest.approx(60, abs=2)
    assert bike.speed_kmh() == pytest.approx(21.6, abs=0.8)


def test_cadence_90():
    bike = Bike()
    pedal(bike, 90, 10)
    assert bike.cadence_rpm() == pytest.approx(90, abs=3)


def test_speed_depends_on_rollout():
    bike = Bike(rollout_m=3.0)
    pedal(bike, 60, 10)
    assert bike.speed_kmh() == pytest.approx(10.8, abs=0.4)


def test_bike_never_pedalled():
    bike = Bike()
    assert bike.cadence_rpm() == 0
    bike.add(0, 0); bike.add(100, 0)
    assert bike.cadence_rpm() == 0


def test_single_pulse_gives_zero():
    bike = Bike()
    bike.add(0, 0); bike.add(100, 1)
    assert bike.cadence_rpm() == 0


def test_stopping_cadence_drops_then_reaches_zero():
    bike = Bike()
    t, c = pedal(bike, 60, 10)
    bike.add(t + 2000, c)                 # 2 s without a new revolution
    assert bike.cadence_rpm() <= 31
    bike.add(t + 3100, c)                 # more than 3 s
    assert bike.cadence_rpm() == 0


def test_cadence_after_pico_reboot():
    bike = Bike()
    pedal(bike, 60, 10, t0_ms=50_000)
    pedal(bike, 80, 10, t0_ms=0)          # t_ms restarted from 0
    assert bike.cadence_rpm() == pytest.approx(80, abs=3)


def test_duplicate_timestamp_does_not_crash():
    bike = Bike()
    bike.add(0, 0); bike.add(100, 1); bike.add(100, 2)
    assert bike.cadence_rpm() == 0


def test_bikes_dispatch_counts():
    bikes = Bikes([6.0, 6.0, 5.0, 4.0])
    bikes.add(Sample(0, (0, 0, 0, 0)))
    bikes.add(Sample(1000, (1, 2, 3, 0)))
    assert [bikes[n].revs for n in (1, 2, 3, 4)] == [1, 2, 3, 0]
    assert bikes[3].distance_m() == 15.0


def test_bikes_snapshot():
    bikes = Bikes()
    bikes.add(Sample(0, (0, 0, 0, 0)))
    bikes.add(Sample(1000, (2, 0, 0, 0)))
    snap = bikes.snapshot()
    assert len(snap) == 4
    assert snap[0] == {"number": 1, "revs": 2, "cadence_rpm": 0.0,
                       "speed_kmh": 0.0, "distance_m": 12.0}


def test_bikes_reject_wrong_number_of_rollouts():
    with pytest.raises(ValueError):
        Bikes([6.0, 6.0])


@pytest.mark.parametrize("number", [0, 5])
def test_bikes_reject_invalid_number(number):
    with pytest.raises(IndexError):
        Bikes()[number]


def test_count_drop_without_time_drop_is_ignored():
    # A corrupted count (1234 read as 124) is not a reboot: t_ms kept going up.
    bike = Bike()
    bike.add(0, 0); bike.add(1000, 1234); bike.add(1100, 124); bike.add(1200, 1235)
    assert bike.revs == 1235
