# py-erp-bridge — Testing status (checklist)

Last update: **2026-12-03**

Legend: ✅ test hua aur pass | ❌ fail / bug mila | ⏳ baaki hai | 🚫 free me possible nahi

---

## Overview — sab providers

| Provider | Real system par test | Kaise | Result |
|---|---|---|---|
| SAP S/4HANA | ✅ | SAP API sandbox (api.sap.com), sirf read | 25 me se 25 pass (1 bug mila aur fix kiya) |
| Odoo | ✅ | Local Docker, Odoo 19 Community | 12/12 pass (read + write) |
| ERPNext | ✅ | Local Docker, ERPNext 16.61 | 15/15 pass (read + write), 3 bug mile aur fix kiye |
| Tally | ✅ | TallyPrime Educational mode (free, Windows) | 16/16 pass, 4 bug fix |
| Dynamics 365 | ⏳ | F&O 30 din ka trial + Entra app | Guide + script ready, run baaki |
| SAP ECC | 🚫 | Koi free sandbox nahi; RFC SDK ke liye SAP S-user chahiye | Mock tests; guide ready ([sap_ecc](sap_ecc/SAP_ECC_TESTING_GUIDE.md)) |
| NetSuite | 🚫 | Free option nahi (company sandbox / SDN) | Mock tests; guide ready ([netsuite](netsuite/NETSUITE_TESTING_GUIDE.md)) |
| Oracle Fusion | 🚫 | Free option nahi (company test pod) | Mock tests; guide ready ([oracle_fusion](oracle_fusion/ORACLE_FUSION_TESTING_GUIDE.md)) |
| Sage Intacct | 🚫 | Free option nahi (company sandbox / partner program) | Mock tests; guide ready ([sage_intacct](sage_intacct/SAGE_INTACCT_TESTING_GUIDE.md)) |
| Infor | 🚫 | Free option nahi (company TST tenant) | Mock tests; guide ready ([infor](infor/INFOR_TESTING_GUIDE.md)) |

---

## Setup

- [x] Library local me install (`pip install -e ".[dev]"`) — [howToinstall.md](howToinstall.md)
- [x] Doosre folder se install karne ka tareeka documented
- [x] Mock tests: `pytest -k s4hana` (18 pass), `pytest -k ecc` (27 pass)

---

## 1. SAP S/4HANA — ✅

Guide: [sap_provider/SAP_S4HANA_TESTING_GUIDE.md](sap_provider/SAP_S4HANA_TESTING_GUIDE.md)

### Setup
- [x] SAP account banaya (sap.com → Log On → Register)
- [x] api.sap.com se API key li
- [x] curl se sandbox check kiya (`--compressed` zaroori, jawab gzip me aata hai)
- [x] Sandbox ke `APIKey` header ke liye custom auth plugin (`register_auth`)

### Round 1 — [s4hana_sandbox_test.py](sap_provider/s4hana_sandbox_test.py) (8/8 pass)
- [x] Connection test
- [x] Customers list (5)
- [x] Customer get by id
- [x] Paging + `name__contains` filter
- [x] Vendors, products, sales orders (items ke saath)
- [x] Raw OData API (Business Partner, custom entity)
- [x] Galat id → `NotFoundError`
- [x] Capabilities

### Round 2 — [s4hana_sandbox_test_2.py](sap_provider/s4hana_sandbox_test_2.py) (17/17 pass, fix ke baad)
- [x] Invoices (billing documents)
- [x] Purchase orders + items (PO `4500000011`)
- [x] Inventory (material stock)
- [x] Financial records — ❌ pehle fail, **bug fix kiya**, ab ✅
- [x] Sort descending
- [x] `select` (sirf chune hue fields)
- [x] Filters: `eq`, `gt`, `in`, `startswith`
- [x] Quote escaping (`O'Brien`)
- [x] Unmapped field par library mana karti hai (`MappingError`)
- [x] Date filter + sort
- [x] Cursor paging
- [x] Native params (`$inlinecount` → 668 customers)
- [x] Async parallel + incremental sync
- [x] Write sandbox me reject (405) — expected

