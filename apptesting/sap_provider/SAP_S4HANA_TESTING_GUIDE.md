# SAP S/4HANA ke saath py-erp-bridge test karo (free) — Hinglish guide

Yeh guide un logon ke liye hai jinhone SAP pehle kabhi use nahi kiya. Isme hai:

1. SAP S/4HANA kya hai (short me)
2. Free me test karne ke options
3. **SAP API Sandbox** ki free API key kaise lo (step by step)
4. Library install karke ready script chalao
5. Kya expect karein, common errors aur unka fix

> **Status yaad rakho:** yeh library abhi *alpha* hai. Har adapter ab tak sirf mock servers par
> test hua hai, kisi live ERP par nahi ([docs/status.md](../../docs/status.md)). Aap pehle insaan ho
> sakte ho jo isse real SAP API par chala raha hai, isliye jo bhi result aaye use note karo.

---

## 1. SAP S/4HANA kya hai? (2 minute me)

- **SAP S/4HANA** ek ERP hai: badi companies ka accounting, sales, purchase, inventory sab isme
  hota hai.
- Do flavours hain: **Cloud** (SAP host karta hai) aur **On-premise** (company ke apne server par).
- Bahar ke apps S/4HANA se **OData APIs** ke through baat karte hain. OData ek REST jaisa
  protocol hai: URL hota hai, JSON aata hai. Example:

  ```
  GET /sap/opu/odata/sap/API_BUSINESS_PARTNER/A_Customer
  ```

  Yahan `API_BUSINESS_PARTNER` **service** hai aur `A_Customer` **entity set** (table jaisa).
- Hamari library yahi OData calls karti hai aur SAP ke fields (`CustomerName`, `SoldToParty` ...)
  ko common fields (`name`, `customer_id` ...) me convert karti hai. Isliye aapko SAP ke
  field names yaad rakhne ki zarurat nahi.

Library me S/4HANA ke ye entities mapped hain:

| Library entity | SAP API | Kya kar sakte ho |
|---|---|---|
| `customers` | `API_BUSINESS_PARTNER/A_Customer` | list, get, update |
| `vendors` | `API_BUSINESS_PARTNER/A_Supplier` | list, get, update |
| `products` | `API_PRODUCT_SRV/A_Product` | list, get, create, update |
| `inventory` | `API_MATERIAL_STOCK_SRV/A_MatlStkInAcctMod` | list |
| `sales_orders` | `API_SALES_ORDER_SRV/A_SalesOrder` | list, get, create, update, delete |
| `purchase_orders` | `API_PURCHASEORDER_PROCESS_SRV/A_PurchaseOrder` | list, get, create, update, delete |
| `invoices` | `API_BILLING_DOCUMENT_SRV/A_BillingDocument` | list, get |
| `financial_records` | `API_JOURNALENTRYITEMBASIC_SRV/A_JournalEntryItemBasic` | list, get |

Poori detail: [docs/capabilities.md](../../docs/capabilities.md) aur
[docs/providers/sap_s4hana.md](../../docs/providers/sap_s4hana.md).

---

## 2. Free me test karne ke options

| Option | Free? | Kya milega | Recommend? |
|---|---|---|---|
| **A. SAP Business Accelerator Hub sandbox** (api.sap.com) | Haan, sirf free SAP account chahiye | Real S/4HANA Cloud APIs, demo data, **sirf read** | ✅ **Haan, yahin se shuru karo** |
| B. Library ke apne mock tests | Haan | Koi SAP nahi, sirf library ka logic check | ✅ Pehle 1 minute me chala lo |
| C. SAP S/4HANA Cloud free trial | Haan (kuch din ka) | Browser UI; API ke liye zaruri admin setup (Communication Arrangement) aam taur par trial me nahi milta | ❌ API testing ke liye kaam ka nahi |
| D. SAP CAL "fully-activated appliance" | SAP license trial free, **par AWS/Azure server ka bill aapko dena padta hai** (kaafi mehenga, ghante ke hisaab se) | Poora apna S/4HANA system, read + write | ⚠️ Sirf jab write test karna zaruri ho |

