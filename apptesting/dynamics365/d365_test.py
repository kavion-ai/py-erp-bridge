"""py-erp-bridge ko Dynamics 365 Finance & Operations (trial, Contoso demo data) par test karo.

Chalane se pehle (guide: D365_TESTING_GUIDE.md):
    PowerShell:
        $env:D365_BASE_URL = "https://XXXX.operations.dynamics.com"   # trial ka URL, end me / nahi
        $env:D365_TENANT_ID = "..."; $env:D365_CLIENT_ID = "..."; $env:D365_CLIENT_SECRET = "..."
        python apptesting/dynamics365/d365_test.py
    Ya app registration ke bina (sirf agar token mil jaye):
        $env:D365_TOKEN = (az account get-access-token --resource $env:D365_BASE_URL `
                           --query accessToken -o tsv)

Optional env (Contoso USMF ke default):
    D365_COMPANY          default usmf
    D365_CUSTOMER_GROUP   default 10
    D365_VENDOR_GROUP     default 10
    D365_JOURNAL_NAME     default GenJrn
    D365_ITEM             default A0001   (sales order line ke liye, USMF me maujood item)
    D365_SITE / D365_WAREHOUSE   default 1 / 11

Script jo banati hai wo end me delete karti hai (naam "PYERP-TEST ... <time>"). Sirf trial /
sandbox par chalao, kabhi production par nahi.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from py_erp_bridge import ERPClient, IncrementalSync, InMemorySyncState
from py_erp_bridge.exceptions import (
    APIError,
    CircuitOpenError,
    ConfigurationError,
    ConflictError,
    MappingError,
    NotFoundError,
    TransportError,
    UnsupportedOperationError,
)
from py_erp_bridge.providers.dynamics365 import Dynamics365Adapter

TAG = "PYERP-TEST"
RUN = datetime.now().strftime("%H%M%S")
RESULTS: list[tuple[str, str, str]] = []
ENV = os.environ.get
COMPANY = ENV("D365_COMPANY", "usmf")
CANONICAL = [
    "customers",
    "vendors",
    "products",
    "sales_orders",
    "purchase_orders",
    "invoices",
    "financial_records",
]


def build_config(company: str = COMPANY, **extra: object) -> dict[str, object]:
    """Trial ke liye config: client credentials, ya D365_TOKEN ho to bearer."""
    base_url = os.environ["D365_BASE_URL"].rstrip("/")
    auth: dict[str, object]
    if ENV("D365_TOKEN"):
        auth = {"type": "bearer", "token": os.environ["D365_TOKEN"]}
    else:
        auth = {
            "type": "oauth2_client_credentials",
            "token_url": (
                f"https://login.microsoftonline.com/{os.environ['D365_TENANT_ID']}"
                "/oauth2/v2.0/token"
            ),
            "scope": f"{base_url}/.default",
            "client_id": os.environ["D365_CLIENT_ID"],
            "client_secret": os.environ["D365_CLIENT_SECRET"],
        }
    return {
        "base_url": base_url,
        "company": company,
        "auth": auth,
        "timeout": {"read": 120, "write": 120},
        "retry": {"max_attempts": 3, "base_delay": 1, "max_delay": 10},
        "custom_entities": {
            "sales_order_lines": {
                "path": "SalesOrderLinesV2",
                "key_fields": ["dataAreaId", "InventoryLotId"],
                "operations": ["list", "get", "create", "delete"],
            },
        },
        **extra,
    }


def check(condition: bool, message: str) -> None:
    """Assert jaisa, par saaf message ke saath."""
    if not condition:
        raise AssertionError(message)


def expect(
    error: type[Exception] | tuple[type[Exception], ...], action: Callable[[], object], label: str
) -> None:
    """``action`` ko ``error`` dena chahiye; kuch aur hua to test fail."""
    try:
        result = action()
    except (TransportError, CircuitOpenError):
        raise  # network problem ko "sahi" mat gino
    except error as exc:
        print(f"sahi: {label} -> {type(exc).__name__}: {str(exc)[:150]}")
    else:
        raise AssertionError(f"{label}: {error} nahi aaya, mila: {result!r}"[:300])


def run(name: str, test: Callable[[], None]) -> None:
    """Ek test chalao aur result yaad rakho."""
    print(f"\n=== {name} ===")
    start = time.perf_counter()
    try:
        test()
    except Exception as exc:  # har failure report karni hai
        RESULTS.append((name, "FAIL", f"{type(exc).__name__}: {str(exc)[:200]}"))
        print("FAIL:", type(exc).__name__, str(exc)[:600])
        if ENV("VERBOSE") == "1":
            traceback.print_exc()
    else:
        RESULTS.append((name, "PASS", f"{time.perf_counter() - start:.1f}s"))


def short(record: object) -> dict[str, object]:
    """Canonical record ke sirf bhare hue fields."""
    data = record.model_dump(exclude={"raw", "provider", "provider_fields"})  # type: ignore[attr-defined]
    return {k: v for k, v in data.items() if v not in (None, [], {})}


def tests(erp: ERPClient) -> None:
    """Saare tests."""
    made: list[tuple[str, str]] = []  # (entity, id) cleanup ke liye, ulte order me delete
    state: dict[str, str] = {}
    customer = f"PY{RUN}C"
    vendor = f"PY{RUN}V"

    # ---------- A. Connection + metadata + read ----------
    def connection() -> None:
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        check(status.healthy, "connection fail (URL, token, Entra app mapping dekho)")

    def metadata() -> None:
        entities = erp.execute("list_entities")
        check(isinstance(entities, list) and len(entities) > 100, f"entities: {entities!r:.200}")
        print("data entities:", len(entities), "| pehla:", entities[0])
        names = {str(v) for e in entities for v in e.values() if isinstance(v, str)}
        missing = [
            f"{n}={s.path}"
            for n, s in Dynamics365Adapter.default_entities.items()
            if s.path not in names
        ]
        print("SalesOrderLinesV2 hai:", "SalesOrderLinesV2" in names)
        check(not missing, f"ye collection names environment me nahi mile: {missing}")
        legal = erp.request("GET", "/data/LegalEntities", params={"$select": "LegalEntityId,Name"})
        print("LegalEntities:", legal.status_code, legal.text[:300])

    def fields_exist() -> None:
        problems: list[str] = []
        for name, spec in Dynamics365Adapter.default_entities.items():
            page = getattr(erp, name).list_page(page_size=1)
            if not page.items:
                print(f"{name}: koi record nahi, field check skip")
                continue
            raw = page.items[0].raw
            absent = [f.source for f in spec.fields if f.source.split(".")[0] not in raw]
            absent += [k for k in spec.key_fields if k not in raw]
            print(f"{name}: {len(raw)} raw fields, missing: {absent}")
            problems += [f"{name}.{a}" for a in absent]
        check(not problems, f"mapped fields record me nahi: {problems}")

    def read_all() -> None:
        for name in CANONICAL:
            records = getattr(erp, name).get_all(limit=3)
            print(f"{name}: {len(records)} |", [short(r) for r in records[:2]])
            check(len(records) > 0, f"{name} khaali (Contoso USMF me data hona chahiye)")
            state[f"{name}_id"] = str(records[0].id)

    def get_by_id() -> None:
        for name in CANONICAL:
            key = state.get(f"{name}_id")
            if not key:
                continue
            record = getattr(erp, name).get(key)
            print(f"{name} get {key}:", short(record))
            check(str(record.id) == key, f"{name}: id {record.id} != {key}")
        bare = state["customers_id"].split("/", 1)[1]
        check(str(erp.customers.get(bare).id) == state["customers_id"], "bare account se get fail")

    # ---------- B. Writes ----------
    def customer_crud() -> None:
        created = erp.customers.create(
            {
                "name": f"{TAG} Customer {RUN}",
                "email": f"py{RUN}@example.com",
                "currency": "USD",
                "provider_fields": {
                    "CustomerAccount": customer,
                    "CustomerGroupId": ENV("D365_CUSTOMER_GROUP", "10"),
                    "PartyType": "Organization",
                },
            }
        )
        made.append(("customers", str(created.id)))
        print("create:", short(created))
        got = erp.customers.get(customer)
        print("get:", short(got))
        check(got.name == f"{TAG} Customer {RUN}", f"naam: {got.name}")
        check(got.email == f"py{RUN}@example.com", f"create par email nahi gaya: {got.email}")
        check(got.currency == "USD", f"currency: {got.currency}")

        erp.customers.update(customer, {"name": f"{TAG} Renamed {RUN}"})
        check(erp.customers.get(customer).name == f"{TAG} Renamed {RUN}", "naam update nahi hua")
        try:
            erp.customers.update(customer, {"email": f"new{RUN}@example.com"})
        except (UnsupportedOperationError, MappingError) as exc:
            print("email update mana:", exc)
        else:
            email = erp.customers.get(customer).email
            print("email update ke baad:", email)
            check(email == f"new{RUN}@example.com", f"email update chupchaap drop: {email}")

    def etag_conflict() -> None:
        raw = erp.customers.get(customer).raw
        etag = str(raw.get("@odata.etag") or "")
        print("etag:", etag[:60])
        check(bool(etag), "record me @odata.etag nahi")
        erp.customers.update(customer, {"name": f"{TAG} Etag {RUN}"}, etag=etag)
        expect(
            ConflictError,
            lambda: erp.customers.update(customer, {"name": "stale"}, etag=etag),
            "purane etag se update",
        )

    def duplicate() -> None:
        before = erp.customers.get(customer).name
        expect(
            APIError,
            lambda: erp.customers.create(
                {
                    "name": "dup",
                    "provider_fields": {
                        "CustomerAccount": customer,
                        "CustomerGroupId": ENV("D365_CUSTOMER_GROUP", "10"),
                        "PartyType": "Organization",
                    },
                }
            ),
            "same CustomerAccount dobara",
        )
        check(erp.customers.get(customer).name == before, "duplicate ne record badla")
        expect(
            NotFoundError,
            lambda: erp.customers.update(f"NOPE{RUN}", {"name": "x"}),
            "missing customer update",
        )

    def vendor_crud() -> None:
        created = erp.vendors.create(
            {
                "name": f"{TAG} Vendor {RUN}",
                "currency": "USD",
                "provider_fields": {
                    "VendorAccountNumber": vendor,
                    "VendorGroupId": ENV("D365_VENDOR_GROUP", "10"),
                },
            }
        )
        made.append(("vendors", str(created.id)))
        print("create:", short(created))
        erp.vendors.update(vendor, {"name": f"{TAG} Vendor2 {RUN}"})
        got = erp.vendors.get(vendor)
        print("get:", short(got))
        check(got.name == f"{TAG} Vendor2 {RUN}", f"vendor naam: {got.name}")

    def sales_order() -> None:
        order = erp.sales_orders.create({"customer_id": customer, "currency": "USD"})
        made.append(("sales_orders", str(order.id)))
        print("order:", short(order))
        check(bool(order.number), "SalesOrderNumber wapas nahi aaya")
        line = erp.entity("sales_order_lines").create(
            {
                "SalesOrderNumber": order.number,
                "ItemNumber": ENV("D365_ITEM", "A0001"),
                "OrderedSalesQuantity": 2,
                "ShippingSiteId": ENV("D365_SITE", "1"),
                "ShippingWarehouseId": ENV("D365_WAREHOUSE", "11"),
            }
        )
        print("line:", {k: line.raw.get(k) for k in ("InventoryLotId", "ItemNumber", "LineAmount")})
        lines = erp.entity("sales_order_lines").get_all(filters={"SalesOrderNumber": order.number})
        check(len(lines) == 1, f"order par {len(lines)} lines")
        got = erp.sales_orders.get(str(order.id))
        print("get:", short(got))
        check(got.customer_id == customer, f"customer_id: {got.customer_id}")
        expect(
            Exception,
            lambda: erp.sales_orders.create({"customer_id": customer, "items": [{"quantity": 1}]}),
            "header ke saath lines",
        )

    def purchase_order() -> None:
        order = erp.purchase_orders.create({"vendor_id": vendor, "currency": "USD"})
        made.append(("purchase_orders", str(order.id)))
        print("order:", short(order))
        check(bool(order.number), "PurchaseOrderNumber wapas nahi aaya")
        check(erp.purchase_orders.get(str(order.id)).vendor_id == vendor, "vendor_id galat")

    def journal() -> None:
        header = erp.financial_records.create(
            {
                "description": f"{TAG} Journal {RUN}",
                "provider_fields": {"JournalName": ENV("D365_JOURNAL_NAME", "GenJrn")},
            }
        )
        made.append(("financial_records", str(header.id)))
        print("journal:", short(header))
        check(bool(header.number), "JournalBatchNumber wapas nahi aaya")
        erp.financial_records.update(str(header.id), {"description": f"{TAG} Journal2 {RUN}"})
        got = erp.financial_records.get(str(header.id))
        check(got.description == f"{TAG} Journal2 {RUN}", f"description: {got.description}")

    def product() -> None:
        sku = f"PY{RUN}P"
        try:
            created = erp.products.create(
                {
                    "sku": sku,
                    "name": f"PY{RUN}",
                    "provider_fields": {
                        "ItemNumber": sku,
                        "ProductType": "Item",
                        "ProductSubType": "Product",
                        "ProductName": f"{TAG} Product {RUN}",
                        "ItemModelGroupId": ENV("D365_ITEM_MODEL_GROUP", "FIFO"),
                        "ItemGroupId": ENV("D365_ITEM_GROUP", "Audio"),
                        "StorageDimensionGroupName": ENV("D365_STORAGE_GROUP", "SiteWH"),
                        "TrackingDimensionGroupName": ENV("D365_TRACKING_GROUP", "None"),
                        "InventoryUnitSymbol": "ea",
                        "SalesUnitSymbol": "ea",
                        "PurchaseUnitSymbol": "ea",
                    },
                }
            )
        except APIError as exc:
            # ReleasedProductsV2 par create shayad mana ho (ReleasedProductCreationsV2 alag hai)
            raise AssertionError(f"product create: {exc} | code={exc.code}") from exc
        print("product:", short(created))
        check(erp.products.get(sku).sku == sku, "product get fail")

    def bulk_and_atomic() -> None:
        def payload(suffix: str) -> dict[str, object]:
            return {
                "name": f"{TAG} Bulk {suffix} {RUN}",
                "provider_fields": {
                    "CustomerAccount": f"PY{RUN}{suffix}",
                    "CustomerGroupId": ENV("D365_CUSTOMER_GROUP", "10"),
                    "PartyType": "Organization",
                },
            }

        result = erp.customers.bulk_create([payload("A"), payload("B")])
        ok = [str(i.record.id) for i in result.succeeded if i.record]
        made.extend(("customers", i) for i in ok)
        print("bulk:", ok, "| failed:", [str(i.error)[:150] for i in result.failed])
        check(len(ok) == 2, "bulk me dono customer nahi bane")

        good = {
            "CustomerAccount": f"PY{RUN}X",
            "OrganizationName": f"{TAG} Atomic {RUN}",
            "CustomerGroupId": ENV("D365_CUSTOMER_GROUP", "10"),
            "PartyType": "Organization",
            "dataAreaId": COMPANY,
        }
        bad = {**good, "CustomerAccount": f"PY{RUN}Y", "CustomerGroupId": "NOPE-GROUP"}
        expect(
            APIError,
            lambda: erp.execute("create_atomic", entity="customers", payloads=[good, bad]),
            "atomic me ek kharab record",
        )
        try:
            erp.customers.get(f"PY{RUN}X")
        except NotFoundError:
            print("sahi: atomic rollback, achha record bhi nahi bana")
        else:
            made.append(("customers", f"{COMPANY}/PY{RUN}X"))
            raise AssertionError("atomic fail hua par pehla record ban gaya")

    # ---------- D. Queries ----------
    def queries() -> None:
        sample = erp.customers.get_all(limit=1)[0]
        word = (sample.name or "a").split()[0]
        print("contains", word, ":", len(erp.customers.get_all(filters={"name__contains": word})))
        starts = erp.customers.get_all(filters={"name__startswith": word}, limit=5)
        check(all((c.name or "").startswith(word) for c in starts), "startswith galat")
        exact = erp.customers.get_all(filters={"name": sample.name})
        check(any(c.id == sample.id for c in exact), "eq filter me record nahi")
        some = [c.name for c in erp.customers.get_all(limit=3) if c.name]
        within = erp.customers.get_all(filters={"name__in": some})
        check({c.name for c in within} == set(some), f"in filter: {len(within)} records")
        desc = erp.customers.get_all(sort=["-name"], limit=5)
        names = [c.name or "" for c in desc]
        print("desc:", names)
        check(names == sorted(names, reverse=True), "sort desc galat")
        sel = erp.customers.list_page(select=["name"], page_size=2)
        print("select raw keys:", sorted(sel.items[0].raw))
        seen: list[str] = []
        cursor = None
        for _ in range(3):
            page = erp.customers.list_page(page_size=2, cursor=cursor, sort=["name"])
            seen += [str(c.id) for c in page.items]
            cursor = page.next_cursor
        print("paging:", seen, "| next:", cursor)
        check(len(seen) == len(set(seen)) == 6, "paging me duplicate ya kam records")
        since = date.today() - timedelta(days=3650)
        recent = erp.invoices.get_all(filters={"invoice_date__ge": since}, limit=3)
        print("invoices since", since, ":", [short(i) for i in recent])
        expect(
            UnsupportedOperationError,
            lambda: erp.customers.get_all(filters={"name__contains": "a*b"}),
            "* wala contains",
        )
        expect(MappingError, lambda: erp.customers.get_all(filters={"phone": "1"}), "unmapped")

    def cross_company() -> None:
        with ERPClient("dynamics365", build_config(cross_company=True)) as other:
            areas = {str(c.raw.get("dataAreaId")) for c in other.customers.get_all(limit=500)}
        print("cross-company dataAreaIds:", sorted(areas))
        check(len(areas) > 1, "cross_company par bhi ek hi company")
        mine = {str(c.raw.get("dataAreaId")) for c in erp.customers.get_all(limit=50)}
        check(mine == {COMPANY}, f"company filter ke baad bhi: {mine}")

    def errors() -> None:
        expect(NotFoundError, lambda: erp.customers.get(f"NOPE{RUN}"), "missing customer")
        expect(
            APIError,
            lambda: erp.customers.create(
                {"name": "x", "provider_fields": {"NoSuchField": 1, "CustomerAccount": "Q"}}
            ),
            "unknown field",
        )

    def wrong_company() -> None:
        with ERPClient("dynamics365", build_config(company="zzzz")) as bad:
            status = bad.test_connection()
            print("wrong company health:", status.healthy, status.detail)
            expect(
                (ConfigurationError, APIError),
                lambda: bad.customers.get_all(limit=1),
                "galat company par list",
            )

    # ---------- E. Async ----------
    def async_and_sync() -> None:
        async def main() -> None:
            async with ERPClient.create_async("dynamics365", build_config()) as aerp:
                a, b, c = await asyncio.gather(
                    aerp.customers.get_all(limit=20),
                    aerp.vendors.get_all(limit=20),
                    aerp.sales_orders.get_all(limit=20),
                )
                print("parallel:", len(a), len(b), len(c))
                store = InMemorySyncState()
                await store.save("customers", datetime.now(UTC) - timedelta(minutes=10))

                async def handler(record: object) -> None:
                    pass

                try:
                    await IncrementalSync(aerp.customers, store).run(handler)
                except UnsupportedOperationError as exc:
                    print("incremental sync mana (modified field nahi) ->", str(exc)[:120])
                else:
                    print("incremental sync chala")

        asyncio.run(main())

    def cleanup() -> None:
        failed: list[str] = []
        for entity, key in reversed(made):
            try:
                getattr(erp, entity).delete(key)
                print("deleted", entity, key)
            except Exception as exc:  # sab delete karne ki koshish karo
                failed.append(f"{entity} {key}: {str(exc)[:150]}")
        check(not failed, f"delete fail: {failed}")

    for name, test in [
        ("A1 connection", connection),
        ("A2 metadata: collection names", metadata),
        ("A3 mapped fields exist", fields_exist),
        ("A4 read all entities", read_all),
        ("A5 get by id", get_by_id),
        ("B1 customer create/get/update", customer_crud),
        ("B2 etag conflict", etag_conflict),
        ("B3 duplicate + missing update", duplicate),
        ("B4 vendor create/update", vendor_crud),
        ("B5 sales order + line", sales_order),
        ("B6 purchase order", purchase_order),
        ("B7 journal header", journal),
        ("B8 released product create", product),
        ("B9 bulk ($batch) + atomic rollback", bulk_and_atomic),
        ("D1 filters, sort, select, paging", queries),
        ("D2 cross-company", cross_company),
        ("D3 errors", errors),
        ("D4 wrong company", wrong_company),
        ("E1 async + incremental sync", async_and_sync),
        ("Z1 cleanup (delete)", cleanup),
    ]:
        run(name, test)
        if name.startswith("A1") and RESULTS[-1][1] == "FAIL":
            print("\nConnection hi nahi bana, baaki tests skip. Guide ka Step 5 dekho.")
            return


def main() -> int:
    """Tests chalao aur summary do."""
    print("url:", ENV("D365_BASE_URL"), "| company:", COMPANY, "| run:", RUN)
    with ERPClient("dynamics365", build_config()) as erp:
        tests(erp)
    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:40} {detail}")
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
