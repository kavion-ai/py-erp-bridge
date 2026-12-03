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
      against SAP's shared API sandbox, Odoo and ERPNext against local Docker instances, and Tally against a local TallyPrime
      (see the log below). Mocks encode the same assumptions as the
      adapters, so passing tests do not prove that a vendor's API behaves that way.
- [ ] Dynamics 365 Finance & Operations: on 2026-12-03 Microsoft's product page offered Finance and
      Supply Chain Management only as a demo request, with no self-service trial, so the adapter has
      not been run. See [the provider guide](providers/dynamics365.md#test-environment).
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
| erpnext | ERPNext 16.61.0 / Frappe 16.62.0 (`frappe/erpnext:v16.61.0` Docker image), local, no demo data, API key | 2026-12-03 | Mapped fields checked against DocType metadata. All ten entities listed; get with lines; create of customer, supplier, item, employee; sales order, invoice, payment entry and stock entry (custom entity) created, submitted and cancelled; purchase order draft; `eq`/`gt`/`ge`/`in`/`contains`/`startswith` filters, sort, `select`, paging; file upload; webhook registration with a delivered, verified signature; delete; `NotFoundError`; async; incremental sync. Fixed: `register_webhook` sent no name (Webhook is named by prompt); updating customer/supplier email or phone was silently dropped (now refused); timestamps were read as UTC though they are site-local (new `time_zone` setting). |
| tally | TallyPrime, Educational mode, XML server on port 9000 (export header reports release 7.2), new company, no demo data | 2026-12-03 | All nine entities listed; ledgers (customers, vendors, custom entity), unit and stock item with opening stock created; ledger alter; `bulk_create`; Sales, Receipt and Journal vouchers imported with `import_voucher` and read back through `invoices`, `payments` and `financial_records` by `MASTERID` (the voucher collections with `CHILDOF` work, and types do not mix); `from_date`/`to_date`; local filters; `NotFoundError`; Tally errors inside HTTP 200 (unknown ledger, unknown group, bad unit name); async. Fixed: a create with an existing name altered that master (now `ConflictError`); an alter of a missing name tried to create it (now `NotFoundError`); an unknown `company` returned empty lists (now `ConfigurationError`, also in the health check); `region`/`postal_code`/`country` were dropped on write, as Tally computes them from `LEDMAILINGDETAILS.LIST` (now read-only). |
