# Changelog

## 0.1.0 (unreleased)

Initial version: ten provider adapters, sync and async clients, authentication, resilience,
webhooks, bulk operations and incremental synchronization.

Live runs (see `docs/status.md`):

- SAP S/4HANA (API sandbox, read only): `financial_records` remapped to the analytical query's
  real fields.
- ERPNext 16 (local site): new `time_zone` setting, needed to filter on aware datetimes
  (incremental sync); `register_webhook` sends the Webhook name; updating customer or supplier
  `email`/`phone` raises instead of being dropped. Adds the `tzdata` dependency on Windows.
- TallyPrime (local, Educational mode): creating a master whose name exists raises
  `ConflictError` instead of altering it; updating a missing master raises `NotFoundError`; an
  unknown `company` raises `ConfigurationError` instead of returning empty lists; ledger
  `region`/`postal_code`/`country` are read-only (write `LEDMAILINGDETAILS.LIST`).
