import pytest

from pedalive.protocol import Sample, format_line, parse_line


def test_parse_valid_line():
    assert parse_line("1500,3,0,12,7\n") == Sample(1500, (3, 0, 12, 7))


def test_parse_tolerates_spaces_and_crlf():
    assert parse_line(" 1500, 3,0,12,7 \r\n") == Sample(1500, (3, 0, 12, 7))


@pytest.mark.parametrize("line", [
    "", "\n", "MicroPython v1.23.0 on 2024-06-02; Raspberry Pi Pico",
    ">>> ", "500,3,0,12",            # 4 fields instead of 5
    "00,3,0,12,7,9",                 # 6 fields
    "1500,3,x,12,7", "1500,3,-1,12,7", "1500,3.5,0,12,7",
    "0,12,7",                        # line truncated when plugging in
])
def test_invalid_line_returns_none(line):
    assert parse_line(line) is None


def test_round_trip():
    sample = Sample(42, (1, 2, 3, 4))
    assert format_line(sample) == "42,1,2,3,4\n"
    assert parse_line(format_line(sample)) == sample
