"""Round 2: baaki entities, query features, async, incremental sync aur error cases.

Pehle ``s4hana_sandbox_test.py`` pass hona chahiye. Chalane ka tareeka wahi hai:
    $env:SAP_API_KEY = "<key>"
    python apptesting/sap_provider/s4hana_sandbox_test_2.py

Har test alag chalta hai; ek fail ho to baaki chalte rehte hain. End me PASS/FAIL summary.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from s4hana_sandbox_test import build_config

from py_erp_bridge import AsyncERPClient, ERPClient, Filter, FilterOp
from py_erp_bridge.core.sync import IncrementalSync, InMemorySyncState
from py_erp_bridge.exceptions import MappingError, UniversalERPError, UnsupportedOperationError

RESULTS: list[tuple[str, str, str]] = []


def check(condition: bool, message: str) -> None:
    """Assert jaisa, par saaf message ke saath."""
    if not condition:
        raise AssertionError(message)


def run(name: str, test: Callable[[], None]) -> None:
    """Ek test chalao aur result yaad rakho."""
    print(f"\n=== {name} ===")
    start = time.perf_counter()
    try:
        test()
    except Exception as exc:  # har failure report karni hai
        RESULTS.append((name, "FAIL", f"{type(exc).__name__}: {exc}"))
        print("FAIL:", type(exc).__name__, exc)
        if os.environ.get("VERBOSE") == "1":
            traceback.print_exc()
    else:
        RESULTS.append((name, "PASS", f"{time.perf_counter() - start:.1f}s"))


def tests(erp: ERPClient, config: dict[str, object]) -> None:
    """Saare tests."""

    # ---------- A. Baaki entities ----------
    def invoices() -> None:
        rows = erp.invoices.get_all(limit=3)
        for inv in rows:
            print(
                inv.number, inv.customer_id, inv.invoice_date, inv.total, inv.currency, inv.status
            )
        check(len(rows) > 0, "koi invoice nahi mila")

    def purchase_orders() -> None:
        rows = erp.purchase_orders.get_all(limit=3)
        for po in rows:
            print(po.number, po.vendor_id, po.order_date, po.currency, "| items:", len(po.items))
            for item in po.items[:2]:
                print("    ", item.line_number, item.product_id, item.quantity, item.unit_price)
        check(len(rows) > 0, "koi purchase order nahi mila")
        # Sandbox ke pehle POs me items khaali hain; 4500000011 me items hain.
        po = erp.purchase_orders.get("4500000011")
        print(
            po.number,
            "| items:",
            [(i.line_number, i.product_id, str(i.quantity)) for i in po.items],
        )
        check(len(po.items) > 0, "PO 4500000011 ke items nahi aaye")

    def inventory() -> None:
        rows = erp.inventory.get_all(limit=3)
        for stock in rows:
            print(stock.product_id, stock.location_id, stock.quantity, stock.unit)
        check(len(rows) > 0, "koi stock record nahi mila")

    def financial_records() -> None:
        # Analytical query: CompanyCode + year filter zaroori (bina filter sandbox 500 deta hai).
        rows = erp.financial_records.get_all(
            filters={"CompanyCode": "1010", "LedgerFiscalYear": "2024"}, limit=3
        )
        for rec in rows:
            print(
                rec.account_id, rec.amount, rec.currency, "| period:", rec.raw.get("FiscalPeriod")
            )
        check(len(rows) > 0, "koi journal entry item nahi mila")

    # ---------- B. Query features ----------
    def sort_desc() -> None:
        rows = erp.sales_orders.get_all(sort=["-order_date"], limit=5)
        dates = [o.order_date for o in rows]
        print("order dates:", dates)
        known = [d for d in dates if d is not None]
        check(known == sorted(known, reverse=True), "dates descending nahi hain")

    def select_fields() -> None:
        rows = erp.customers.get_all(select=["name"], limit=3)
        for c in rows:
            print(c.id, c.name, "| raw keys:", sorted(k for k in c.raw if not k.startswith("__")))
        check(all(c.name for c in rows), "name khaali aaya")

    def filter_eq() -> None:
        rows = erp.sales_orders.get_all(filters={"customer_id": "17100001"}, limit=5)
        print("orders of 17100001:", [o.number for o in rows])
        check(all(o.customer_id == "17100001" for o in rows), "doosre customer ka order aaya")

    def filter_gt() -> None:
        rows = erp.sales_orders.get_all(filters={"total__gt": 100}, limit=5)
        print("totals > 100:", [str(o.total) for o in rows])
        check(all(o.total is not None and o.total > 100 for o in rows), "total <= 100 aaya")

    def filter_in() -> None:
        rows = erp.customers.get_all(filters={"id": ["202", "203"]}, limit=5)
        print("ids:", [c.id for c in rows])
        check({c.id for c in rows} <= {"202", "203"}, "list ke bahar ka id aaya")

    def filter_startswith() -> None:
        flt = [Filter(field="name", op=FilterOp.STARTSWITH, value="In")]
        rows = erp.customers.get_all(filters=flt, limit=5)
        print("names:", [c.name for c in rows])
        check(all((c.name or "").startswith("In") for c in rows), "'In' se shuru nahi hota")

    def filter_quote_escaping() -> None:
        # Single quote OData me escape hona chahiye; SAP error nahi dena chahiye.
        rows = erp.customers.get_all(filters={"name__contains": "O'Brien"}, limit=3)
        print("O'Brien results:", [c.name for c in rows])

    def unmapped_field_refused() -> None:
        # 'email' customers me mapped nahi hai: library ko chupchaap ignore nahi karna chahiye.
        try:
            erp.customers.get_all(filters={"email": "x@example.com"}, limit=1)
        except (UnsupportedOperationError, MappingError) as exc:
            print("sahi: library ne mana kar diya ->", type(exc).__name__, exc)
            return
        raise AssertionError("unmapped filter chupchaap chal gaya")

    def date_filter() -> None:
        since = datetime(2020, 1, 1, tzinfo=UTC)
        rows = erp.products.get_all(
            filters={"modified_at__ge": since}, sort=["modified_at"], limit=3
        )
        for p in rows:
            print(p.sku, p.modified_at)
        check(all(p.modified_at is None or p.modified_at >= since for p in rows), "purana record")

    def cursor_paging() -> None:
        seen: list[str | None] = []
        page = erp.customers.list_page(page_size=2)
        for _ in range(3):
            seen += [c.id for c in page.items]
            print("page:", [c.id for c in page.items], "next:", page.next_cursor)
            if not page.next_cursor:
                break
            page = erp.customers.list_page(page_size=2, cursor=page.next_cursor)
        check(len(seen) == len(set(seen)), f"pages me duplicate: {seen}")

    def native_params() -> None:
        page = erp.customers.list_page(page_size=2, params={"$inlinecount": "allpages"})
        print("items:", len(page.items), "| total (SAP count):", page.total)

    # ---------- C. Async + incremental sync ----------
    async def async_main() -> None:
        async with ERPClient.create_async("sap_s4hana", config) as aerp:
            await parallel(aerp)
            await sync(aerp)

    async def parallel(aerp: AsyncERPClient) -> None:
        start = time.perf_counter()
        customers, vendors, products = await asyncio.gather(
            aerp.customers.get_all(limit=5),
            aerp.vendors.get_all(limit=5),
            aerp.products.get_all(limit=5),
        )
        print(
            f"async parallel: {len(customers)} customers, {len(vendors)} vendors, "
            f"{len(products)} products in {time.perf_counter() - start:.1f}s"
        )

    async def sync(aerp: AsyncERPClient) -> None:
        state = InMemorySyncState()
        # Pehle se watermark rakho taaki poora product master na padhna pade.
        await state.save("products", datetime.now(UTC) - timedelta(days=365 * 3))
        received: list[str | None] = []

        async def handler(product: object) -> None:
            received.append(getattr(product, "sku", None))
            if len(received) >= 10:
                raise StopAsyncIteration  # demo ke liye 10 par ruk jao

        try:
            report = await IncrementalSync(aerp.products, state).run(handler)
            print("sync report:", report)
        except StopAsyncIteration:
            print("sync: 10 records mile (demo limit), skus:", received)

    def async_and_sync() -> None:
        asyncio.run(async_main())

    # ---------- D. Write (sandbox me fail hona expected) ----------
    def write_rejected() -> None:
        try:
            created = erp.products.create({"sku": "PYERP-TEST-1", "unit": "PC"})
        except UniversalERPError as exc:
            print("expected: sandbox ne write reject kiya ->", type(exc).__name__, exc)
            return
        print("NOTE: sandbox ne product create kar diya:", created.id)

    for name, test in [
        ("A1 invoices", invoices),
        ("A2 purchase_orders (+ items)", purchase_orders),
        ("A3 inventory", inventory),
        ("A4 financial_records", financial_records),
        ("B1 sort descending", sort_desc),
        ("B2 select fields", select_fields),
        ("B3 filter eq", filter_eq),
        ("B4 filter gt (number)", filter_gt),
        ("B5 filter in (list)", filter_in),
        ("B6 filter startswith", filter_startswith),
        ("B7 quote escaping", filter_quote_escaping),
        ("B8 unmapped field refused", unmapped_field_refused),
        ("B9 date filter + sort", date_filter),
        ("B10 cursor paging", cursor_paging),
        ("B11 native params", native_params),
        ("C1 async parallel + incremental sync", async_and_sync),
        ("D1 write in read-only sandbox", write_rejected),
    ]:
        run(name, test)


def main() -> int:
    """Tests chalao aur summary do."""
    api_key = os.environ.get("SAP_API_KEY")
    if not api_key:
        print("SAP_API_KEY set nahi hai.")
        return 1
    config = build_config(api_key)
    with ERPClient("sap_s4hana", config) as erp:
        tests(erp, config)

    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:40} {detail}")
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