Is guide me hum **Option B** (warm-up) aur phir **Option A** karenge.

> Note: Option C/D ki details SAP time-time par badalta hai. Sign up se pehle SAP ki site par
> current terms zaroor padh lena.

---

## 3. Step 0 — Library install karo

Project folder me terminal kholo (PowerShell):

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

> Agar `Activate.ps1` par "running scripts is disabled" error aaye to ek baar yeh chalao:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### Warm-up: mock tests (Option B)

Inme koi internet ya SAP account nahi chahiye. Yeh check karta hai ki library ka S/4HANA adapter
sahi requests bana raha hai:

```powershell
pytest -k "s4hana"
```

Sab green ✅ aaye to aage badho.

---

## 4. Step 1 — Free SAP account banao

api.sap.com par sirf **Log On** button hota hai, alag "Sign up" button nahi hota. Account
SAP ki common login site par banta hai, aur wahi account api.sap.com par chalta hai.

**Account banao (free, koi card nahi chahiye):**

> account.sap.com aur api.sap.com dono par aksar **Register button nahi dikhta**. Neeche ke
> tareeke ek-ek karke try karo; jahan Register mil jaye wahin se aage badho.

**Tareeka 1 — sap.com se (SAP ke official tutorial ka tareeka):**

1. Browser me kholo: **https://www.sap.com**
2. Upar right corner me **person / Log On icon** par click karo.
3. Log-on dialog khulega. Usme **Register** link hota hai — click karo.

**Tareeka 2 — SAP BTP free trial page se:**

1. Kholo: **https://www.sap.com/products/technology-platform/trial.html**
2. **Try Now** / **Start your free trial** par click karo.
3. Account nahi hai to yeh registration form par le jaata hai.
   (Trial ka "Create Account" wala aage ka part API key ke liye zaruri nahi hai — sirf SAP
   account banna chahiye.)

**Tareeka 3 — email-first login:**

Kai baar login page pehle sirf **email** maangta hai. Apna email daal ke **Continue** dabao;
agar us email ka account nahi hai to page khud registration ka option dikha deta hai.

**Teeno me se kahin bhi form khule to:**

1. Apna personal email daalo. Shared email (jaise `team@...`) SAP accept nahi karta.
2. Form bharo (naam, country...). Captcha aaye to solve karo, phir **Submit**.
3. Email me **activation link** ("Click to activate your account") aayega. Yeh sirf **15 minute** valid rehta hai. Expire ho jaye
   to registration dobara karo. Mail na aaye to spam folder dekho, aur
   `noreply-uid@sap.com` ko safe senders me daalo.
4. Link kholke password set karo aur terms accept karo.

**Ab api.sap.com par login karo:**

1. Kholo **https://api.sap.com** (naam: *SAP Business Accelerator Hub*, pehle
   *SAP API Business Hub* kehte the).
2. Upar right me **Log On** dabao.
3. Wahi email aur password daalo jo upar banaya tha.

> SAP login page ka design time-time par badalta rehta hai. Agar api.sap.com ke **Log On** page
> par hi "Register" / "Create account" link dikh jaye, to wahan se bhi account ban jayega.
> Dono jagah ka account ek hi hai.

---

## 5. Step 2 — API key lo

1. Login ke baad, api.sap.com par search box me likho: **Business Partner (A2X)**
   (product: *SAP S/4HANA Cloud Public Edition*).
2. API ka page khulega. Wahan **API Reference** / **Try Out** tab par jao.
3. Upar right me **Show API Key** button hoga — click karo.
4. **Copy Key and Close**. Yeh lambi string aapki **API key** hai.

> **Show API Key** button na dikhe to check karo ki aap login ho. Phir bhi na mile to upar right
> me apne profile icon par click karke **Settings** kholo; key wahan bhi milti hai.

> Yeh key **ek hi baar** leni hai; isi key se api.sap.com ke saare sandbox APIs chalte hain
> (Sales Order, Product, Billing Document ... sab).
>
> Key ko **secret** rakho: GitHub par commit mat karna, kisi file me paste karke push mat karna.

