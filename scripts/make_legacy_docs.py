"""Generate the five 2019 legacy .docx sources for the legacy-migration demo.

They are generated rather than hand-made so the corpus is reviewable: a Word
binary in git is a blob nobody can read in a diff, and every claim in these
documents is load-bearing. The original pair's claim -> outcome contract lives
in .scratch/legacy-code-alignment/assets/04-scenario-content-design.md; the
three added later (ticket 05) follow
.scratch/presentable-legacy-demo/assets/03-new-docs-claim-set.md — each claim
below is engineered to produce exactly one Verify outcome against demo/code/,
and the runbook repeats the design doc's stale REST claim on purpose, so a
similarity-ranked retriever finds two corroborating sources for the wrong
answer.

The output .docx files are checked in alongside demo/sources.legacy/, so a
plain clone can run the demo; re-run this after editing to regenerate them.
The sixth, 2024 correction document is markdown, not generated here — see
demo/sources.legacy.extra/.

Run:  uv run scripts/make_legacy_docs.py
"""

from datetime import datetime
from pathlib import Path

import docx

OUT = Path(__file__).parent.parent / "demo" / "sources.legacy"


def _provenance(doc, rows: list[tuple[str, str]]) -> None:
    """The revision block a 2019 Word doc under SVN carries on page one.

    No SVN server exists (map scoping decision) — provenance is metadata, and
    this table is where it lives for the agent: it reads it as a table like any
    other and carries the repo path and r-number into OKF frontmatter.
    """
    table = doc.add_table(rows=len(rows), cols=2, style="Table Grid")
    for row, (label, value) in zip(table.rows, rows):
        row.cells[0].paragraphs[0].add_run(label).bold = True
        row.cells[1].text = value


def _stamp(doc, author: str, title: str, created: datetime, comments: str) -> None:
    """Word's own document properties. Belt and braces: the agent reads the
    body, not the properties, but a file that claims 2019 in its prose and 2026
    in its metadata falls apart the moment anyone opens it in Word."""
    props = doc.core_properties
    props.author = props.last_modified_by = author
    props.title = title
    props.created = props.modified = created
    props.comments = comments


