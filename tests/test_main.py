import pytest

from pedalive.__main__ import parse_args


def test_defaults():
    args = parse_args(["--sim"])
    assert (args.sim, args.db, args.host, args.http_port) == (True, "pedalive.db", "127.0.0.1", 8000)


def test_source_required_and_exclusive():
    with pytest.raises(SystemExit):
        parse_args([])
    with pytest.raises(SystemExit):
        parse_args(["--sim", "--port", "/dev/x"])
