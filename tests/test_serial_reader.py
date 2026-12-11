import itertools

from pedalive.serial_reader import serial_lines


class FakePort:
    """Serial port stub. The first line is always junk: right after opening,
    the reader may land in the middle of a line, so it must drop it."""

    def __init__(self, lines):
        self.lines = [b"300,42,0,57,61\n", *lines]
        self.closed = False

    def readline(self):
        if not self.lines:
            raise OSError("unplugged")
        return self.lines.pop(0)

    def close(self):
        self.closed = True


def test_reads_and_decodes_lines():
    port = FakePort([b"100,0,0,0,0\r\n", b"", b"200,1,0,0,0\r\n"])
    lines = serial_lines("x", open_port=lambda p: port, sleep=lambda s: None)
    assert list(itertools.islice(lines, 2)) == ["100,0,0,0,0\r\n", "200,1,0,0,0\r\n"]


def test_invalid_bytes_do_not_crash():
    port = FakePort([b"\xff\xfe1,2\n"])
    lines = serial_lines("x", open_port=lambda p: port, sleep=lambda s: None)
    assert isinstance(next(lines), str)


def test_unplug_then_resume():
    first = FakePort([b"100,0,0,0,0\n"])
    ports = [first, FakePort([b"50,0,0,0,0\n"])]
    pauses = []
    lines = serial_lines("x", open_port=lambda p: ports.pop(0), sleep=pauses.append)
    assert list(itertools.islice(lines, 2)) == ["100,0,0,0,0\n", "50,0,0,0,0\n"]
    assert pauses == [2.0]
    assert first.closed


def test_port_missing_at_startup():
    attempts = []

    def open_port(p):
        attempts.append(p)
        if len(attempts) < 3:
            raise OSError("missing")
        return FakePort([b"100,0,0,0,0\n"])

    lines = serial_lines("x", open_port=open_port, sleep=lambda s: None)
    assert next(lines) == "100,0,0,0,0\n"
    assert len(attempts) == 3


def test_close_error_after_unplug_is_ignored():
    class BrokenClose(FakePort):
        def close(self):
            raise OSError("device gone")

    ports = [BrokenClose([b"1,0,0,0,0\n"]), FakePort([b"2,0,0,0,0\n"])]
    lines = serial_lines("x", open_port=lambda p: ports.pop(0), sleep=lambda s: None)
    assert list(itertools.islice(lines, 2)) == ["1,0,0,0,0\n", "2,0,0,0,0\n"]


def test_first_line_after_open_is_dropped():
    port = FakePort([b"100,0,0,0,0\n"])
    lines = serial_lines("x", open_port=lambda p: port, sleep=lambda s: None)
    assert next(lines) == "100,0,0,0,0\n"


def test_partial_line_without_newline_is_skipped():
    # pyserial returns a partial line when the read timeout expires.
    port = FakePort([b"15300,42,0,57,6", b"15400,42,0,57,61\n"])
    lines = serial_lines("x", open_port=lambda p: port, sleep=lambda s: None)
    assert next(lines) == "15400,42,0,57,61\n"
