import pytest
from opsline.client import Client
from opsline.transport import FakeTransport, Response, ServerError

from tests.conftest import make_settings


def make_client(script, log, sleeper, **changes):
    transport = FakeTransport(script)
    client = Client(transport, make_settings(**changes), log=log, sleep=sleeper)
    return client, transport


def test_good_answer_needs_one_call(log, sleeper):
    client, transport = make_client([Response(200)], log, sleeper)
    assert client.get("/orders").status == 200
    assert len(transport.calls) == 1


def test_client_error_is_returned_not_retried(log, sleeper):
    client, transport = make_client([Response(404)], log, sleeper)
    assert client.get("/missing").status == 404
    assert len(transport.calls) == 1


def test_timeout_setting_is_sent_to_the_transport(log, sleeper):
    client, transport = make_client(
        [Response(200)], log, sleeper, request_timeout_s=1.5
    )
    client.get("/orders")
    assert transport.calls[0][2] == 1.5


def test_recovers_after_three_server_errors(log, sleeper):
    script = [Response(503), Response(503), Response(502), Response(200, {"ok": True})]
    client, transport = make_client(script, log, sleeper, max_retries=3)
    assert client.get("/orders").body == {"ok": True}


def test_waits_grow_between_retries(log, sleeper):
    client, _ = make_client(
        [Response(503), Response(503), Response(200)], log, sleeper, max_retries=3
    )
    client.get("/orders")
    assert sleeper.waits == [0.01, 0.02]


def test_server_error_is_raised_when_nothing_works(log, sleeper):
    client, _ = make_client([Response(500)], log, sleeper, max_retries=2)
    with pytest.raises(ServerError):
        client.post("/orders")


def test_failed_request_is_logged_as_an_error(log, sleeper):
    client, _ = make_client([Response(500)], log, sleeper, max_retries=0)
    with pytest.raises(ServerError):
        client.get("/orders")
    assert '"event": "request_failed"' in log.stream.getvalue()