### Bug jo mila aur fix hua
- [x] `financial_records` (`A_JournalEntryItemBasic`) galat fields par mapped tha
      (`FiscalYear`, `AccountingDocument`, `PostingDate` exist nahi karte)
- [x] SAP `$metadata` se sahi mapping: key `ID`, sirf list, `$orderby` nahi bhejte
- [x] Mock test add kiya, `docs/capabilities.md` regenerate, provider docs update
- [x] Live sandbox par verify (CompanyCode + LedgerFiscalYear filter ke saath)

### Baaki / limitation
- [ ] Write (create/update/delete), CSRF, `$batch` — sandbox read-only hai, real S/4HANA system chahiye
- [ ] Customers ke address/email/phone mapped nahi (sirf `name`, `tax_id`)

---

## 2. Odoo — ✅

Guide: [odoo/ODOO_TESTING_GUIDE.md](odoo/ODOO_TESTING_GUIDE.md) · Script: [odoo/odoo_test.py](odoo/odoo_test.py)

### Setup
- [x] Docker compose: Odoo 19 Community + PostgreSQL, demo data
- [x] Apps: Sales, Purchase, Inventory, Invoicing, Employees
- [x] API key (JSON-2, bearer)

### Tests (12/12 pass)
- [x] Connection
- [x] Saari 10 entities read
- [x] Get by id + relations
- [x] Sort, `contains`, `startswith`, `total__gt`, paging
- [x] Customer **create + update**
- [x] Sales order + line **create** + `action_confirm`
- [x] Invoice **create** + `action_post`
- [x] Bulk create (ek transaction)
- [x] File upload (attachment)
- [x] Errors: `NotFoundError`, galat field reject
- [x] Async parallel + incremental sync
- [x] Cleanup: sab test records **delete**

### Notes
- Library ka koi bug nahi mila
- Relations id ke roop me aate hain (`currency: '1'`) — design hai
- Galat field par Odoo khud HTTP 500 deta hai

---

## 3. ERPNext — ✅

Guide: [erpnext/ERPNEXT_TESTING_GUIDE.md](erpnext/ERPNEXT_TESTING_GUIDE.md) · Script: [erpnext/erpnext_test.py](erpnext/erpnext_test.py)

### Setup
- [x] Docker compose (frappe_docker `pwd.yml` se), ERPNext 16.61.0 / Frappe 16.62.0
- [x] Setup wizard API se (India, INR, "PyERP Test Co", abbr PTC) — v16 me demo data nahi hai
- [x] API key + secret (Administrator)
- [x] Sab mapped fields live DocType metadata se check kiye — sab maujood

### Tests (15/15 pass, fix ke baad)
- [x] Connection + `call_method`
- [x] Customer, supplier, item, employee **create**; update + get
- [x] Stock Entry (custom entity) submit → Bin (inventory) me 10 qty
- [x] Sales order + line **submit**; purchase order draft
- [x] Invoice submit + Payment Entry → invoice `Paid`, balance 0
- [x] GL entries (financial_records), debit = credit
- [x] Saari 10 entities read
- [x] Sort, `contains`/`startswith`/`gt`/`ge`/`in`, `select`, paging, `%` reject
- [x] File upload (private, customer se attached)
- [x] Webhook register → ERPNext ne call kiya → signature verify
- [x] Errors: `NotFoundError`, galat filter field, submitted delete mana
- [x] Async + incremental sync (watermark sahi UTC me)
- [x] Cleanup: cancel + delete

### Bug jo mile aur fix hue
- [x] `register_webhook` fail: v16 me Webhook ka naam "prompt" se → ab naam bhejte hain
- [x] Customer/Supplier `email`/`phone` update **chupchaap ignore** hota tha (Contact se aate hain)
      → ab update par `UnsupportedOperationError`; create par chalte hain
