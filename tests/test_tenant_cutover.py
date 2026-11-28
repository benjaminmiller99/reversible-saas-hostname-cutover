from tenant_cutover import Tenant, cut_over
from tenant_cutover import InfraiClient, InfraiError
from io import BytesIO
from urllib.error import HTTPError

import pytest


def test_http_error_envelope_is_decoded():
    def opener(request, timeout):
        raise HTTPError(request.full_url, 403, "Forbidden", {}, BytesIO(
            b'{"ok": false, "error": {"code": "ACCESS_DENIED"}}'))

    with pytest.raises(InfraiError) as caught:
        InfraiClient("test", opener).get_domain("example.com")
    assert caught.value.code == "ACCESS_DENIED"
    assert caught.value.status == 403


@pytest.mark.parametrize("retry_after, delays", [("3", [3, 3, 3]), (None, [1, 2, 4])])
def test_rejected_rate_limit_envelopes_retry_then_raise(monkeypatch, retry_after, delays):
    calls = []
    sleeps = []

    def opener(request, timeout):
        calls.append(request)
        headers = {"Retry-After": retry_after} if retry_after else {}
        raise HTTPError(request.full_url, 429, "Too Many Requests", headers, BytesIO(
            b'{"ok": false, "error": {"code": "RATE_LIMITED"}}'))

    monkeypatch.setattr("tenant_cutover.time.sleep", sleeps.append)
    with pytest.raises(InfraiError) as caught:
        InfraiClient("test", opener).get_domain("example.com")
    assert caught.value.code == "RATE_LIMITED"
    assert caught.value.status == 429
    assert len(calls) == 4
    assert sleeps == delays


class FakeClient:
    def __init__(self):
        self.calls = []

    def update_record(self, zone_id, record_id, name, content, ttl):
        self.calls.append((zone_id, record_id, name, content, ttl))
        return {"ok": True, "data": {}}


def test_unhealthy_cutover_returns_to_previous_target():
    client = FakeClient()
    result = cut_over(
        client, Tenant("t-1", "pay.example.com"), "zone-7", "record-2",
        "app.pay.example.com", "old.example.net", "new.example.net", healthy=False,
    )
    assert result == "old.example.net"
    assert [call[3] for call in client.calls] == ["new.example.net", "old.example.net"]
    assert all(call[4] == 60 for call in client.calls)
