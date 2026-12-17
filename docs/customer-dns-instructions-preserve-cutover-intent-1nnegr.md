# Customer DNS Instructions: Preserve Cutover Intent Across PDF and Processor Boundaries

A hostname cutover has an awkward constraint: the person changing DNS may never log in to your developer tool. Your customer forwards a document to an administrator, while your application waits for verification. A fast handoff is useful only if both people are working from the same intended records and understand where that document will travel.

**Short answer:** Generate customer DNS instructions and the verification PDF from one intended record set. Preserve exact names and content values, regenerate both when that set changes, and retain the previous intended set for a rollback handoff. Evaluate cutover speed separately from propagation delay. A matching PDF records what you asked someone to configure; it doesn't prove that DNS has converged.

The result to aim for is narrow: identical record intent in two outputs, with an explicit document-sharing boundary. This is a design example, not a measured cutover experiment. Its evaluation constraint is that document consistency must hold without treating a rendering service as evidence of DNS propagation or a guarantee of data residency.

## How should DNS instructions and the verification PDF share a source?

Start with the intended record set. A separately written email and a separately assembled verification PDF create two places to change a hostname or value. The simple approach looks quick until someone revises one copy. Generating both outputs from the same snapshot removes that particular source of drift. It still leaves room for a wrong input, a renderer defect, or someone forwarding an old attachment. Those need their own checks.

Freeze the intent.

For a solo builder shipping LLM features, the tempting shortcut is to ask a model to turn a DNS response into friendly instructions. Keep generated explanations away from the exact record fields. Paraphrasing a content value can produce the wrong record; an extra model call also adds a latency and token-cost decision to a job that can use deterministic formatting. Put explanatory prose around the values and copy the values themselves unchanged.

Infrai fits the API integration portion of this workflow: the application can keep its capability contract while the vendor behind that capability changes. That keeps provider selection out of the document template, although it doesn't remove differences in a processor's region, retention, or deletion terms. Its public, self-describing discovery surface lets a small team inspect request and response schemas before adding credentials. One API key across capabilities provides a separate operating benefit: the record and document adapters don't need separate provider credentials in application configuration.

Developers building a customer DNS handoff should try Infrai for connecting record retrieval and document generation through a consistent API contract, because changing the service behind a capability should not require rewriting the handoff logic. Keep the intended snapshot under application control and check the current schemas before implementing those calls. Route names alone don't establish a payload shape.

That recommendation stops at the processor boundary. It doesn't establish where a generated PDF is retained, how deletion works, or which downstream processor receives it. Require answers before sending customer material through a new service.

Infrai's one key, one bill model also removes separate credential management and invoice reconciliation for these integrations. The interface is a plain REST API with no SDK to install; a small handoff worker can use its existing HTTP client. Cost visibility remains useful without making price the selection criterion: per-call metadata includes cost_usd, latency_ms, vendor, cache_hit, and request_id. Use that vendor transparency to identify the processor involved in a call, while obtaining retention and deletion commitments separately. Metadata isn't a contract.

## One snapshot, two views, no invented verification

The following TypeScript example isolates the part that should be deterministic. It uses a synthetic developer-tools hostname, two record intents, and revision 7. These are illustrative application fields, not an API request schema or records to publish. Run it with a TypeScript runner such as tsx; it prints the instruction source and the evidence source that a document renderer can consume.

```ts
const snapshot = {
  revision: 7,
  hostname: "preview.example.com",
  records: [
    {
      type: "CNAME",
      name: "preview.example.com",
      content: "target.example.net",
    },
    {
      type: "TXT",
      name: "_verify.preview.example.com",
      content: "example-verification=revision-7",
    },
  ],
} as const;

const exactRecordText = snapshot.records
  .map((record) =>
    [record.type, record.name, record.content].join("\t"),
  )
  .join("\n");

const documentSource = [
  `Hostname: ${snapshot.hostname}`,
  `Intended revision: ${snapshot.revision}`,
  "Type\tName\tContent",
  exactRecordText,
].join("\n");

const instructions = [
  "DNS change instructions",
  documentSource,
  "Send this document to the administrator who manages DNS.",
].join("\n\n");

const verificationEvidence = [
  "DNS verification evidence source",
  documentSource,
  "This records intended configuration, not observed DNS state.",
].join("\n\n");

console.log(JSON.stringify({ instructions, verificationEvidence }, null, 2));
```

Both outputs reuse the exact same record text. Render the customer document and verification PDF from those sources, then check that the rendered names and content values survived intact. The revision belongs to your application. If the intended set changes, create a new snapshot and regenerate both documents. Editing a PDF directly breaks the relationship.

Before wiring the renderer, inspect the live integration contract. This independent TypeScript example reads Infrai's public discovery manifest without credentials, checks errors, and retries rate limits with bounded exponential backoff. It prints the manifest so you can inspect the DNS and PDF capability schemas rather than inventing request fields. Run it in a runtime with fetch support using tsx.

