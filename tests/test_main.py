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


def test_uvicorn_can_serve_websockets():
    """The live pages need /ws: uvicorn answers 404 to it when no WebSocket library is installed.
    FastAPI's TestClient does not go through uvicorn, so the API tests cannot see this."""
    import uvicorn

    from pedalive.app import create_app
    from pedalive.db import connect
    from pedalive.live import Live

    config = uvicorn.Config(create_app(Live(connect(":memory:"))), ws="auto")
    config.load()
    assert config.ws_protocol_class is not None
