# ERPNext

Provider name: `erpnext`. Status: run against a local ERPNext 16.61 site (Frappe 16.62) on
2026-12-03; see [status](../status.md).
Entities, fields, evidence and limitations: [capabilities](../capabilities.md). Runnable code:
[`examples/erpnext.py`](../../examples/erpnext.py).

## What was verified

Read in Frappe's documentation: REST resources, filters, authentication, file upload and webhook
signature (`X-Frappe-Webhook-Signature`, base64 HMAC-SHA256).

Run against a local ERPNext 16.61 site (Docker, `frappe/erpnext:v16.61.0`, no demo data) with an
API key:

- Every mapped field, including line fields and the Webhook DocType's fields, was checked against
  the site's DocType metadata.
- All ten entities were listed and read with `get`. Customers, suppliers, items and employees were
  created. Sales and purchase orders with lines, sales invoices, payment entries and a stock entry
  (custom entity) were created, submitted and cancelled; drafts and masters were deleted.
- Also exercised: sort; `eq`, `gt`, `ge`, `in`, `contains` and `startswith` filters; `select`;
  offset paging; file upload; webhook registration with a delivered and verified signature; async;
  incremental sync.

Three things were fixed after this run:

- Customer and Supplier `email_id`/`mobile_no` are read-only fields fetched from the primary
  Contact. ERPNext uses them when the document is inserted (it creates the Contact) but drops them
  on update, so updating `email` or `phone` now raises `UnsupportedOperationError`. Update the
  Contact instead.
- The Webhook DocType is named by prompt, so `register_webhook` now sends a name
  (`<DocType>-<event>-<hash of the URL>`). Registering the same URL and event twice fails as a
  duplicate.
- Timestamps are in the site's time zone without an offset; see `time_zone` below.

Other observed behaviour: ERPNext ignores unknown fields on create, answers a filter on an unknown
field with `DataError` (HTTP 417), and refuses to delete documents that have ledger entries or
links (`LinkExistsError`), even after cancelling them.

Menu paths below can differ between releases; the vendor's documentation is authoritative.

## Enable API access and create the integration

Create an integration user. Nothing else is needed.

## Permissions

Roles with permissions on each DocType.

## Credentials to collect

*User > Settings > API Access > Generate Keys*: API key and secret.

## Find the endpoint

The site URL.

## Configure

```python
{
    "base_url": "https://SITE",
    "auth": {"type": "api_key", "prefix": "token ", "key": "API_KEY:API_SECRET"},
    "time_zone": "Asia/Kolkata",  # System Settings > Time Zone
}
```

`time_zone` is optional but needed for incremental sync. ERPNext stores `modified` and `creation`
in the site's time zone without an offset. With `time_zone` set, these come back with the site's
offset, and timezone-aware datetimes in filters are converted to site time. Without it, filtering
on an aware datetime raises `UnsupportedOperationError` instead of comparing the wrong times.
Naive datetimes are always sent as site time.

## Test the connection

```python
from py_erp_bridge import ERPClient

with ERPClient("erpnext", config) as erp:
    print(erp.test_connection())
```

## Read and write records

All documents support CRUD except Bin and GL Entry. Lists omit items; `get` includes them. Created
documents are drafts until `execute('submit', entity=..., key=...)`; cancel before deleting.
Customer and supplier `email` and `phone` are written on create only (see above).

```python
for customer in erp.customers.iterate(limit=100):
    print(customer.id, customer.name, customer.raw)

customer = erp.customers.get("1001")
print(erp.capabilities()["customers"])  # supported operations
```

## Provider-specific features

File upload, webhook registration and `execute('call_method', ...)` are supported.
