"""py-erp-bridge ko SAP Business Accelerator Hub ke free S/4HANA Cloud sandbox par test karo.

Chalane se pehle:
    PowerShell:  $env:SAP_API_KEY = "<api.sap.com se mili key>"
    Git Bash:    export SAP_API_KEY="<api.sap.com se mili key>"
Phir:
    python apptesting/sap_provider/s4hana_sandbox_test.py

Sandbox sirf read ke liye hai, isliye yeh script sirf data padhti hai.
"""

from __future__ import annotations

import os
import sys

import httpx

from py_erp_bridge import EntitySpec, ERPClient
from py_erp_bridge.auth import AuthStrategy, register_auth
from py_erp_bridge.exceptions import APIError, AuthenticationError, NotFoundError, UniversalERPError

SANDBOX_URL = "https://sandbox.api.sap.com/s4hanacloud"


class SapApiHubKey(AuthStrategy):
    """Sandbox basic auth nahi leta; har request par ``APIKey`` header lagta hai."""

    def __init__(self, key: str) -> None:
        self._key = key

    async def apply(self, request: httpx.Request) -> None:
        """APIKey header jodo."""
        request.headers["APIKey"] = self._key


def build_config(api_key: str) -> dict[str, object]:
    """Sandbox ke liye config banao."""
    register_auth("sap_api_hub", lambda options, client: SapApiHubKey(str(options["api_key"])))
    return {
        "base_url": SANDBOX_URL,
        "auth": {"type": "custom", "plugin": "sap_api_hub", "options": {"api_key": api_key}},
        "page_size": 20,
        # Sandbox par rate limit hai, isliye retry thoda dheere.
        "retry": {"max_attempts": 3, "base_delay": 1, "max_delay": 10},
    }


def step(title: str) -> None:
    """Section heading print karo."""
    print(f"\n=== {title} ===")


def main() -> int:
    """Saare read tests chalao."""
    api_key = os.environ.get("SAP_API_KEY")
    if not api_key:
        print("SAP_API_KEY set nahi hai. Guide ka Step 2 dekho.")
        return 1

    with ERPClient("sap_s4hana", build_config(api_key)) as erp:
        step("1. Connection test")
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        if not status.healthy:
            return 1

        step("2. Customers (pehle 5)")
        first_id = None
        for customer in erp.customers.iterate(limit=5):
            first_id = first_id or customer.id
            print(customer.id, "|", customer.name, "| tax:", customer.tax_id)

        step("3. Ek customer id se (get)")
        if first_id:
            print(erp.customers.get(first_id).model_dump(exclude={"raw"}))

        step("4. Paging + filter")
        page = erp.customers.list_page(page_size=3)
        print("page items:", len(page.items), "| next cursor:", page.next_cursor)
        found = erp.customers.get_all(filters={"name__contains": "a"}, limit=3)
        print("name me 'a' wale:", [c.name for c in found])

        step("5. Vendors, products, sales orders")
        for vendor in erp.vendors.iterate(limit=3):
            print("vendor ", vendor.id, vendor.name)
        for product in erp.products.iterate(limit=3):
            print("product", product.sku, product.unit, product.category)
        for order in erp.sales_orders.iterate(limit=3):
            print(
                "order  ",
                order.number,
                order.customer_id,
                order.total,
                order.currency,
                "| items:",
                len(order.items),
            )

        step("6. Koi bhi OData service (raw)")
        partners = erp.entity(
            "business_partners",
            spec=EntitySpec(
                path="API_BUSINESS_PARTNER/A_BusinessPartner", key_fields=("BusinessPartner",)
            ),
        )
        for partner in partners.iterate(limit=3):
            print(partner.id, partner.raw.get("BusinessPartnerFullName"))

        step("7. Error handling")
        try:
            erp.customers.get("ZZZZ9999")  # SAP customer id max 10 chars
        except NotFoundError:
            print("NotFoundError mila - sahi hai")
        except APIError as exc:
            print("APIError:", exc.status_code, exc)

        step("8. Capabilities")
        print(erp.capabilities()["customers"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AuthenticationError as exc:
        print("API key galat hai ya expire ho gayi:", exc)
        sys.exit(1)
    except UniversalERPError as exc:
        print("Error:", type(exc).__name__, exc)
        sys.exit(1)
