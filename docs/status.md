# Implementation status

## Implemented and tested with mocks

- [x] Core: adapter contract, registry, entry points, queries, mapping, overrides, custom entities
- [x] Sync and async clients, tenants
- [x] All authentication types
- [x] Retry, circuit breaker, rate limit, TLS, proxy setting, logging, metrics
- [x] OData v2 and v4, `$batch`, CSRF; XML; SOAP 1.1; JSON-RPC; RFC (with a fake connection)
- [x] Ten adapters, with contract tests and wire-level tests
- [x] Bulk creation, incremental sync, webhooks, file upload (Odoo, ERPNext)
- [x] Examples: their read paths run in the test suite against a local HTTP server

## Not verified

- [ ] **Most providers have not been run against a real system.** S/4HANA has been run read-only
      against SAP's shared API sandbox and Odoo against a local Docker instance (see the log below). Mocks encode the same assumptions as the
      adapters, so passing tests do not prove that a vendor's API behaves that way.
- [ ] Entity paths and fields marked `unconfirmed` or `secondary` in [capabilities](capabilities.md)
- [ ] Wire formats of Sage Intacct (site refused access), Infor M3 (no official page found), Oracle Fusion
      (reference not readable); S/4HANA writes, CSRF handling and `$batch` (the sandbox is read-only)
- [ ] The write paths of the examples
- [ ] RFC with a real SAP NW RFC SDK; mutual TLS and proxies against real endpoints

## Not implemented

- Idempotency keys by default: no provider's documentation that was read names a header, so
  `idempotency_header` is opt-in
- Webhook registration except ERPNext; file upload except Odoo and ERPNext
- Bulk update and delete; deletion detection in incremental sync
- Business Central, Dataverse, Infor LN and SyteLine, Intacct XML API, Tally JSON, Fusion FBDI,
  IDocs, NetSuite asynchronous requests
- ECC creation from canonical fields (BAPI parameters are passed through)
- Vendor (accounts payable) invoices as a canonical entity; use a custom entity

## Live verification log

| Provider | Release | Date | Scope |
|---|---|---|---|
| sap_s4hana | SAP API sandbox for S/4HANA Cloud public edition (`sandbox.api.sap.com/s4hanacloud`); release not shown | 2026-12-02 | Read only, API key auth via a custom plugin. Customers, vendors, products, sales and purchase orders with items, billing documents, material stock: list, get, `eq`/`gt`/`in`/`startswith`/`contains` filters, sort, `$select`, paging, `$inlinecount`, async, incremental sync. `financial_records` was mapped to fields that do not exist; remapped from the sandbox's `$metadata`. Writes return 405 there and remain unverified. |
| odoo | Odoo 19.0 Community (`odoo:19` Docker image, build 19.0-20261123), local, demo data, JSON-2 with an API key | 2026-12-02 | All ten entities listed; get; sort, `contains`/`startswith`/`gt` filters, offset paging; create and update of a customer; sales order with a line, then `action_confirm`; customer invoice, then `action_post`; `bulk_create`; attachment upload; delete; `NotFoundError` on a missing id; async; incremental sync. Odoo answers an unknown field with HTTP 500. |
