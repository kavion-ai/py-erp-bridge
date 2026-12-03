"""py-erp-bridge ko local Odoo 19 (Docker) par test karo: read + create/update/delete.

Chalane se pehle (guide: ODOO_TESTING_GUIDE.md):
    PowerShell:  $env:ODOO_API_KEY = "<Odoo se mili API key>"
    python apptesting/odoo/odoo_test.py

Optional: ODOO_URL (default http://localhost:8069), ODOO_DB (default odoo_test).
Script jo records banati hai unke naam "PYERP-TEST" se shuru hote hain, aur end me unhe
delete kar deti hai. Sirf apne local test Odoo par chalao, kabhi production par nahi.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from py_erp_bridge import ERPClient, FileUpload, IncrementalSync, InMemorySyncState
from py_erp_bridge.exceptions import NotFoundError, UniversalERPError

TAG = "PYERP-TEST"
RESULTS: list[tuple[str, str, str]] = []
CLEANUP: list[tuple[str, str]] = []  # (entity, id) jo end me delete karne hain


def build_config(api_key: str) -> dict[str, object]:
    """Local Odoo ke liye config."""
    return {
        "base_url": os.environ.get("ODOO_URL", "http://localhost:8069"),
        "database": os.environ.get("ODOO_DB", "odoo_test"),
        "auth": {"type": "bearer", "token": api_key},
        "retry": {"max_attempts": 2, "base_delay": 0.5, "max_delay": 2},
    }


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
    state: dict[str, str] = {}

    # ---------- A. Connection + read ----------
    def connection() -> None:
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        check(status.healthy, "connection fail")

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
            "employees",
            "financial_records",
        ]:
            rows = getattr(erp, entity).get_all(limit=2)  # built-in mapping ke saath
            sample = (
                rows[0].model_dump(exclude={"raw", "provider", "provider_fields"}) if rows else {}
            )
            short = {k: v for k, v in sample.items() if v not in (None, [], {})}
            print(f"{entity:18} {len(rows)} rows | {short}")

    def read_details() -> None:
        order = erp.sales_orders.get_all(limit=1)[0]
        print("order:", order.number, "customer:", order.customer_id, order.total, order.currency)
        print("order_line ids (raw):", order.raw.get("order_line"))
        customer = erp.customers.get(str(order.customer_id))
        print("customer:", customer.name, customer.email, customer.city, customer.country)
        check(customer.id == str(order.customer_id), "customer id match nahi hua")

    # ---------- B. Query ----------
    def queries() -> None:
        names = [c.name for c in erp.customers.get_all(sort=["-name"], limit=3)]
        print("sort -name:", names)
        check(names == sorted(names, reverse=True), "sort galat")
        found = erp.customers.get_all(filters={"name__contains": "acme"}, limit=3)
        print("contains acme:", [c.name for c in found])
        check(all("acme" in (c.name or "").lower() for c in found), "contains galat")
        starts = erp.customers.get_all(filters={"name__startswith": "A"}, limit=3)
        print("startswith A:", [c.name for c in starts])
        big = erp.sales_orders.get_all(filters={"total__gt": 1000}, limit=3)
        print("orders > 1000:", [(o.number, o.total) for o in big])
        check(all(o.total is not None and o.total > 1000 for o in big), "total filter galat")
        page = erp.products.list_page(page_size=2)
        page2 = erp.products.list_page(page_size=2, cursor=page.next_cursor)
        print("paging:", [p.name for p in page.items], "->", [p.name for p in page2.items])

    # ---------- C. Create / update / delete ----------
    def customer_crud() -> None:
        created = erp.customers.create(
            {"name": f"{TAG} Customer", "email": "test@example.com", "city": "Pune"}
        )
        check(created.id is not None, "id nahi mila")
        CLEANUP.append(("customers", str(created.id)))
        print("created customer id:", created.id)
        erp.customers.update(str(created.id), {"phone": "+91 99999 00000", "city": "Mumbai"})
        again = erp.customers.get(str(created.id))
        print("after update:", again.name, again.phone, again.city)
        check(again.city == "Mumbai" and again.phone == "+91 99999 00000", "update nahi hua")
        state["customer"] = str(created.id)

    def sales_order_with_lines() -> None:
        product = erp.products.get_all(limit=1)[0]
        order = erp.sales_orders.create(
            {
                "customer_id": state["customer"],
                "items": [{"product_id": product.id, "quantity": 2, "unit_price": 150}],
            }
        )
        CLEANUP.append(("sales_orders", str(order.id)))
        fresh = erp.sales_orders.get(str(order.id))
        print(
            "order:", fresh.number, fresh.status, fresh.total, "lines:", fresh.raw.get("order_line")
        )
        check(fresh.total is not None and float(fresh.total) > 0, "total 0 hai")
        # Odoo-specific method: order confirm karo
        erp.execute(
            "call",
            model="sale.order",
            method="action_confirm",
            params={"ids": [int(fresh.id or 0)]},
        )
        print("after action_confirm:", erp.sales_orders.get(str(order.id)).status)
        # Confirmed order delete nahi hota; cancel karke delete karenge (cleanup me)
        state["order"] = str(order.id)

    def invoice_draft_and_post() -> None:
        product = erp.products.get_all(limit=1)[0]
        inv = erp.invoices.create(
            {
                "customer_id": state["customer"],
                "items": [{"product_id": product.id, "quantity": 1, "unit_price": 99}],
            }
        )
        CLEANUP.append(("invoices", str(inv.id)))
        erp.execute(
            "call", model="account.move", method="action_post", params={"ids": [int(inv.id or 0)]}
        )
        posted = erp.invoices.get(str(inv.id))
        print("invoice:", posted.number, posted.status, posted.total, "balance:", posted.balance)
        check(posted.status == "posted", "invoice post nahi hua")

    def bulk_create() -> None:
        result = erp.products.bulk_create(
            [
                {"name": f"{TAG} Product A", "sku": f"{TAG}-A"},
                {"name": f"{TAG} Product B", "sku": f"{TAG}-B"},
            ]
        )
        ids = [str(i.record.id) for i in result.succeeded if i.record]
        CLEANUP.extend(("products", i) for i in ids)
        print("bulk created:", ids, "| failed:", [str(i.error) for i in result.failed])
        check(len(ids) == 2, "dono product nahi bane")

    def file_upload() -> None:
        attachment = erp.upload_file(
            FileUpload(
                filename="pyerp-test.txt",
                content=b"hello from py-erp-bridge",
                content_type="text/plain",
                entity="customers",
                record_id=state["customer"],
            )
        )
        print("attachment:", attachment)
        state["attachment"] = str(attachment["id"])

    # ---------- D. Errors ----------
    def errors() -> None:
        try:
            erp.customers.get("999999999")
        except NotFoundError:
            print("sahi: NotFoundError")
        else:
            raise AssertionError("NotFoundError nahi aaya")
        try:
            erp.customers.create({"name": f"{TAG} bad", "provider_fields": {"no_such_field": 1}})
        except UniversalERPError as exc:
            print("sahi: galat field reject ->", type(exc).__name__, str(exc)[:120])
        else:
            raise AssertionError("galat field chupchaap chal gaya")

    # ---------- E. Async + incremental sync ----------
    def async_sync() -> None:
        async def main() -> None:
            async with ERPClient.create_async("odoo", config) as aerp:
                a, b, c = await asyncio.gather(
                    aerp.customers.get_all(limit=5),
                    aerp.products.get_all(limit=5),
                    aerp.invoices.get_all(limit=5),
                )
                print("parallel:", len(a), len(b), len(c))
                store = InMemorySyncState()
                await store.save("customers", datetime.now(UTC) - timedelta(minutes=10))
                seen: list[str | None] = []

                async def handler(record: object) -> None:
                    seen.append(getattr(record, "name", None))

                report = await IncrementalSync(aerp.customers, store).run(handler)
                print("sync (last 10+5 min):", report.processed, "records", seen[:5])
                check(any(TAG in (n or "") for n in seen), "naya customer sync me nahi aaya")

        asyncio.run(main())

    # ---------- F. Cleanup ----------
    def cleanup() -> None:
        if "attachment" in state:
            erp.execute(
                "call",
                model="ir.attachment",
                method="unlink",
                params={"ids": [int(state["attachment"])]},
            )
        for entity, record_id in reversed(CLEANUP):
            model = {"sales_orders": "sale.order", "invoices": "account.move"}.get(entity)
            if model == "sale.order":
                erp.execute(
                    "call", model=model, method="action_cancel", params={"ids": [int(record_id)]}
                )
            if model == "account.move":
                erp.execute(
                    "call", model=model, method="button_draft", params={"ids": [int(record_id)]}
                )
            try:
                getattr(erp, entity).delete(record_id)
                print("deleted", entity, record_id)
            except UniversalERPError as exc:
                print(
                    "delete nahi hua", entity, record_id, "->", type(exc).__name__, str(exc)[:120]
                )
                raise
        try:
            erp.customers.get(state["customer"])
        except NotFoundError:
            print("sahi: customer delete ho gaya")

    for name, test in [
        ("A1 connection", connection),
        ("A2 read all 10 entities", read_all_entities),
        ("A3 get by id + relations", read_details),
        ("B1 sort, filters, paging", queries),
        ("C1 customer create/update", customer_crud),
        ("C2 sales order + lines + confirm", sales_order_with_lines),
        ("C3 invoice create + post", invoice_draft_and_post),
        ("C4 bulk create (1 transaction)", bulk_create),
        ("C5 file upload (attachment)", file_upload),
        ("D1 errors", errors),
        ("E1 async + incremental sync", async_sync),
        ("F1 cleanup (delete)", cleanup),
    ]:
        run(name, test)


def main() -> int:
    """Tests chalao aur summary do."""
    api_key = os.environ.get("ODOO_API_KEY")
    if not api_key:
        print("ODOO_API_KEY set nahi hai. Guide ka Step 3 dekho.")
        return 1
    config = build_config(api_key)
    with ERPClient("odoo", config) as erp:
        tests(erp, config)
    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:36} {detail}")
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
