import pytest
from starlette.websockets import WebSocketDisconnect

from tests.helpers import make_client
from utils.local_guard import LocalOnlyMiddleware

LIVE = "ws://127.0.0.1:8000/api/ws/live"  # TestClient ignores base_url for sockets
KILL = ("/process/kill", {"pid": 999999999, "dry_run": True})


def test_own_ui_dev_server_and_plain_tools_are_allowed():
    client = make_client()
    for headers in ({}, {"Origin": "http://127.0.0.1:8000"}, {"Origin": "http://localhost:5173"}):
        assert client.post(KILL[0], json=KILL[1], headers=headers).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:9999"},
        {"Host": "evil.example"},
        {"Host": "127.0.0.1.evil.example"},
        {"Host": ""},
        {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "no-cors"},
    ],
)
def test_other_sites_are_refused(headers):
    assert make_client().post(KILL[0], json=KILL[1], headers=headers).status_code == 403


def test_preflight_from_another_site_gets_no_cors_approval():
    response = make_client().options(
        KILL[0], headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in response.headers


def test_other_machines_are_refused():
    assert make_client(client=("192.168.1.20", 50000)).get("/system/mode").status_code == 403


def test_websocket_checks_origin():
    client = make_client()
    with client.websocket_connect(LIVE, headers={"Origin": "http://127.0.0.1:8000"}):
        pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(LIVE, headers={"Origin": "https://evil.example"}):
            pass


def test_extra_hosts_opt_in():
    scope = {"client": ("192.168.1.20", 1), "headers": [(b"host", b"joc.lan:8000")]}
    assert LocalOnlyMiddleware(None, extra_hosts=[]).rejection_reason(scope)
    assert LocalOnlyMiddleware(None, extra_hosts=["joc.lan"]).rejection_reason(scope) is None
