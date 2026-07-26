"""Generate the two 2019 legacy .docx sources for the legacy-migration demo.

They are generated rather than hand-made so the corpus is reviewable: a Word
binary in git is a blob nobody can read in a diff, and every claim in these
documents is load-bearing. The claim -> outcome contract they satisfy lives in
.scratch/legacy-code-alignment/assets/04-scenario-content-design.md — each
claim below is engineered to produce exactly one Verify outcome against
demo/code/, and the runbook repeats the design doc's stale REST claim on
purpose, so a similarity-ranked retriever finds two corroborating sources for
the wrong answer.

The output .docx files are checked in alongside demo/sources.baseline/, so a
plain clone can run the demo; re-run this after editing to regenerate them.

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


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in (("payments-invoicing-integration-design.docx", design_doc),
                        ("payments-oncall-runbook.docx", runbook)):
        build().save(OUT / name)
        print(f"wrote demo/sources.legacy/{name}")


if __name__ == "__main__":
    main()