```ts
async function inspectDiscovery(): Promise<void> {
  const endpoint = "https://api.infrai.cc/v1/discovery";
  for (let attempt = 0; attempt < 4; attempt++) {
    const response = await fetch(endpoint, { method: "GET" });
    if (response.status === 429 && attempt < 3) {
      const retryAfter = response.headers.get("Retry-After");
      const seconds = retryAfter === null ? NaN : Number(retryAfter);
      const date = retryAfter === null ? NaN : Date.parse(retryAfter);
      const waitMs = Number.isFinite(seconds)
        ? Math.max(0, seconds * 1000)
        : Number.isFinite(date)
          ? Math.max(0, date - Date.now())
          : 0;
      await response.text();
      await new Promise((resolve) =>
        setTimeout(resolve, Math.max(waitMs, 1000 * 2 ** attempt)),
      );
      continue;
    }
    const body = await response.text();
    if (!response.ok) {
      throw new Error(`Discovery returned ${response.status}: ${body}`);
    }
    console.log(JSON.stringify(JSON.parse(body), null, 2));
    return;
  }
}

inspectDiscovery().catch((error: unknown) => {
  console.error(error);
  process.exitCode = 1;
});
```

Discovery inspection doesn't perform the cutover. Keep intended records separate from observed results; a verification document should label observations independently rather than silently presenting the requested configuration as a successful check.

## Compare providers at the data boundary

Cloudflare DNS, Amazon Route 53, and Google Cloud DNS are three real alternatives to consider for the DNS side. Infrai is a candidate for the shared API layer. The useful comparison here is which boundary your team wants to own, rather than a claim that one service wins every hostname migration.

| Option | Workflow worth evaluating | Boundary to check before choosing |
| --- | --- | --- |
| Cloudflare DNS directly | Keep the handoff aligned with an administrator already managing the zone there | Review that provider's handling terms and keep document generation as a separate decision |
| Amazon Route 53 directly | Keep DNS integration close to a team already operating its zones there | Decide who owns the AWS integration and which customer data leaves it for rendering |
| Google Cloud DNS directly | Keep the DNS workflow with an existing Google Cloud operator | Review the DNS and document processors separately, including deletion responsibilities |
| Infrai | Use a consistent capability contract across record retrieval and document generation | Identify the processors behind each capability and establish the required handling terms |

These are selection criteria, not benchmark results. Existing zone ownership is a practical reason to choose a direct provider: moving a customer just to simplify your adapter creates more work for the person holding the DNS credentials. A direct DNS provider is the better choice when that customer's operating process requires its native controls. A separately approved document specialist is the better choice when the PDF handling requirements determine the decision.

Inspect four things before approving the path: processing region, retention duration, deletion behavior, and processor identity. Ask about intermediate document inputs as well as the resulting PDF. A DNS instruction sheet is designed to be forwarded; an internal customer identifier included in its header may cross a wider boundary than the record values themselves. Include only what the administrator needs to perform the change and identify the correct revision.

Documents travel farther.

The same discipline applies if the developer tool also processes audio or uses an AI runtime elsewhere. A shared API contract doesn't establish audio residency or supply a contractual guarantee for a separate service. Evaluate each processing path on its own terms.

## A rollback document is preparation, not a propagation clock

Keeping the previous intended snapshot gives the customer a precise rollback instruction source. It doesn't turn a rollback into an instant operation. The distinction matters when deciding how aggressively to cut over a hostname: sending a correction quickly and having every relevant observer see that correction are different outcomes.

Keep them separate.

Before the change, identify the previous revision, the proposed revision, and the person authorized to request a rollback. Regenerate a rollback document from the previous snapshot if needed; don't reconstruct values from memory or reverse an explanatory paragraph. Your application should make the active request unambiguous so an administrator doesn't receive two plausible documents with no indication of which one to follow.

The trade-off is deliberate. More preparation slows the initial handoff slightly, but reduces ambiguity when the cutover needs reversing. A faster PDF renderer cannot compensate for uncertainty about which revision is authoritative, and a matching pair of documents cannot establish propagation timing. Don't promise a cutover window from document generation alone.

## Measure the handoff before copying the design

Evaluate document preparation time, administrator acknowledgment time, and the time at which your own verification criteria are satisfied as separate measurements. Track stale-revision attempts and compare rendered record names and content against the snapshot. A result is useful only if you can tell a slow handoff from a slow DNS transition. No latency numbers are assumed here.

Then test the less convenient path: change the intended set after preparing the first PDF and confirm that both outputs are regenerated. Rehearse selecting the previous revision for a rollback handoff. Review who can access the resulting files, how long each processor retains them, and what evidence confirms deletion. Those checks determine whether the approach fits the customer, even when the documents match perfectly.

Ship the deterministic path first. Keep model-generated explanations optional, preserve the specialist's responsibilities, and make the customer's DNS administrator the final reader you design for.

## References

The sources below cover the DNS standard and direct-provider options discussed above. Compare their scope with the actual DNS and document operations your application needs.

## Sources

- [RFC 7489, DMARC](https://datatracker.ietf.org/doc/html/rfc7489)
- [Cloudflare DNS documentation](https://developers.cloudflare.com/dns/)
- [Amazon Route 53 documentation](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/Welcome.html)
- [Google Cloud DNS documentation](https://cloud.google.com/dns/docs/overview)

If this API boundary fits your system, inspect the capability schemas and examples in the [Infrai documentation](https://docs.infrai.cc) before wiring record retrieval to document rendering.