- [x] Time zone: `modified` site time (IST) me hai, library UTC samajhti thi (watermark 5.5 ghante
      aage). UTC se peeche wali site (US) par sync records miss karta → naya `time_zone` setting
- [x] Mock tests add, `docs/capabilities.md` regenerate, provider docs + status.md update

### Notes
- ERPNext unknown field create par chupchaap ignore karta hai (ERPNext ka behaviour)
- Ledger wale docs (invoice, payment, stock entry, item) cancel ke baad bhi delete nahi hote

## 4. Tally — ✅

Guide: [tally/TALLY_TESTING_GUIDE.md](tally/TALLY_TESTING_GUIDE.md) · Script: [tally/tally_test.py](tally/tally_test.py)

- [x] Guide + test script (16 tests)
- [x] TallyPrime Educational mode, company `PyERP Test Co`, XML server port 9000
- [x] Live run: 16/16 pass (pehla run 12/16)

### Bugs jo mile aur fix hue (library)
- [x] Same naam se create → Tally chupchaap **alter** kar deta tha → ab `ConflictError`
- [x] Missing master ka update → Tally naya banane ki koshish karta → ab `NotFoundError`
- [x] Galat `company` → khaali list milti thi → ab `ConfigurationError` (health check bhi)
- [x] `region`/`postal_code`/`country` write par chupchaap drop → ab read-only;
      address `LEDMAILINGDETAILS.LIST` (+ `APPLICABLEFROM`) se likho

### Script bug
- [x] Unit naam me digit nahi chalta (`BAD UNIT NAME`)

### Confirm hua
- [x] Voucher collections (`CHILDOF`) sahi type dete hain; `MASTERID` = import ka `LASTVCHID`
- [x] Tally ke errors HTTP 200 ke andar pakde jaate hain
- [ ] Delete library me nahi (records reh jaate hain)

## 5. Dynamics 365 — ⏳

Guide: [dynamics365/D365_TESTING_GUIDE.md](dynamics365/D365_TESTING_GUIDE.md) · Script: [dynamics365/d365_test.py](dynamics365/d365_test.py)

- [x] Guide + test script (20 tests, Finance & Operations, Contoso `USMF`)
- [ ] F&O 30 din ka trial (work email)
- [ ] Entra app registration + F&O me *Microsoft Entra applications* mapping
- [ ] Live run

## 6. SAP ECC — 🚫 (sirf mock)

- [x] Mock tests: `pytest -k ecc` → 27 pass
- [ ] Real test: company ka ECC dev/QA system + RFC SDK (S-user) chahiye
- [x] Guide: [sap_ecc/SAP_ECC_TESTING_GUIDE.md](sap_ecc/SAP_ECC_TESTING_GUIDE.md)

## 7. NetSuite, Oracle Fusion, Sage Intacct, Infor — 🚫 (sirf mock)

Free system nahi. Company / partner ka sandbox mile to:

- [x] Guides: [netsuite](netsuite/NETSUITE_TESTING_GUIDE.md) ·
      [oracle_fusion](oracle_fusion/ORACLE_FUSION_TESTING_GUIDE.md) ·
      [sage_intacct](sage_intacct/SAGE_INTACCT_TESTING_GUIDE.md) · [infor](infor/INFOR_TESTING_GUIDE.md)
- [x] Common **read-only** smoke test (kuch nahi likhta):
      [common/readonly_smoke_test.py](common/readonly_smoke_test.py) `<provider>` — connection, har
      entity ki list + mapped fields check, get by id, errors, filters, async
- [ ] Sandbox access
- [ ] Live read run, phir write script

---

## Docs me record

- [x] `docs/status.md` — S/4HANA sandbox run, Odoo aur ERPNext local run ki entries
- [x] `docs/providers/sap_s4hana.md` — sandbox par kya verify hua
- [x] `docs/providers/odoo.md` — status line update
- [ ] Commit (abhi kuch commit nahi kiya)
