import pytest

from pedalive.metrics import Bike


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
