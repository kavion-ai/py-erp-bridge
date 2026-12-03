"""Kisi bhi provider par READ-ONLY smoke test: kuch bhi likhta / badalta / delete nahi karta.

Un providers ke liye jinka free system nahi hai (NetSuite, Oracle Fusion, Sage Intacct, Infor,
SAP ECC): company ya partner ka sandbox mile to pehle yahi chalao.

    python apptesting/common/readonly_smoke_test.py netsuite
    python apptesting/common/readonly_smoke_test.py oracle_fusion
    python apptesting/common/readonly_smoke_test.py sage_intacct
    python apptesting/common/readonly_smoke_test.py infor
    python apptesting/common/readonly_smoke_test.py sap_ecc

Config environment variables se aata hai (repo root ka .env.example dekho), prefix:
    netsuite NETSUITE_ | oracle_fusion FUSION_ | sage_intacct INTACCT_ | sap_ecc ECC_
    infor: INFOR_IONAPI_FILE=<path>, optional INFOR_CONO / INFOR_DIVI
    baaki: dynamics365 D365_, sap_s4hana S4_, odoo ODOO_, erpnext ERPNEXT_, tally TALLY_

VERBOSE=1 se pura traceback.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import traceback
from collections.abc import Callable

from py_erp_bridge import ERPClient, Operation, config_from_env, registry
from py_erp_bridge.client import CANONICAL_MODELS
from py_erp_bridge.exceptions import (
    APIError,
    CircuitOpenError,
    MappingError,
    NotFoundError,
    TransportError,
    UnsupportedOperationError,
)

PREFIX = {
    "netsuite": "NETSUITE",
    "oracle_fusion": "FUSION",
    "sage_intacct": "INTACCT",
    "infor": "INFOR",
    "sap_ecc": "ECC",
    "dynamics365": "D365",
    "sap_s4hana": "S4",
    "odoo": "ODOO",
    "erpnext": "ERPNEXT",
    "tally": "TALLY",
}
RESULTS: list[tuple[str, str, str]] = []
WARNINGS: list[str] = []
MISSING_ID = "PYERP-NOPE-404"


def build_config(provider: str) -> dict[str, object]:
    """Env se config; Infor ke liye .ionapi file."""
    if provider == "infor":
        from py_erp_bridge.providers.infor import load_ionapi

        config = dict(load_ionapi(os.environ["INFOR_IONAPI_FILE"]))
        for key in ("cono", "divi"):
            if os.environ.get(f"INFOR_{key.upper()}"):
                config[key] = os.environ[f"INFOR_{key.upper()}"]
        return config
    config = dict(config_from_env(PREFIX[provider]))
    config.setdefault("retry", {"max_attempts": 3, "base_delay": 1, "max_delay": 10})
    return config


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
        print("FAIL:", type(exc).__name__, str(exc)[:600])
        if os.environ.get("VERBOSE") == "1":
            traceback.print_exc()
    else:
        RESULTS.append((name, "PASS", f"{time.perf_counter() - start:.1f}s"))


def short(record: object) -> dict[str, object]:
    """Canonical record ke sirf bhare hue fields."""
    data = record.model_dump(exclude={"raw", "provider", "provider_fields"})  # type: ignore[attr-defined]
    return {k: v for k, v in data.items() if v not in (None, [], {})}


def tests(provider: str, erp: ERPClient) -> None:
    """Saare read-only tests."""
    specs = registry.get(provider).default_entities
    caps = erp.capabilities()
    listable = [n for n, ops in caps.items() if Operation.LIST in ops]
    first: dict[str, str] = {}

    def connection() -> None:
        status = erp.test_connection()
        print(
            "healthy:", status.healthy, "| latency:", round(status.latency, 2), "s", status.detail
        )
        check(status.healthy, "connection fail (URL / credentials / permissions dekho)")

    def read_entities() -> None:
        failed: list[str] = []
        for name in listable:
            try:
                page = getattr(erp, name).list_page(page_size=3)
            except (TransportError, CircuitOpenError):
                raise
            except Exception as exc:  # har entity ka result chahiye
                failed.append(name)
                print(f"{name}: FAIL {type(exc).__name__}: {str(exc)[:300]}")
                continue
            print(f"{name}: {len(page.items)} | next: {bool(page.next_cursor)}")
            for record in page.items[:2]:
                print("   ", short(record))
            if not page.items:
                WARNINGS.append(f"{name}: koi record nahi, fields check nahi hue")
                continue
            if page.items[0].id is not None:
                first[name] = str(page.items[0].id)
            spec = specs.get(name)
            if spec:
                raw = page.items[0].raw
                absent = [f.source for f in spec.fields if f.source.split(".")[0] not in raw]
                if absent:
                    # Kuch ERPs khaali fields bhejte hi nahi, isliye ye fail nahi, warning hai
                    WARNINGS.append(f"{name}: raw me nahi mile {absent}")
                    print("    raw me nahi mile:", absent, "| raw keys:", sorted(raw)[:40])
        check(not failed, f"in entities ka list fail: {failed}")

    def get_by_id() -> None:
        tried = 0
        for name, key in first.items():
            if Operation.GET not in caps[name]:
                continue
            tried += 1
            record = getattr(erp, name).get(key)
            print(f"{name} get {key}:", short(record))
            check(str(record.id) == key, f"{name}: id {record.id} != {key}")
        check(tried > 0, "kisi entity ka get test nahi hua (records nahi mile?)")

    def errors() -> None:
        name = next((n for n in ("customers", "vendors", "products") if n in caps), listable[0])
        try:
            getattr(erp, name).get(MISSING_ID)
        except NotFoundError as exc:
            print(f"sahi: missing {name} -> NotFoundError: {str(exc)[:150]}")
        except APIError as exc:
            raise AssertionError(f"missing id par NotFoundError ki jagah {exc!r}") from exc
        else:
            raise AssertionError(f"{name} '{MISSING_ID}' mil gaya?")
        # Canonical field jiska mapping nahi hai: library ko mana karna chahiye
        spec = specs[name]
        skip = {"id", "raw", "provider", "provider_fields", "items"}
        unmapped = [
            f for f in CANONICAL_MODELS[name].model_fields if f not in skip and not spec.field(f)
        ]
        if unmapped:
            try:
                getattr(erp, name).get_all(filters={unmapped[0]: "x"}, limit=1)
            except MappingError as exc:
                print(f"sahi: unmapped '{unmapped[0]}' ->", str(exc)[:150])
            else:
                raise AssertionError(f"unmapped '{unmapped[0]}' filter chupchaap chal gaya")
        # Non-canonical naam ERP ko as-is jaata hai; ERP ko error dena chahiye, ignore nahi
        try:
            rows = getattr(erp, name).get_all(filters={"pyerp_no_such_field": "x"}, limit=1)
        except APIError as exc:
            print("sahi: unknown native field par ERP ka error ->", str(exc)[:150])
        else:
            WARNINGS.append(f"unknown native filter field par ERP ne {len(rows)} records diye")
            print("WARN: unknown native filter field ka koi error nahi, records:", len(rows))

    def filters() -> None:
        for name in ("customers", "vendors"):
            if name not in first:
                continue
            sample = getattr(erp, name).get_all(limit=1)[0]
            if not sample.name:
                continue
            word = sample.name.split()[0]
            for op in ("", "__startswith", "__contains"):
                try:
                    rows = getattr(erp, name).get_all(
                        filters={f"name{op}": sample.name if not op else word}, limit=5
                    )
                except UnsupportedOperationError as exc:
                    print(f"{name} name{op}: provider support nahi karta ->", str(exc)[:120])
                    continue
                print(f"{name} name{op} {word!r}: {len(rows)}")
                if not op:
                    check(any(r.id == sample.id for r in rows), f"{name} eq filter me record nahi")
            return
        print("customers/vendors me record nahi, filter test skip")

    def async_read() -> None:
        async def main() -> None:
            async with ERPClient.create_async(provider, build_config(provider)) as aerp:
                names = listable[:3]
                pages = await asyncio.gather(
                    *(getattr(aerp, n).list_page(page_size=2) for n in names),
                    return_exceptions=True,
                )
                for n, p in zip(names, pages, strict=True):
                    print(n, "->", type(p).__name__ if isinstance(p, Exception) else len(p.items))
                bad = [p for p in pages if isinstance(p, Exception)]
                check(not bad, f"async read fail: {bad}")

        asyncio.run(main())

    for name, test in [
        ("A1 connection", connection),
        ("A2 list every entity + mapped fields", read_entities),
        ("A3 get by id", get_by_id),
        ("A4 errors (missing id, unmapped filter)", errors),
        ("A5 name filters", filters),
        ("A6 async parallel read", async_read),
    ]:
        run(name, test)
        if name.startswith("A1") and RESULTS[-1][1] == "FAIL":
            print("\nConnection hi nahi bana, baaki tests skip.")
            return


def main() -> int:
    """Tests chalao aur summary do."""
    if len(sys.argv) != 2 or sys.argv[1] not in PREFIX:
        print("usage: python readonly_smoke_test.py <provider>   providers:", ", ".join(PREFIX))
        return 2
    provider = sys.argv[1]
    config = build_config(provider)
    print("provider:", provider, "| base_url:", config.get("base_url", "(default)"))
    with ERPClient(provider, config) as erp:
        tests(provider, erp)
    print("\n" + "=" * 60 + "\nSUMMARY")
    for name, status, detail in RESULTS:
        print(f"{status:4}  {name:42} {detail}")
    for warning in WARNINGS:
        print("WARN ", warning)
    failed = sum(status == "FAIL" for _, status, _ in RESULTS)
    print(f"\n{len(RESULTS) - failed} pass, {failed} fail, {len(WARNINGS)} warnings")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