def design_doc() -> docx.document.Document:
    d = docx.Document()
    _stamp(d, "J. Kowalski", "Payments / Invoicing Integration Design",
           datetime(2019, 3, 14),
           "svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821")

    d.add_heading("Payments / Invoicing Integration Design", level=0)
    _provenance(d, [
        ("Repository", "svn://svn.meridian.internal/arch/payments/integration-design.doc"),
        ("Revision", "r4821"),
        ("Author", "J. Kowalski (Architecture)"),
        ("Date", "2019-03-14"),
        ("Status", "Approved"),
    ])

    d.add_heading("1. Purpose", level=1)
    d.add_paragraph(
        "This document describes how the Payments service and the Invoicing service "
        "co-operate to produce an invoice for every captured payment. It is the "
        "reference for both teams and supersedes the 2018 billing integration note.")

    d.add_heading("2. Invoice creation on capture", level=1)
    p = d.add_paragraph("Payments creates an invoice by calling ")
    p.add_run("POST /api/v1/invoices").bold = True
    p.add_run(
        " synchronously on capture. The call is made inside the capture "
        "transaction, so a payment is only marked CAPTURED once the invoicing "
        "service has acknowledged the invoice. Callers of the capture endpoint "
        "therefore see the invoice identifier in the same response.")
    d.add_paragraph(
        "Because the call is synchronous, capture latency includes invoicing "
        "latency. The two services must be deployed as a pair.")

    d.add_heading("3. Invoicing REST API", level=1)
    d.add_paragraph(
        "Invoices can be created over the invoicing REST API. The endpoints "
        "below are the supported surface; anything not listed here is internal "
        "and may change without notice.")
    endpoints = d.add_table(rows=4, cols=3, style="Table Grid")
    for cell, head in zip(endpoints.rows[0].cells, ("Endpoint", "Method", "Purpose")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(endpoints.rows[1:], [
        ("/api/v1/invoices", "POST", "Create an invoice for a captured payment"),
        ("/api/v1/invoices/{invoiceId}", "GET", "Fetch a single invoice"),
        ("/api/v1/invoices?orderId={orderId}", "GET", "List invoices for an order"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    d.add_paragraph(
        "The POST endpoint is the only supported way to create an invoice. "
        "Direct database writes are forbidden.")

    d.add_heading("4. Capture preconditions", level=1)
    d.add_paragraph(
        "A capture is refused unless the payment is in AUTHORISED state. A "
        "capture attempted against a payment in any other state is rejected and "
        "the payment is moved to CAPTURE_FAILED.")
    d.add_paragraph("Valid states are listed below.", style="Normal")
    for state in ("PENDING - created, not yet authorised",
                  "AUTHORISED - funds held, capture permitted",
                  "CAPTURED - funds taken, invoice raised",
                  "CAPTURE_FAILED - capture attempted and refused"):
        d.add_paragraph(state, style="List Bullet")

    d.add_heading("5. Failure handling", level=1)
    d.add_paragraph(
        "Failed invoice creation is retried three times before alerting. The "
        "retry interval is 5 seconds. If all three attempts fail the payment is "
        "still captured and the failure is raised to the on-call engineer for "
        "manual invoice creation.")

    d.add_heading("6. Open questions", level=1)
    d.add_paragraph(
        "Whether invoicing should own the retry policy rather than payments is "
        "unresolved; see MERIDIAN-2871.", style="List Bullet")
    return d


def runbook() -> docx.document.Document:
    d = docx.Document()
    _stamp(d, "A. Nowak", "Payments On-Call Runbook", datetime(2019, 11, 2),
           "svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc@r5107")

    d.add_heading("Payments On-Call Runbook", level=0)
    _provenance(d, [
        ("Repository", "svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc"),
        ("Revision", "r5107"),
        ("Author", "A. Nowak (Payments Ops)"),
        ("Date", "2019-11-02"),
        ("Status", "Live"),
    ])

    d.add_heading("1. Scope", level=1)
    d.add_paragraph(
        "First-line procedure for the payments on-call rota. Read together with "
        "the Payments / Invoicing Integration Design (r4821).")

    d.add_heading("2. Invoicing is unavailable", level=1)
    p = d.add_paragraph("Capture calls ")
    p.add_run("POST /api/v1/invoices").bold = True
    p.add_run(
        " on the invoicing service and waits for the response. If invoicing is "
        "down, captures will fail and the merchant sees an error. ")
    p.add_run("Payments cannot be taken while invoicing is unavailable.").bold = True
    d.add_paragraph(
        "Action: page the invoicing on-call immediately. Do not tell the "
        "merchant to retry - the capture will keep failing until invoicing is "
        "back, and each attempt moves the payment to CAPTURE_FAILED.")

    d.add_heading("3. Capture failures", level=1)
    d.add_paragraph(
        "A capture is refused unless the payment is in AUTHORISED state. Check "
        "the payment state first: a capture against a PENDING payment is "
        "expected to fail and is not an incident.")
    d.add_paragraph("Escalate only if the payment was AUTHORISED and capture "
                    "still failed.", style="List Bullet")

    d.add_heading("4. Alerts", level=1)
    alerts = d.add_table(rows=4, cols=3, style="Table Grid")
    for cell, head in zip(alerts.rows[0].cells, ("Alert", "Meaning", "First action")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(alerts.rows[1:], [
        ("PaymentsCaptureErrorRate", "Captures failing above 2%",
         "Check invoicing health - capture depends on it"),
        ("InvoiceCreateLatency", "POST /api/v1/invoices slow",
         "Capture latency includes this; warn merchants"),
        ("InvoiceRetryExhausted", "Three invoice attempts failed",
         "Create the invoice by hand, see section 5"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value

    d.add_heading("5. Manual invoice creation", level=1)
    d.add_paragraph(
        "Failed invoice creation is retried three times before alerting. Once "
        "the retries are exhausted, create the invoice by calling the invoicing "
        "REST API directly with the captured payment's identifier.")
    return d


def data_model_doc() -> docx.document.Document:
    """Claims 6 (confirmed) and 7 (unreachable) — see
    .scratch/presentable-legacy-demo/assets/03-new-docs-claim-set.md."""
    d = docx.Document()
    _stamp(d, "J. Kowalski", "Payments / Invoicing Data Model Reference",
           datetime(2019, 3, 14),
           "svn://svn.meridian.internal/arch/payments/data-model.doc@r4821")

    d.add_heading("Payments / Invoicing Data Model Reference", level=0)
    _provenance(d, [
        ("Repository", "svn://svn.meridian.internal/arch/payments/data-model.doc"),
        ("Revision", "r4821"),
        ("Author", "J. Kowalski (Architecture)"),
        ("Date", "2019-03-14"),
        ("Status", "Approved"),
    ])

    d.add_heading("1. Purpose", level=1)
    d.add_paragraph(
        "Reference for the core Payment, Invoice and InvoiceLine records shared by the "
        "Payments and Invoicing services. Companion to the Payments / Invoicing "
        "Integration Design (same revision).")

    d.add_heading("2. Payment", level=1)
    payment = d.add_table(rows=8, cols=2, style="Table Grid")
    for cell, head in zip(payment.rows[0].cells, ("Field", "Notes")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(payment.rows[1:], [
        ("id", "Primary key"),
        ("orderId", "The order this payment settles"),
        ("amountMinor", "Amount in minor currency units"),
        ("currency", "ISO 4217, 3 characters"),
        ("status", "See status lifecycle below"),
        ("authorisedAt", "Set when the payment is authorised"),
        ("capturedAt", "Set when the payment is captured"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value

    d.add_heading("3. Invoice", level=1)
    invoice = d.add_table(rows=6, cols=2, style="Table Grid")
    for cell, head in zip(invoice.rows[0].cells, ("Field", "Notes")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(invoice.rows[1:], [
        ("id", "Primary key"),
        ("paymentId", "The payment this invoice was raised for (unique)"),
        ("orderId", "Carried over from the payment"),
        ("currency", "ISO 4217, 3 characters"),
        ("lines", "One or more InvoiceLine records"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    p = d.add_paragraph(
        "An invoice is created at most once per payment: a duplicate ")
    p.add_run("InvoiceRequestedEvent").italic = True
    p.add_run(" for an already-invoiced payment is a no-op — the existing invoice is "
              "returned unchanged rather than a second one being raised.")

    d.add_heading("4. InvoiceLine", level=1)
    line = d.add_table(rows=3, cols=2, style="Table Grid")
    for cell, head in zip(line.rows[0].cells, ("Field", "Notes")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(line.rows[1:], [
        ("description", "Free text, e.g. \"Order <id>\""),
        ("amountMinor", "Amount in minor currency units"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value

    d.add_heading("5. Payment status lifecycle", level=1)
    for state in ("PENDING - created, not yet authorised",
                  "AUTHORISED - funds held, capture permitted",
                  "CAPTURED - funds taken, invoice raised",
                  "CAPTURE_FAILED - capture attempted and refused",
                  "REFUNDED - a captured payment that was later refunded"):
        d.add_paragraph(state, style="List Bullet")
    d.add_paragraph(
        "A captured payment can be refunded, transitioning it to REFUNDED status. "
        "Refund eligibility follows the standard 180-day chargeback window.")
    return d


def api_contract_doc() -> docx.document.Document:
    """Claim 8 (drifted) — see
    .scratch/presentable-legacy-demo/assets/03-new-docs-claim-set.md."""
    d = docx.Document()
    _stamp(d, "J. Kowalski", "Payments API Integration Contract",
           datetime(2019, 3, 14),
           "svn://svn.meridian.internal/arch/payments/integration-design.doc@r4821")

    d.add_heading("Payments API Integration Contract", level=0)
    _provenance(d, [
        ("Repository", "svn://svn.meridian.internal/arch/payments/integration-design.doc"),
        ("Revision", "r4821"),
        ("Author", "J. Kowalski (Architecture)"),
        ("Date", "2019-03-14"),
        ("Status", "Approved"),
    ])

    d.add_heading("1. Purpose", level=1)
    d.add_paragraph(
        "Contract for external callers of the Payments API: the supported endpoints "
        "and the error semantics they must handle.")

    d.add_heading("2. Endpoints", level=1)
    endpoints = d.add_table(rows=4, cols=3, style="Table Grid")
    for cell, head in zip(endpoints.rows[0].cells, ("Endpoint", "Method", "Purpose")):
        cell.paragraphs[0].add_run(head).bold = True
    for row, values in zip(endpoints.rows[1:], [
        ("/api/v2/payments", "POST", "Authorise a new payment for an order"),
        ("/api/v2/payments/{paymentId}", "GET", "Fetch a single payment"),
        ("/api/v2/payments/{paymentId}/capture", "POST", "Capture an authorised payment"),
    ]):
        for cell, value in zip(row.cells, values):
            cell.text = value

    d.add_heading("3. Error semantics", level=1)
    d.add_paragraph(
        "A capture attempted on a payment that is not AUTHORISED returns HTTP 400 Bad "
        "Request, with the payment's current status in the body. Callers should treat "
        "this as a client error: retrying without first checking payment status will "
        "fail again.")
    d.add_paragraph(
        "An authorise request for an unknown order, or a capture request for an "
        "unknown paymentId, both return HTTP 404 Not Found.")
    return d


def incident_postmortem_doc() -> docx.document.Document:
    """Claims 9 (drifted, absence) and 10 (undetermined) — see
    .scratch/presentable-legacy-demo/assets/03-new-docs-claim-set.md."""
    d = docx.Document()
    _stamp(d, "A. Nowak", "Payments Incident Postmortem 2019-10",
           datetime(2019, 11, 2),
           "svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc@r5107")

    d.add_heading("Postmortem: Invoicing Message Loss, 2019-10-22", level=0)
    _provenance(d, [
        ("Repository", "svn://svn.meridian.internal/ops/runbooks/payments-oncall.doc"),
        ("Revision", "r5107"),
        ("Author", "A. Nowak (Payments Ops)"),
        ("Date", "2019-11-02"),
        ("Status", "Live"),
    ])

    d.add_heading("1. Summary", level=1)
    d.add_paragraph(
        "On 2019-10-22, a deploy of the invoicing service introduced a change to the "
        "InvoiceRequestedEvent schema. The Kafka consumer could not deserialize "
        "messages produced before the deploy, and those messages were dropped rather "
        "than retried — nine orders were captured with no invoice ever raised.")

    d.add_heading("2. Root cause", level=1)
    d.add_paragraph(
        "The Kafka consumer had no error handling configured: a deserialization "
        "failure was logged and the message was discarded, with no way to recover it "
        "after the fact.")

    d.add_heading("3. Remediation", level=1)
    d.add_paragraph(
        "Following the incident, invoicing messages that fail deserialization are now "
        "routed to a dead-letter topic instead of being dropped. On-call can replay a "
        "dead-lettered message once the schema mismatch is fixed, closing the gap that "
        "caused the nine missing invoices.")

    d.add_heading("4. Monitoring", level=1)
    d.add_paragraph(
        "The following alert was added as a result of this incident:")
    alerts = d.add_table(rows=2, cols=3, style="Table Grid")
    for cell, head in zip(alerts.rows[0].cells, ("Alert", "Meaning", "First action")):
        cell.paragraphs[0].add_run(head).bold = True
    for cell, value in zip(alerts.rows[1].cells, (
        "payments-refund-failure-rate",
        "Refund attempts failing more than 3 times in 5 minutes",
        "Page payments on-call; treat as a payment-processor incident",
    )):
        cell.text = value
    return d


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in (("payments-invoicing-integration-design.docx", design_doc),
                        ("payments-oncall-runbook.docx", runbook),
                        ("payments-invoicing-data-model.docx", data_model_doc),
                        ("payments-api-integration-contract.docx", api_contract_doc),
                        ("payments-incident-postmortem-2019.docx", incident_postmortem_doc)):
        build().save(OUT / name)
        print(f"wrote demo/sources.legacy/{name}")


if __name__ == "__main__":
    main()
