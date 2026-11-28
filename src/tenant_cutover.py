"""Tenant onboarding and reversible DNS cutover workflow."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    # The capability marker is dns.record.update; its REST path is explicit below.
    def __init__(self, key: str, opener: Callable[..., Any] = urlopen):
        self.key = key
        self.opener = opener
        self.base_url = "https://api.infrai.cc"

    def request(self, method: str, path: str, *, query: dict[str, Any] | None = None,
                body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urlencode(query)}"
        headers = {"Authorization": f"Bearer {self.key}", "Accept": "application/json"}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            headers["X-Idempotency-Key"] = str(uuid.uuid4())
            payload = json.dumps(body).encode("utf-8")
        for attempt in range(4):
            try:
                response = self.opener(Request(url, data=payload, headers=headers, method=method), timeout=15)
            except HTTPError as error:
                response = error
            try:
                raw = response.read()
            finally:
                response.close()
            envelope = json.loads(raw.decode("utf-8"))
            if response.status == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2**attempt
                time.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, response.status)
            if response.status >= 500:
                raise InfraiError("SERVICE_UNAVAILABLE", envelope, response.status)
            return envelope
        raise InfraiError("RATE_LIMITED", envelope, response.status)

    def add_domain(self, domain: str) -> dict[str, Any]:
        return self.request("POST", "/v1/dns/domain/add", body={"domain": domain})

    def get_domain(self, domain: str) -> dict[str, Any]:
        return self.request("GET", "/v1/dns/domain/get", query={"domain": domain})

    def upsert_record(self, zone_id: str, name: str, content: str, ttl: int) -> dict[str, Any]:
        return self.request("PATCH", "/v1/dns/record/update", body={
            "zone_id": zone_id, "record_type": "CNAME", "name": name,
            "content": content, "ttl": ttl,
        })

    def update_record(self, zone_id: str, record_id: str, name: str, content: str, ttl: int) -> dict[str, Any]:
        return self.request("PATCH", "/v1/dns/record/update", body={
            "zone_id": zone_id, "record_type": "CNAME", "record_id": record_id,
            "name": name, "content": content, "ttl": ttl,
        })


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    domain: str
    account_status: str = "active"


def onboard_tenant(client: InfraiClient, tenant: Tenant) -> str:
    """Create the zone and return its server-assigned zone_id."""
    result = client.add_domain(tenant.domain)
    data = result.get("data") or {}
    zone_id = data.get("zone_id")
    if not zone_id:
        raise ValueError("domain response did not include zone_id")
    return str(zone_id)


def cut_over(client: InfraiClient, tenant: Tenant, zone_id: str, record_id: str,
             hostname: str, old_target: str, new_target: str, healthy: bool) -> str:
    """Use a 60-second TTL during a cutover and retain a direct rollback."""
    if tenant.account_status != "active":
        raise ValueError("tenant account is not active")
    client.update_record(zone_id, record_id, hostname, new_target, 60)
    if healthy:
        return new_target
    client.update_record(zone_id, record_id, hostname, old_target, 60)
    return old_target


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    client = InfraiClient(key)
    domain = os.environ.get("INFRAI_DOMAIN", "acme-finance.com")
    tenant = Tenant("acme-finance", domain)
    domain = client.get_domain(tenant.domain)
    zone_id = str((domain.get("data") or {}).get("zone_id") or onboard_tenant(client, tenant))
    print(json.dumps({"tenant_id": tenant.tenant_id, "zone_id": zone_id, "next": "cut_over"}))


if __name__ == "__main__":
    main()
