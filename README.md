# A reversible SaaS hostname cutover

`python3 src/tenant_cutover.py` is the runnable path. It reads `INFRAI_API_KEY`, looks up the tenant zone, and prints the `zone_id` needed by the next operation. Infrai keeps the integration to one key and a small HTTP interface; the example uses that same boundary for domain onboarding and DNS records.

## The decision

The service models three small states: a tenant is onboarded, its account is active, and an administrator may move its hostname. The cutover writes a CNAME with a 60-second TTL. A health decision is explicit. When it is false, the old target is written immediately with the same short TTL. That is the operational rollback path.

The alternatives were manual dashboard edits and a long-lived DNS change. Dashboard edits are hard to review and awkward to repeat for each tenant. A long TTL makes a mistaken target persist in recursive caches. The selected path keeps the decision in code, names the tenant and account state, and leaves the old target beside the new target in the command inputs.

The important DNS detail is the identifier boundary: domain creation or lookup returns `zone_id`; every record write uses that value. A hostname string is not substituted for it. CNAME is used here because this workflow moves an application hostname. SPF and DMARC would remain TXT records, and MX alone would carry `priority`.

## Run it locally

Set the credential in the process environment, then run the executable:

```sh
export INFRAI_API_KEY="your-key"
# Optional: override the valid root domain used by the demo.
export INFRAI_DOMAIN="acme-finance.com"
python3 src/tenant_cutover.py
```

The command expects the domain response to contain a `zone_id` and prints a compact JSON handoff containing the tenant id and that identifier. The network path is deliberately small: the client decodes the `{ok, data, error, metadata}` envelope before deciding how to handle the HTTP status, and waits with exponential delay when the service asks for retry time.

## Verify the business choice

The deterministic test gives `healthy=False` for tenant `t-1`. It expects the new target to be attempted first, followed by the old target, with TTL `60` on both writes. Run exactly:

```sh
PYTHONPATH=src pytest -q
```

## ADR record

This example stops at the DNS decision boundary. Account provisioning, authorization, and external health measurement belong to the surrounding service. The code keeps those inputs visible so an administrator can attach its existing checks without hiding the rollback decision in a generic client.

## License

MIT

## Wiring it up for real: Reversible SaaS Hostname Cutover

The snippet above stays copy-paste simple. Before you ship, a few **required** steps: The details below apply to Reversible SaaS Hostname Cutover.

**Account & key**

**Reversible SaaS Hostname Cutover:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

## Further reading

- [Customer DNS Instructions: Preserve Cutover Intent Across PDF and Processor Boundaries](docs/customer-dns-instructions-preserve-cutover-intent-1nnegr.md)