### Browser me pehle khud dekh lo (optional, par samajh aata hai)

Usi page par **Try Out** me `GET /A_Customer` choose karo, `$top` = 5 daalo, **Run** dabao.
Neeche JSON me customers dikhenge. Yahi data hamari library bhi laayegi.

Ya Postman/curl se (PowerShell me `curl.exe` likhna, sirf `curl` nahi):

```powershell
curl.exe -H "APIKey: <AAPKI_KEY>" -H "Accept: application/json" "https://sandbox.api.sap.com/s4hanacloud/sap/opu/odata/sap/API_BUSINESS_PARTNER/A_Customer?`$top=2"
```

---

## 6. Step 3 — Library se sandbox ko connect karo

### Sandbox thoda alag kyon hai?

Asli S/4HANA me login hota hai **username/password** (basic) ya **OAuth** se. Sandbox me
login ki jagah har request me ek **`APIKey` header** jaata hai.

Library ka S/4HANA adapter `basic`, `bearer`, `oauth2_*` hi accept karta hai — `APIKey` header
wala built-in option nahi hai. Isliye hum library ka **custom auth plugin** feature use karte
hain ([docs/authentication.md](../../docs/authentication.md#plugins)). Yeh 6 line ka code hai:

```python
import httpx
from py_erp_bridge.auth import AuthStrategy, register_auth


class SapApiHubKey(AuthStrategy):
    def __init__(self, key: str) -> None:
        self._key = key

    async def apply(self, request: httpx.Request) -> None:
        request.headers["APIKey"] = self._key


register_auth("sap_api_hub", lambda options, client: SapApiHubKey(options["api_key"]))

config = {
    "base_url": "https://sandbox.api.sap.com/s4hanacloud",
    "auth": {"type": "custom", "plugin": "sap_api_hub", "options": {"api_key": "<AAPKI_KEY>"}},
}
```

Library khud `/sap/opu/odata/sap/...` path jod deti hai, isliye `base_url` me sirf
`https://sandbox.api.sap.com/s4hanacloud` daalna hai.

### Ready-made script chalao

Yeh sab already [s4hana_sandbox_test.py](s4hana_sandbox_test.py) me likha hua hai.

```powershell
# venv active hona chahiye
$env:SAP_API_KEY = "<AAPKI_KEY>"
python apptesting\sap_provider\s4hana_sandbox_test.py
```

(Git Bash me: `export SAP_API_KEY="<AAPKI_KEY>"` aur `python apptesting/sap_provider/s4hana_sandbox_test.py`)

Script yeh 8 cheezein test karti hai:

| # | Test | Library ka kaunsa feature |
|---|---|---|
| 1 | Connection | `erp.test_connection()` |
| 2 | 5 customers | `erp.customers.iterate(limit=5)` |
| 3 | Ek customer id se | `erp.customers.get(id)` |
| 4 | Paging + filter | `list_page(...)`, `get_all(filters={"name__contains": "a"})` |
| 5 | Vendors, products, sales orders (items ke saath) | baaki mapped entities |
| 6 | Koi bhi OData API (raw data) | `erp.entity(..., spec=EntitySpec(...))` |
| 7 | Galat id par error | `NotFoundError` |
| 8 | Kya-kya operations support hain | `erp.capabilities()` |

Output kuch aisa dikhega (sandbox ka data alag ho sakta hai):

```
=== 1. Connection test ===
healthy: True | latency: 0.84 s

=== 2. Customers (pehle 5) ===
17100001 | Inlandskunde DE 1 | tax: None
...
```

### Apna khud ka code likhna ho to

```python
from py_erp_bridge import ERPClient

with ERPClient("sap_s4hana", config) as erp:
    print(erp.test_connection())

    for order in erp.sales_orders.iterate(limit=10):
        print(order.number, order.customer_id, order.total, order.currency)
        for item in order.items:
            print("   ", item.product_id, item.quantity, item.unit)

    # SAP ka original JSON bhi milta hai:
    customer = erp.customers.get("17100001")
    print(customer.raw)
```

