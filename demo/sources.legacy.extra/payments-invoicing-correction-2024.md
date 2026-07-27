# Payments / Invoicing Integration: 2024 Correction

**Repository:** github.com/meridian/payments-invoicing
**Commit:** a1b2c3d
**Author:** M. Osei (Platform)
**Date:** 2024-06-03
**Status:** Approved
**Corrects:** Payments / Invoicing Integration Design (SVN r4821, J. Kowalski, 2019-03-14),
section "Invoice creation on capture"

## Why this correction

The 2019 integration design documents invoice creation as a synchronous
`POST /api/v1/invoices` call made inside the capture transaction, with the invoice
identifier returned in the same response. That description has not been accurate since the
2021 Kafka migration and should no longer be relied on.

## Invoice creation today

On a successful capture, Payments publishes an `InvoiceRequestedEvent` to the
`invoice.requested.v1` Kafka topic. Invoicing consumes the event asynchronously and creates
the invoice in its own transaction. Capture latency no longer includes invoicing latency,
and a caller of the capture endpoint does not receive an invoice identifier in the capture
response — the invoice must be looked up separately once invoicing has processed the event.

## What did not change

Capture preconditions are unchanged: a capture is still refused unless the payment is
AUTHORISED.
