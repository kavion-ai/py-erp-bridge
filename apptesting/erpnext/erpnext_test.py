"""py-erp-bridge ko local ERPNext v16 (Docker) par test karo: read + create/submit/cancel/delete.

Chalane se pehle (guide: ERPNEXT_TESTING_GUIDE.md):
    PowerShell:  $env:ERPNEXT_API_KEY = "<api_key>:<api_secret>"
    python apptesting/erpnext/erpnext_test.py

Optional: ERPNEXT_URL (default http://localhost:8080), ERPNEXT_COMPANY (default "PyERP Test Co").
v16 me demo data nahi hota, isliye script khud master data aur transactions banati hai. Naam
"PYERP-TEST" se shuru hote hain; end me script unhe cancel + delete karti hai. Sirf apne local
test ERPNext par chalao, kabhi production par nahi.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import traceback
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

from pydantic import SecretStr

from py_erp_bridge import (
    ERPClient,
    FileUpload,
    IncrementalSync,
    InMemorySyncState,
    WebhookRegistration,
)
from py_erp_bridge.exceptions import NotFoundError, UniversalERPError, UnsupportedOperationError
from py_erp_bridge.webhooks.verification import frappe_verifier

TAG = "PYERP-TEST"
RUN = datetime.now().strftime("%H%M%S")  # har run ke naam alag, taaki dobara chala sako
RESULTS: list[tuple[str, str, str]] = []
CLEANUP: list[tuple[str, str]] = []  # (entity, name) jo end me cancel/delete karne hain
SUBMITTABLE = {"sales_orders", "purchase_orders", "invoices", "payments", "stock_entries"}
COMPANY = os.environ.get("ERPNEXT_COMPANY", "PyERP Test Co")
WEBHOOK_PORT = 8765
WEBHOOK_SECRET = "pyerp-secret"
RECEIVED: list[tuple[dict[str, str], bytes]] = []


def build_config(api_key: str) -> dict[str, object]:
    """Local ERPNext ke liye config."""
    return {
        "base_url": os.environ.get("ERPNEXT_URL", "http://localhost:8080"),
        "auth": {"type": "api_key", "prefix": "token ", "key": api_key},
        # Site ka time zone (System Settings); incremental sync ke liye zaroori
        "time_zone": os.environ.get("ERPNEXT_TIME_ZONE", "Asia/Kolkata"),
        "retry": {"max_attempts": 2, "base_delay": 0.5, "max_delay": 2},
        "custom_entities": {
            "stock_entries": {"path": "Stock Entry", "key_fields": ["name"]},
            "webhooks": {"path": "Webhook", "key_fields": ["name"]},
        },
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
        RESULTS.append((name, "FAIL", f"{type(exc).__name__}: {str(exc)[:200]}"))
        print("FAIL:", type(exc).__name__, str(exc)[:500])
        if os.environ.get("VERBOSE") == "1":
            traceback.print_exc()
    else:
        RESULTS.append((name, "PASS", f"{time.perf_counter() - start:.1f}s"))


class _Hook(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        RECEIVED.append((dict(self.headers.items()), body))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args: object) -> None:
        pass


def tests(erp: ERPClient, config: dict[str, object]) -> None:
    """Saare tests."""
    state: dict[str, str] = {}
    today = date.today()

    def submit(entity: str, name: str) -> None:
        erp.execute("submit", entity=entity, key=name)

    # ---------- A. Connection ----------
    def connection() -> None:
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        check(status.healthy, "connection fail")
        print(
            "logged user:",
            erp.execute("call_method", method="frappe.auth.get_logged_user", read_only=True),
        )

    # ---------- B. Master data create (canonical fields) ----------
    def masters() -> None:
        customer = erp.customers.create(
            {
                "name": f"{TAG} Customer {RUN}",
                "email": "test@example.com",
                "phone": "+91 98765 43210",
                "tax_id": "27AAAAA0000A1Z5",
            }
        )
        print(
            "customer:", customer.id, customer.name, customer.email, customer.phone, customer.tax_id
        )
        check(
            customer.email == "test@example.com" and customer.phone == "+91 98765 43210",
            "create par email/phone (primary contact) nahi bana",
        )
        CLEANUP.append(("customers", str(customer.id)))
        state["customer"] = str(customer.id)

        vendor = erp.vendors.create({"name": f"{TAG} Vendor {RUN}", "country": "India"})
        print("vendor:", vendor.id, vendor.name, vendor.country)
        CLEANUP.append(("vendors", str(vendor.id)))
        state["vendor"] = str(vendor.id)

        product = erp.products.create(
            {
                "sku": f"{TAG}-ITEM-{RUN}",
                "name": f"{TAG} Item {RUN}",
                "unit": "Nos",
                "category": "Products",
                "price": 150,
            }
        )
        print("product:", product.id, product.sku, product.name, product.unit, product.price)
        check(product.id == f"{TAG}-ITEM-{RUN}", "item_code id nahi bana")
        CLEANUP.append(("products", str(product.id)))
        state["item"] = str(product.id)

        employee = erp.employees.create(
            {
                "first_name": "Pyerp",
                "last_name": f"Test{RUN}",
                "email": f"pyerp{RUN}@example.com",
                "provider_fields": {
                    "gender": "Male",
                    "date_of_birth": "1990-01-01",
                    "date_of_joining": today.isoformat(),
                    "company": COMPANY,
                },
            }
        )
        print("employee:", employee.id, employee.name, employee.email)
        check(employee.name == f"Pyerp Test{RUN}", "employee_name nahi bana")
        CLEANUP.append(("employees", str(employee.id)))

    def update_and_get() -> None:
        erp.customers.update(state["customer"], {"tax_id": "TAX-2"})
        again = erp.customers.get(state["customer"])
        print("after update:", again.name, again.phone, again.tax_id, again.modified_at)
        check(again.tax_id == "TAX-2", "update nahi hua")
        try:
            erp.customers.update(state["customer"], {"phone": "+91 99999 00000"})
        except UnsupportedOperationError as exc:
            print("sahi: phone update mana (contact se aata hai) ->", exc)
        else:
            raise AssertionError("phone update chupchaap ignore hua")

    # ---------- C. Stock (custom entity) -> Bin ----------
    def stock_and_inventory() -> None:
        stock = erp.entity("stock_entries")
        entry = stock.create(  # custom entity: ERPNext ke native fields seedhe
            {
                "stock_entry_type": "Material Receipt",
                "company": COMPANY,
                "items": [
                    {
                        "item_code": state["item"],
                        "qty": 10,
                        "t_warehouse": f"Stores - {state['abbr']}",
                        "basic_rate": 100,
                    }
                ],
            }
        )
        print("stock entry:", entry.id)
        CLEANUP.append(("stock_entries", str(entry.id)))
        submit("stock_entries", str(entry.id))
        bins = erp.inventory.get_all(filters={"product_id": state["item"]})
        print("bins:", [(b.product_id, b.location_id, b.quantity, b.unit) for b in bins])
        check(len(bins) == 1 and bins[0].quantity == 10, "Bin me 10 qty nahi")

    # ---------- D. Transactions ----------
    def sales_order() -> None:
        order = erp.sales_orders.create(
            {
                "customer_id": state["customer"],
                "order_date": today,
                "items": [
                    {
                        "product_id": state["item"],
                        "quantity": 2,
                        "unit_price": 150,
                        "provider_fields": {
                            "delivery_date": (today + timedelta(days=7)).isoformat()
                        },
                    }
                ],
            }
        )
        CLEANUP.append(("sales_orders", str(order.id)))
        submit("sales_orders", str(order.id))
        fresh = erp.sales_orders.get(str(order.id))
        print("order:", fresh.number, fresh.status, fresh.total, fresh.currency, fresh.order_date)
        for line in fresh.items:
            print(
                "  line:",
                line.line_number,
                line.product_id,
                line.quantity,
                line.unit,
                line.unit_price,
                line.amount,
            )
        check(fresh.total == 300 and len(fresh.items) == 1, "order total/lines galat")
        check(fresh.items[0].line_number == "1" and fresh.items[0].amount == 300, "line galat")
        listed = erp.sales_orders.get_all(filters={"number": str(order.id)})
        print("list (no items):", [(o.number, len(o.items)) for o in listed])

    def purchase_order() -> None:
        order = erp.purchase_orders.create(
            {
                "vendor_id": state["vendor"],
                "order_date": today,
                "items": [
                    {
                        "product_id": state["item"],
                        "quantity": 5,
                        "unit_price": 90,
                        "provider_fields": {
                            "schedule_date": (today + timedelta(days=7)).isoformat()
                        },
                    }
                ],
            }
        )
        CLEANUP.append(("purchase_orders", str(order.id)))
        fresh = erp.purchase_orders.get(str(order.id))
        print("PO (draft):", fresh.number, fresh.status, fresh.total, len(fresh.items))
        check(fresh.total == 450, "PO total galat")

    def invoice_and_payment() -> None:
        inv = erp.invoices.create(
            {
                "customer_id": state["customer"],
                "invoice_date": today,
                "due_date": today + timedelta(days=30),
                "items": [{"product_id": state["item"], "quantity": 1, "unit_price": 99}],
            }
        )
        CLEANUP.append(("invoices", str(inv.id)))
        submit("invoices", str(inv.id))
        posted = erp.invoices.get(str(inv.id))
        print(
            "invoice:",
            posted.number,
            posted.status,
            posted.total,
            "balance:",
            posted.balance,
            posted.invoice_date,
            posted.due_date,
        )
        check(posted.total == 99 and posted.balance == 99, "invoice total/balance galat")
        state["invoice"] = str(inv.id)

        abbr = state["abbr"]
        payment = erp.payments.create(
            {
                "party_id": state["customer"],
                "payment_date": today,
                "amount": 99,
                "method": "Cash",
                "reference": f"REF-{RUN}",
                "provider_fields": {
                    "payment_type": "Receive",
                    "party_type": "Customer",
                    "company": COMPANY,
                    "paid_from": f"Debtors - {abbr}",
                    "paid_to": f"Cash - {abbr}",
                    "received_amount": 99,
                    "reference_date": today.isoformat(),
                    "references": [
                        {
                            "reference_doctype": "Sales Invoice",
                            "reference_name": state["invoice"],
                            "allocated_amount": 99,
                        }
                    ],
                },
            }
        )
        CLEANUP.append(("payments", str(payment.id)))
        submit("payments", str(payment.id))
        paid = erp.payments.get(str(payment.id))
        print(
            "payment:",
            paid.number,
            paid.party_id,
            paid.amount,
            paid.currency,
            paid.method,
            paid.reference,
        )
        after = erp.invoices.get(state["invoice"])
        print("invoice after payment:", after.status, "balance:", after.balance)
        check(after.balance == 0, "invoice paid nahi hua")

    def gl_entries() -> None:
        rows = erp.financial_records.get_all(filters={"number": state["invoice"]})
        for r in rows:
            print("  GL:", r.number, r.account_id, r.debit, r.credit, r.currency, r.posting_date)
        check(len(rows) >= 2, "invoice ke GL entries nahi mile")
        check(
            sum(r.debit or 0 for r in rows) == sum(r.credit or 0 for r in rows), "debit != credit"
        )

    # ---------- E. Read all + query ----------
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
            rows = getattr(erp, entity).get_all(limit=2)
            sample = (
                rows[0].model_dump(exclude={"raw", "provider", "provider_fields"}) if rows else {}
            )
            short = {k: v for k, v in sample.items() if v not in (None, [], {})}
            print(f"{entity:18} {len(rows)} rows | {short}")
            check(len(rows) > 0, f"{entity} khali")

    def queries() -> None:
        names = [c.name for c in erp.customers.get_all(sort=["-name"], limit=5)]
        print("sort -name:", names)
        check(names == sorted(names, reverse=True), "sort galat")
        found = erp.customers.get_all(filters={"name__contains": "Customer"}, limit=5)
        print("contains:", [c.name for c in found])
        check(
            len(found) > 0 and all("customer" in (c.name or "").lower() for c in found), "contains"
        )
        starts = erp.products.get_all(filters={"sku__startswith": TAG}, limit=5)
        print("startswith:", [p.sku for p in starts])
        check(len(starts) > 0 and all((p.sku or "").startswith(TAG) for p in starts), "startswith")
        big = erp.sales_orders.get_all(filters={"total__gt": 100}, limit=5)
        print("orders > 100:", [(o.number, o.total) for o in big])
        check(all((o.total or 0) > 100 for o in big), "total filter galat")
        some = erp.invoices.get_all(filters={"status__in": ["Paid", "Unpaid"]}, limit=5)
        print("status in:", [(i.number, i.status) for i in some])
        dated = erp.invoices.get_all(filters={"invoice_date__ge": date.today()}, limit=5)
        print("invoice_date >= today:", [i.number for i in dated])
        check(len(dated) > 0, "date filter")
        sel = erp.customers.get_all(select=["name", "email"], limit=2)
        print("select raw keys:", [sorted(c.raw) for c in sel])
        try:
            erp.customers.get_all(filters={"name__contains": "50%"})
        except UniversalERPError as exc:
            print("sahi: '%' wildcard reject ->", type(exc).__name__)
        else:
            raise AssertionError("'%' chupchaap chala")
        quoted = erp.customers.get_all(filters={"name": 'O\'Brien "x"'})
        print("quote escaping ok, rows:", len(quoted))
        page = erp.financial_records.list_page(page_size=1)
        page2 = erp.financial_records.list_page(page_size=1, cursor=page.next_cursor)
        print("paging:", [p.id for p in page.items], "->", [p.id for p in page2.items])
        check(page.items[0].id != page2.items[0].id, "paging repeat")

    # ---------- F. Files, webhooks, errors ----------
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
        print(
            "file:",
            {
                k: attachment.get(k)
                for k in (
                    "name",
                    "file_url",
                    "is_private",
                    "attached_to_doctype",
                    "attached_to_name",
                )
            },
        )
        check(attachment.get("attached_to_name") == state["customer"], "attach nahi hua")
        state["file"] = str(attachment["name"])

    def webhook() -> None:
        # ERPNext Docker container se reach karne ke liye saare interfaces par sunna zaroori hai
        server = HTTPServer(("0.0.0.0", WEBHOOK_PORT), _Hook)  # noqa: S104
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            hook = erp.register_webhook(
                WebhookRegistration(
                    url=f"http://host.docker.internal:{WEBHOOK_PORT}/hook",
                    entity="customers",
                    event="on_update",
                    secret=WEBHOOK_SECRET,
                )
            )
            print(
                "webhook:",
                hook.get("name"),
                hook.get("webhook_doctype"),
                hook.get("webhook_docevent"),
            )
            state["webhook"] = str(hook["name"])
            erp.customers.update(state["customer"], {"tax_id": "TAX-3"})
            deadline = time.time() + 30
            while not RECEIVED and time.time() < deadline:
                time.sleep(0.5)
            check(bool(RECEIVED), "webhook nahi aaya (30s)")
            headers, body = RECEIVED[0]
            print(
                "received:",
                len(body),
                "bytes, signature header:",
                "X-Frappe-Webhook-Signature" in headers,
            )
            frappe_verifier(SecretStr(WEBHOOK_SECRET)).verify(headers, body)
            print("sahi: signature verify hua; doc name:", json.loads(body).get("name"))
            expected = base64.b64encode(
                hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).digest()
            ).decode()
            check(headers.get("X-Frappe-Webhook-Signature") == expected, "signature mismatch")
        finally:
            server.shutdown()

    def errors() -> None:
        try:
            erp.customers.get("no-such-customer-xyz")
        except NotFoundError:
            print("sahi: NotFoundError")
        else:
            raise AssertionError("NotFoundError nahi aaya")
        try:
            erp.customers.get_all(
                filters={"name": "x"}, params={"filters": '[["no_such","=","1"]]'}
            )
        except UniversalERPError as exc:
            print("galat filter field ->", type(exc).__name__, str(exc)[:150])
        else:
            print("NOTE: galat filter field par error nahi aaya")
        try:
            erp.customers.create(
                {"name": f"{TAG} bad {RUN}", "provider_fields": {"no_such_field": 1}}
            )
        except UniversalERPError as exc:
            print("galat field reject ->", type(exc).__name__, str(exc)[:120])
        else:
            print("NOTE: ERPNext ne unknown field chupchaap ignore kiya")
            CLEANUP.append(("customers", f"{TAG} bad {RUN}"))
        try:
            erp.invoices.delete(state["invoice"])
        except UniversalERPError as exc:
            print("sahi: submitted invoice delete nahi hota ->", type(exc).__name__, str(exc)[:120])
        else:
            raise AssertionError("submitted invoice delete ho gaya")

    # ---------- G. Async + incremental sync ----------
    def async_sync() -> None:
        async def main() -> None:
            async with ERPClient.create_async("erpnext", config) as aerp:
                a, b, c = await asyncio.gather(
                    aerp.customers.get_all(limit=5),
                    aerp.products.get_all(limit=5),
                    aerp.invoices.get_all(limit=5),
                )
                print("parallel:", len(a), len(b), len(c))
                fresh = await aerp.customers.get(state["customer"])
                print(
                    "customer modified_at (raw):",
                    fresh.raw.get("modified"),
                    "->",
                    repr(fresh.modified_at),
                )
                store = InMemorySyncState()
                await store.save("customers", datetime.now(UTC) - timedelta(minutes=2))
                seen: list[str | None] = []

                async def handler(record: object) -> None:
                    seen.append(getattr(record, "name", None))

                report = await IncrementalSync(aerp.customers, store).run(handler)
                print(
                    "sync (last 2+5 min):",
                    report.processed,
                    "records",
                    seen[:5],
                    "watermark:",
                    report.watermark,
                )
                check(
                    any(f"{TAG} Customer {RUN}" == n for n in seen),
                    "naya customer sync me nahi aaya",
                )
                lag = datetime.now(UTC) - (report.watermark or datetime.min.replace(tzinfo=UTC))
                print("watermark vs abhi (UTC):", lag)
                check(timedelta(0) <= lag < timedelta(minutes=5), "watermark UTC me nahi hai")
                check(
                    fresh.modified_at is not None
                    and fresh.modified_at.utcoffset() == timedelta(hours=5, minutes=30),
                    "modified_at me site offset nahi",
                )
                again = await IncrementalSync(aerp.customers, store).run(handler)
                print("second run (overlap only):", again.processed)

            no_tz = {k: v for k, v in config.items() if k != "time_zone"}
            async with ERPClient.create_async("erpnext", no_tz) as plain:
                try:
                    await plain.customers.get_all(
                        filters={"modified_at__ge": datetime.now(UTC) - timedelta(minutes=5)}
                    )
                except UnsupportedOperationError as exc:
                    print("sahi: time_zone ke bina aware filter mana ->", exc)
                else:
                    raise AssertionError("time_zone ke bina aware filter chupchaap chala")

        asyncio.run(main())

    # ---------- H. Cleanup ----------
    def cleanup() -> None:
        if "webhook" in state:
            erp.entity("webhooks").delete(state["webhook"])
        if "file" in state:
            erp.request("DELETE", f"/api/resource/File/{state['file']}")
        failed, deleted, kept = [], 0, []
        for entity, name in reversed(CLEANUP):  # ulta: payment pehle, invoice baad me
            path = erp.adapter.entities[entity].path
            if entity in SUBMITTABLE:
                doc = erp.request("GET", f"/api/resource/{path}/{name}").json()["data"]
                if doc["docstatus"] == 1:
                    try:
                        erp.execute("cancel", entity=entity, key=name)
                        print("cancelled", entity, name)
                    except UniversalERPError as exc:
                        print("cancel FAIL", entity, name, "->", str(exc)[:160])
                        failed.append(name)
                        continue
            try:
                (erp.entity(entity) if entity == "stock_entries" else getattr(erp, entity)).delete(
                    name
                )
                deleted += 1
                print("deleted", entity, name)
            except UniversalERPError as exc:
                if getattr(exc, "code", None) != "LinkExistsError":
                    print("delete FAIL", entity, name, "->", type(exc).__name__, str(exc)[:160])
                    failed.append(name)
                else:  # ERPNext ledger (GL/stock/contact) se linked doc delete nahi karne deta
                    kept.append(f"{entity}:{name}")
        print("deleted:", deleted, "| ERPNext ne link ki wajah se rakhe:", kept)
        check(not failed, f"cancel/delete fail: {failed}")

    state["abbr"] = str(
        erp.execute(
            "call_method",
            method="frappe.client.get_value",
            read_only=True,
            params={
                "doctype": "Company",
                "fieldname": "abbr",
                "filters": json.dumps({"name": COMPANY}),
            },
        )["abbr"]  # type: ignore[index]
    )
    for name, test in [
        ("A1 connection", connection),
        ("B1 masters create (customer/vendor/item/employee)", masters),
        ("B2 update + get", update_and_get),
        ("C1 stock entry submit -> inventory (Bin)", stock_and_inventory),
        ("D1 sales order + line + submit", sales_order),
        ("D2 purchase order (draft)", purchase_order),
        ("D3 invoice submit + payment entry", invoice_and_payment),
        ("D4 GL entries (financial_records)", gl_entries),
        ("E1 read all 10 entities", read_all_entities),
        ("E2 sort, filters, select, paging", queries),
        ("F1 file upload", file_upload),
        ("F2 webhook register + signature", webhook),
        ("F3 errors", errors),
        ("G1 async + incremental sync", async_sync),
        ("H1 cleanup (cancel + delete)", cleanup),
    ]:
        run(name, test)


def main() -> int:
    """Tests chalao aur summary do."""
    api_key = os.environ.get("ERPNEXT_API_KEY")
    if not api_key:
        print("ERPNEXT_API_KEY set nahi hai (format: key:secret). Guide dekho.")
        return 1
    config = build_config(api_key)
    with ERPClient("erpnext", config) as erp:
        tests(erp, config)
    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:48} {detail}")
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