Async version, filters, sorting wagairah: [docs/querying.md](../../docs/querying.md),
[docs/sync-async.md](../../docs/sync-async.md).

---

## 7. Sandbox ki limits (zaroor padho)

- **Sirf read (GET).** Create / update / delete sandbox me kaam nahi karega — error aayega. Yeh
  library ki galti nahi, sandbox hi aisa hai. Write test ke liye asli system chahiye
  (Option D, ya company ka SAP + Communication Arrangement; dekho
  [docs/providers/sap_s4hana.md](../../docs/providers/sap_s4hana.md)).
- **Data sabke liye same hai** aur SAP kabhi bhi badal sakta hai — kisi fixed id par bharosa
  mat karo.
- **Rate limit** hai. Bahut tez/zyada requests bhejoge to `429` (`RateLimitError`) aayega;
  library thoda ruk kar retry karti hai.
- Sandbox kabhi-kabhi kisi `$filter`/`$orderby` ko support nahi karta. Error aaye to note karo —
  yahi to hum test kar rahe hain.

---

## 8. Common errors aur fix

| Error | Matlab | Fix |
|---|---|---|
| `SAP_API_KEY set nahi hai` | Env variable nahi diya | Step 6 wala `$env:SAP_API_KEY = ...` usi terminal me chalao |
| `InvalidCredentialsError` / `AuthenticationError` / 401 | Key galat ya copy me space aa gaya | api.sap.com se key dobara copy karo |
| `does not support auth type 'none'` | `auth` diya hi nahi | Custom plugin wala config use karo (section 6) |
| `auth plugin 'sap_api_hub' already exists` | `register_auth` do baar chala | Ek process me sirf ek baar register karo |
| `RateLimitError` / 429 | Bahut requests | Thoda ruk kar chalao, `limit` kam karo |
| `NotFoundError` / 404 | Id nahi mili, ya API ka path galat | Id check karo; custom `EntitySpec` path `SERVICE/EntitySet` format me ho |
| `RequestRejectedError` / 400 | SAP ne query reject ki (filter/sort) | Filter hata ke try karo, error message note karo |
| `PermissionDeniedError` / 403 / 405 | Sandbox me write try kiya | Sandbox read-only hai (section 7) |
| `ModuleNotFoundError: py_erp_bridge` | venv active nahi / install nahi | Step 0 dobara karo |
| SSL / proxy error | Office network/proxy | Ghar ke network par try karo, ya config me `proxy` set karo |

Aur errors: [docs/errors.md](../../docs/errors.md), [docs/troubleshooting.md](../../docs/troubleshooting.md).

---

## 9. Testing ke baad kya karein

1. Har test ka result likho: kaunsa entity chala, kaunsa fail hua, error message kya tha.
2. Agar koi field mapping galat lage (jaise `name` khaali aaye par `raw` me data ho), to woh
   adapter ka bug hai — `src/py_erp_bridge/providers/sap_s4hana.py` me `default_entities` dekho.
3. CLAUDE.md ka rule: agar adapter kabhi real system par chalaya jaye to
   [docs/status.md](../../docs/status.md) me **release aur date** record karni hai. Sandbox ka
   run bhi wahan note karna useful rahega (jaise "SAP API Hub sandbox, 2026-12-xx, read-only,
   customers/vendors/products/sales_orders OK").

---

## Quick checklist

- [ ] `pip install -e ".[dev]"` ho gaya
- [ ] `pytest -k "s4hana"` green
- [ ] sap.com (Log On icon → Register) ya BTP trial page se account bana, phir api.sap.com par **Log On** kiya
- [ ] **Show API Key** se key copy ki
- [ ] Browser **Try Out** me `A_Customer` ka data dikha
- [ ] `$env:SAP_API_KEY` set karke `python apptesting\sap_provider\s4hana_sandbox_test.py` chalaya
- [ ] Results note kiye, `docs/status.md` update kiya
