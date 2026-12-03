"""py-erp-bridge ko local TallyPrime (Educational mode) par test karo: masters + vouchers.

Chalane se pehle (guide: TALLY_TESTING_GUIDE.md):
    TallyPrime chalu ho, company khuli ho, XML server port 9000 par on ho.
    python apptesting/tally/tally_test.py

Optional env:
    TALLY_URL           default http://localhost:9000
    TALLY_COMPANY       default "PyERP Test Co" (Tally me jo company khuli hai uska exact naam)
    TALLY_VOUCHER_DATE  default is mahine ki 1 tareekh (YYYYMMDD). Educational mode me voucher
                        sirf 1, 2 aur 31 tareekh par bante hain; date company ke FY me ho.

Tally me delete library me nahi hai, isliye records reh jaate hain. Naam "PYERP-TEST ... <time>"
hote hain, taaki har run naya ho. Sirf alag test company par chalao, kabhi asli books par nahi.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from py_erp_bridge import ERPClient, IncrementalSync, InMemorySyncState
from py_erp_bridge.exceptions import (
    BusinessRuleError,
    ConfigurationError,
    ConflictError,
    MappingError,
    NotFoundError,
    PayloadValidationError,
    UnsupportedOperationError,
)

TAG = "PYERP-TEST"
RUN = datetime.now().strftime("%H%M%S")  # har run ke naam alag
RESULTS: list[tuple[str, str, str]] = []
COMPANY = os.environ.get("TALLY_COMPANY", "PyERP Test Co")
VOUCHER_DATE = os.environ.get("TALLY_VOUCHER_DATE") or date.today().replace(day=1).strftime(
    "%Y%m%d"
)
MASTER_OPS = ["list", "get", "create", "update"]


def build_config(company: str = COMPANY) -> dict[str, object]:
    """Local Tally ke liye config."""
    return {
        "base_url": os.environ.get("TALLY_URL", "http://localhost:9000"),
        "company": company,
        "retry": {"max_attempts": 2, "base_delay": 0.5, "max_delay": 2},
        # Library ke built-in entities ke alawa Tally ke doosre masters
        "custom_entities": {
            "ledgers": {"path": "Ledger", "key_fields": ["NAME"], "operations": MASTER_OPS},
            "units": {"path": "Unit", "key_fields": ["NAME"], "operations": MASTER_OPS},
            "groups": {"path": "Group", "key_fields": ["NAME"], "operations": ["list", "get"]},
        },
    }


def check(condition: bool, message: str) -> None:
    """Assert jaisa, par saaf message ke saath."""
    if not condition:
        raise AssertionError(message)


def expect(error: type[Exception], action: Callable[[], object], label: str) -> None:
    """``action`` ko ``error`` dena chahiye; kuch aur hua to test fail."""
    try:
        result = action()
    except error as exc:
        print(f"sahi: {label} -> {type(exc).__name__}: {str(exc)[:150]}")
    else:
        raise AssertionError(f"{label}: {error.__name__} nahi aaya, mila: {result!r}"[:300])


def run(name: str, test: Callable[[], None]) -> None:
    """Ek test chalao aur result yaad rakho."""
    print(f"\n=== {name} ===")
    start = time.perf_counter()
    try:
        test()
    except Exception as exc:  # har failure report karni hai
        RESULTS.append((name, "FAIL", f"{type(exc).__name__}: {str(exc)[:200]}"))
        print("FAIL:", type(exc).__name__, str(exc)[:500])
        if os.environ.get("VERBOSE") == "1":
            traceback.print_exc()
    else:
        RESULTS.append((name, "PASS", f"{time.perf_counter() - start:.1f}s"))


def short(record: object) -> dict[str, object]:
    """Canonical record ke sirf bhare hue fields."""
    data = record.model_dump(exclude={"raw", "provider", "provider_fields"})  # type: ignore[attr-defined]
    return {k: v for k, v in data.items() if v not in (None, [], {})}


def tests(erp: ERPClient, config: dict[str, object]) -> None:
    """Saare tests."""
    state: dict[str, str] = {}
    customer = f"{TAG} Customer {RUN}"
    vendor = f"{TAG} Vendor {RUN}"
    sales_ledger = f"{TAG} Sales {RUN}"
    expense_ledger = f"{TAG} Expense {RUN}"
    unit = "PY" + "".join(chr(ord("A") + int(d)) for d in RUN)  # Tally unit naam me digit nahi
    item = f"{TAG} Item {RUN}"
    period = {"from_date": VOUCHER_DATE, "to_date": VOUCHER_DATE}

    def voucher(voucher_type: str, narration: str, entries: list[tuple[str, str]]) -> str:
        """Voucher import karo; entries = (ledger, amount). Negative = debit (Tally convention)."""
        fields: dict[str, object] = {
            "NARRATION": narration,
            "ALLLEDGERENTRIES.LIST": [
                {
                    "LEDGERNAME": ledger,
                    "ISDEEMEDPOSITIVE": amount.startswith("-"),
                    "AMOUNT": amount,
                }
                for ledger, amount in entries
            ],
        }
        if voucher_type in {"Sales", "Receipt"}:
            fields["PARTYLEDGERNAME"] = customer
        result = erp.execute(
            "import_voucher", voucher_type=voucher_type, date=VOUCHER_DATE, fields=fields
        )
        print(f"{voucher_type} import:", result)
        return str(result["LASTVCHID"]).strip()

    # ---------- A. Connection + read ----------
    def connection() -> None:
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        check(status.healthy, "connection fail (Tally chalu hai? company khuli hai? port 9000?)")

    def read_all_entities() -> None:
        for entity in [
            "customers",
            "vendors",
            "products",
            "inventory",
            "sales_orders",
            "purchase_orders",
            "invoices",
            "payments",
            "financial_records",
        ]:
            rows = getattr(erp, entity).get_all(limit=2)
            print(f"{entity:18} {len(rows)} rows | {short(rows[0]) if rows else {}}")
        groups = [g.id for g in erp.entity("groups").get_all()]
        print("groups:", len(groups), groups[:8])
        check("Sundry Debtors" in groups, "default group 'Sundry Debtors' nahi mila")
        check("Sales Accounts" in groups, "default group 'Sales Accounts' nahi mila")

    # ---------- B. Masters create / alter ----------
    def customer_create_and_get() -> None:
        # Address Tally ke mailing details me jaata hai (APPLICABLEFROM ke bina chupchaap drop)
        expect(
            MappingError,
            lambda: erp.customers.create({"name": customer, "postal_code": "411001"}),
            "postal_code seedha likhna mana (read-only)",
        )
        created = erp.customers.create(
            {
                "name": customer,
                "email": "test@example.com",
                "phone": "9876543210",
                "provider_fields": {
                    "LEDMAILINGDETAILS.LIST": {
                        "APPLICABLEFROM": VOUCHER_DATE,
                        "ADDRESS.LIST": {"ADDRESS": ["12 MG Road", "Camp"]},
                        "PINCODE": "411001",
                        "STATE": "Maharashtra",
                        "COUNTRY": "India",
                    }
                },
            }
        )
        print("created:", created.id)
        got = erp.customers.get(customer)
        print("read back:", short(got))
        print("raw:", got.raw)
        check(got.id == customer, "naam se get nahi hua")
        check(got.raw.get("PARENT") in (None, "Sundry Debtors"), "galat group me bana")
        missing = [
            field
            for field, want in [
                ("email", "test@example.com"),
                ("phone", "9876543210"),
                ("region", "Maharashtra"),
                ("postal_code", "411001"),
                ("country", "India"),
            ]
            if getattr(got, field) != want
        ]
        check(not missing, f"ye fields wapas nahi aaye: {missing}")
        state["customer"] = customer

    def customer_alter() -> None:
        erp.customers.update(customer, {"phone": "9123456780", "email": "new@example.com"})
        got = erp.customers.get(customer)
        print("after alter:", got.phone, got.email)
        check(got.phone == "9123456780" and got.email == "new@example.com", "alter nahi hua")
        expect(
            UnsupportedOperationError,
            lambda: erp.customers.update(customer, {"name": f"{customer} renamed"}),
            "rename mana",
        )

    def customer_duplicate() -> None:
        # Same naam se dobara "Create": Tally ko mana karna chahiye, chupchaap overwrite nahi
        expect(
            ConflictError,
            lambda: erp.customers.create({"name": customer, "email": "overwrite@example.com"}),
            "duplicate create",
        )
        expect(
            ConflictError,
            lambda: erp.vendors.create({"name": customer.lower()}),
            "same naam doosre group me (case alag)",
        )
        email = erp.customers.get(customer).email
        print("email abhi bhi:", email)
        check(email == "new@example.com", f"duplicate ne data badal diya: {email}")
        expect(
            NotFoundError,
            lambda: erp.customers.update(f"{TAG} Ghost {RUN}", {"email": "g@example.com"}),
            "missing customer update",
        )

    def vendor_and_ledgers() -> None:
        erp.vendors.create({"name": vendor, "phone": "0201234567"})
        got = erp.vendors.get(vendor)
        print("vendor:", short(got))
        check(got.id == vendor, "vendor nahi mila")
        names = [v.id for v in erp.vendors.get_all(filters={"name__startswith": TAG})]
        check(vendor in names and customer not in names, "vendor/customer group alag nahi hue")
        ledgers = erp.entity("ledgers")
        ledgers.create({"NAME": sales_ledger, "PARENT": "Sales Accounts"})
        ledgers.create({"NAME": expense_ledger, "PARENT": "Indirect Expenses"})
        print("ledgers:", ledgers.get(sales_ledger).raw, ledgers.get(expense_ledger).raw)

    def bulk_create() -> None:
        result = erp.customers.bulk_create(
            [{"name": f"{TAG} Bulk A {RUN}"}, {"name": f"{TAG} Bulk B {RUN}"}]
        )
        ok = [str(i.record.id) for i in result.succeeded if i.record]
        print("bulk:", ok, "| failed:", [str(i.error) for i in result.failed])
        check(len(ok) == 2, "dono customer nahi bane")

    def product_and_stock() -> None:
        erp.entity("units").create({"NAME": unit, "ISSIMPLEUNIT": True, "DECIMALPLACES": "0"})
        erp.products.create(
            {
                "name": item,
                "unit": unit,
                "provider_fields": {
                    "OPENINGBALANCE": f"10 {unit}",
                    "OPENINGRATE": f"50/{unit}",
                    "OPENINGVALUE": "-500",
                },
            }
        )
        product = erp.products.get(item)
        stock = erp.inventory.get(item)
        print("product:", short(product))
        print("stock:", short(stock), "| raw closing:", stock.raw.get("CLOSINGBALANCE"))
        check(product.unit == unit, "unit nahi aaya")
        check(stock.quantity == 10, f"closing quantity 10 nahi, mila {stock.quantity}")

    # ---------- C. Vouchers ----------
    def sales_voucher() -> None:
        vid = voucher(
            "Sales", f"{TAG} sale {RUN}", [(customer, "-500.00"), (sales_ledger, "500.00")]
        )
        found = [i for i in erp.invoices.get_all(params=period) if i.id == vid]
        print("invoice:", [short(i) for i in found])
        check(found, f"invoice MASTERID {vid} sales list me nahi mila")
        check(found[0].customer_id == customer, "party galat")
        check(abs(found[0].total or 0) == Decimal("500"), f"amount galat: {found[0].total}")
        state["invoice"] = vid

    def receipt_voucher() -> None:
        vid = voucher(
            "Receipt", f"{TAG} receipt {RUN}", [(customer, "200.00"), ("Cash", "-200.00")]
        )
        found = [p for p in erp.payments.get_all(params=period) if p.id == vid]
        print("payment:", [short(p) for p in found])
        check(found, f"receipt MASTERID {vid} payments me nahi mila")
        check(abs(found[0].amount or 0) == Decimal("200"), f"amount galat: {found[0].amount}")

    def journal_voucher() -> None:
        vid = voucher(
            "Journal", f"{TAG} journal {RUN}", [(expense_ledger, "-75.00"), (customer, "75.00")]
        )
        found = [r for r in erp.financial_records.get_all(params=period) if r.id == vid]
        print("journal:", [short(r) for r in found])
        check(found, f"journal MASTERID {vid} financial_records me nahi mila")
        check(found[0].description == f"{TAG} journal {RUN}", "narration galat")
        # Voucher types alag rehne chahiye
        sales_ids = {i.id for i in erp.invoices.get_all(params=period)}
        check(vid not in sales_ids, "journal sales list me aa gaya (CHILDOF filter kaam nahi kiya)")

    def voucher_errors() -> None:
        expect(
            PayloadValidationError,
            lambda: voucher("Journal", "unbalanced", [(expense_ledger, "-10"), (customer, "5")]),
            "unbalanced voucher (library ne bhejne se pehle roka)",
        )
        expect(
            BusinessRuleError,
            lambda: voucher(
                "Journal", "bad ledger", [("NO SUCH LEDGER XYZ", "-10"), (customer, "10")]
            ),
            "galat ledger (Tally ka error HTTP 200 ke andar)",
        )

    # ---------- D. Query + errors ----------
    def queries() -> None:
        mine = erp.customers.get_all(filters={"name__startswith": TAG})
        print("startswith TAG:", len(mine), [c.id for c in mine][-4:])
        check(customer in [c.id for c in mine], "apna customer filter me nahi")
        check(all((c.name or "").startswith(TAG) for c in mine), "filter galat")
        page = erp.customers.list_page()
        print("one page:", len(page.items), "| next cursor:", page.next_cursor)
        check(page.next_cursor is None, "Tally me ek hi page hona chahiye")
        expect(UnsupportedOperationError, lambda: erp.customers.get_all(sort=["name"]), "sort")
        expect(
            PayloadValidationError,
            lambda: erp.invoices.get_all(params={"from_date": "2026-12-01"}),
            "galat date format",
        )

    def errors() -> None:
        expect(NotFoundError, lambda: erp.customers.get(f"{TAG} NOPE {RUN}"), "missing customer")
        expect(
            BusinessRuleError,
            lambda: erp.entity("ledgers").create({"NAME": f"{TAG} X {RUN}", "PARENT": "No Group"}),
            "galat parent group",
        )

    def wrong_company() -> None:
        # Galat company par library ko error dena chahiye, kisi aur company ka data nahi
        with ERPClient("tally", build_config("NO SUCH COMPANY XYZ")) as other:
            expect(ConfigurationError, other.customers.get_all, "galat company par list")
            status = other.test_connection()
            print("health:", status.healthy, status.detail)
            check(not status.healthy, "galat company par bhi healthy")

    # ---------- E. Async ----------
    def async_and_sync() -> None:
        async def main() -> None:
            async with ERPClient.create_async("tally", config) as aerp:
                a, b, c = await asyncio.gather(
                    aerp.customers.get_all(),
                    aerp.vendors.get_all(),
                    aerp.products.get_all(),
                )
                print("parallel:", len(a), len(b), len(c))
                store = InMemorySyncState()
                await store.save("customers", datetime.now(UTC) - timedelta(minutes=10))

                async def handler(record: object) -> None:
                    pass

                try:
                    await IncrementalSync(aerp.customers, store).run(handler)
                except UnsupportedOperationError as exc:
                    print("sahi: incremental sync mana (modified field nahi) ->", str(exc)[:120])
                else:
                    raise AssertionError("Tally par incremental sync chal gaya")

        asyncio.run(main())

    for name, test in [
        ("A1 connection", connection),
        ("A2 read all entities + groups", read_all_entities),
        ("B1 customer create + get (all fields)", customer_create_and_get),
        ("B2 customer alter + rename refused", customer_alter),
        ("B3 duplicate create + missing update refused", customer_duplicate),
        ("B4 vendor + ledgers", vendor_and_ledgers),
        ("B5 bulk create", bulk_create),
        ("B6 unit + product + opening stock", product_and_stock),
        ("C1 sales voucher -> invoices", sales_voucher),
        ("C2 receipt voucher -> payments", receipt_voucher),
        ("C3 journal voucher -> financial_records", journal_voucher),
        ("C4 voucher errors", voucher_errors),
        ("D1 filters, paging, sort refused", queries),
        ("D2 errors", errors),
        ("D3 wrong company refused", wrong_company),
        ("E1 async + incremental sync refused", async_and_sync),
    ]:
        run(name, test)
        if name.startswith("A1") and RESULTS[-1][1] == "FAIL":
            print("\nConnection hi nahi bana, baaki tests skip. Guide ka Step 3 dekho.")
            return


def main() -> int:
    """Tests chalao aur summary do."""
    config = build_config()
    print("company:", COMPANY, "| voucher date:", VOUCHER_DATE, "| run:", RUN)
    with ERPClient("tally", config) as erp:
        tests(erp, config)
    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:44} {detail}")
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
