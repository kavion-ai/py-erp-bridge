# TallyPrime

Provider name: `tally`. Status: run against a local TallyPrime in Educational mode on 2026-12-03
(see [status](../status.md)); other releases and licensed editions are not verified.
Entities, fields, evidence and limitations: [capabilities](../capabilities.md). Runnable code:
[`examples/tally.py`](../../examples/tally.py).

## What was verified

Read in Tally's documentation: ports, envelopes, static variables, ledger create and alter, vouchers,
import results. JSON (TallyPrime 7.0+) is not implemented; XML works on all releases.

Seen in the live run:

- Voucher collections (`Vouchers : VoucherType` with `CHILDOF`) return only that voucher type;
  `MASTERID` matches the `LASTVCHID` of the import.
- An import with `ACTION="Create"` **alters** a master that already has the name. The adapter
  therefore looks the name up among all masters of that type (any group, ignoring case) and raises
  `ConflictError`. An alter of a missing name makes Tally try to create it, so `update` checks first
  and raises `NotFoundError`. Both checks read the type's full name list.
- With an unknown `company`, exports return empty collections. When a collection comes back empty,
  the adapter checks the list of open companies and raises `ConfigurationError`; so does the
  health check.
- `PINCODE`, `LEDSTATENAME` and `COUNTRYNAME` are computed from the ledger's
  `LEDMAILINGDETAILS.LIST`. Tally ignores them on import, so `region`, `postal_code` and `country`
  are read-only. Write the list through `provider_fields` with an `APPLICABLEFROM` date (without
  it the details are dropped); an alter that sends the list replaces it entirely.
- Unit names with digits are rejected (`BAD UNIT NAME`).
- Educational mode accepts vouchers dated only on the 1st, 2nd and 31st of a month.

Menu paths below can differ between releases; the vendor's documentation is authoritative.

## Enable API access and create the integration

Open the company in TallyPrime. Let Tally act as a server on port 9000: *F1 > Settings > Advanced Configuration*, or *Exchange > Data Synchronization* (the documentation names both).

## Permissions

None: whoever reaches the port can read and write. Keep it on localhost or behind a VPN and an authenticating proxy.

## Credentials to collect

None. `basic` auth is available for a proxy in front of Tally.

## Find the endpoint

`http://<host>:9000`. Set `allow_insecure_http` for a remote host only on a trusted network.

## Configure

```python
{"base_url": "http://localhost:9000", "company": "Acme Ltd"}
```

## Test the connection

```python
from py_erp_bridge import ERPClient

with ERPClient("tally", config) as erp:
    print(erp.test_connection())
```

## Read and write records

Masters (customers, vendors, products) support list, get, create and update; the name is the key.
A ledger's address goes in its mailing details:

```python
erp.customers.create(
    {
        "name": "Acme Traders",
        "email": "ap@acme.test",
        "provider_fields": {
            "LEDMAILINGDETAILS.LIST": {
                "APPLICABLEFROM": "20260401",
                "ADDRESS.LIST": {"ADDRESS": ["12 MG Road", "Camp"]},
                "PINCODE": "411001",
                "STATE": "Maharashtra",
                "COUNTRY": "India",
            }
        },
    }
)
```

Every list reads the whole collection and filters locally. Limit vouchers with
`params={"from_date": "20240401", "to_date": "20250331"}`. Deletion is not implemented.

```python
for customer in erp.customers.iterate(limit=100):
    print(customer.id, customer.name, customer.raw)

customer = erp.customers.get("1001")
print(erp.capabilities()["customers"])  # supported operations
```

## Provider-specific features

`execute('import_voucher', ...)` imports a voucher from native fields after checking that entries balance.
