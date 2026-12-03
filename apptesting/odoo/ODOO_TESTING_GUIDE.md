# Odoo ke saath py-erp-bridge test karo (free, apne laptop par) — Hinglish guide

SAP sandbox sirf **read** karne deta hai. Odoo ko hum **Docker se apne laptop par** chalayenge,
isliye yahan **create, update, delete** sab test ho sakta hai. Bilkul free hai: Odoo Community
open source hai, koi account, card ya trial nahi chahiye.

Is folder me:

| File | Kaam |
|---|---|
| [docker-compose.yml](docker-compose.yml) | Odoo 19 + PostgreSQL database, ek command me |
| [odoo_test.py](odoo_test.py) | 12 tests: read, filters, create/update/delete, invoice post, bulk, file upload, async, sync |
| Yeh guide | Step by step |

> Library ka default Odoo API **JSON-2** hai, jo **Odoo 19** se aaya hai, isliye hum Odoo 19
> chala rahe hain. Odoo Online (odoo.com par hosted) me external API sirf *Custom* plan me milta
> hai ([docs/providers/odoo.md](../../docs/providers/odoo.md)); apne laptop wale Odoo par yeh
> pabandi nahi hai.

---

## 1. Odoo kya hai? (1 minute me)

- **Odoo** ek open-source ERP hai: Sales, Purchase, Inventory, Invoicing, HR — sab "apps" hain.
- Har cheez ek **model** hai: customer = `res.partner`, sales order = `sale.order`,
  invoice = `account.move`, product = `product.product`.
- Bahar se baat karne ke liye Odoo 19 me **JSON-2 API** hai:

  ```
  POST http://localhost:8069/json/2/res.partner/search_read
  Authorization: bearer <API_KEY>
  ```

- Library ye sab khud karti hai. Aap bas `erp.customers`, `erp.sales_orders` likhte ho.

Library me Odoo ke ye entities mapped hain:

| Library entity | Odoo model | Kya kar sakte ho |
|---|---|---|
| `customers` / `vendors` | `res.partner` | list, get, create, update, delete |
| `products` | `product.product` | sab |
| `inventory` | `stock.quant` | list, get |
| `sales_orders` / `purchase_orders` | `sale.order` / `purchase.order` (lines ke saath) | sab |
| `invoices` | `account.move` (customer invoices) | sab |
| `payments` | `account.payment` | sab |
| `employees` | `hr.employee` | sab |
| `financial_records` | `account.move.line` | list, get |

Poori detail: [docs/capabilities.md](../../docs/capabilities.md).

---

## 2. Step 0 — Zaroori cheezein

1. **Docker Desktop** install aur **running** hona chahiye
   (https://www.docker.com/products/docker-desktop/). Check:

   ```powershell
   docker version
   ```

   `Server:` wala hissa dikhna chahiye. Error aaye to Docker Desktop kholo aur thoda ruko.

2. **Library install** (agar pehle nahi kiya), project folder me:

   ```powershell
   cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```

   Doosre folder se install karna ho to: [howToinstall.md](../howToinstall.md).

---

## 3. Step 1 — Odoo start karo (Docker)

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge\apptesting\odoo

# Sirf PEHLI baar: database "odoo_test" banao + apps + demo data (3-5 minute lagte hain)
docker compose run --rm odoo-init

# Odoo chalao
docker compose up -d
```

`odoo-init` kya karta hai: database `odoo_test` banata hai, **Sales, Purchase, Inventory,
Invoicing, Employees** apps install karta hai aur **demo data** daalta hai (customers, products,
orders, invoices), taaki test karne ke liye data pehle se ho.

Browser me kholo: **http://localhost:8069**

- Email / login: `admin`
- Password: `admin`

> Yeh sirf local testing ke liye hai. Port sirf aapke computer (`127.0.0.1`) par khula hai, bahar
> se koi access nahi kar sakta.

---

## 4. Step 2 — API key banao (Odoo UI se)

1. http://localhost:8069 par `admin` / `admin` se login karo.
2. Upar right me **avatar (photo / "Mitchell Admin")** par click karo → **My Preferences**
   (kuch versions me *Preferences* ya *My Profile*).
3. **Account Security** tab kholo.
4. **New API Key** button dabao. Password maangega → `admin` daalo → **Confirm**.
5. Description likho, jaise `py-erp-bridge test`; duration choose karo → **Generate Key**.
6. Jo key dikhe use **abhi copy kar lo** — Odoo ise dobara nahi dikhata.

> Avatar menu me option na mile to: **Settings → Users & Companies → Users → Mitchell Admin →
> Account Security** tab. Wahan bhi **New API Key** hota hai.

### Browser/curl se check (optional)

```powershell
curl.exe -X POST http://localhost:8069/json/2/res.partner/search_read `
  -H "Authorization: bearer <AAPKI_KEY>" -H "Content-Type: application/json" `
  -d '{\"fields\": [\"name\"], \"limit\": 2}'
```

Jawab kuch aisa: `[{"id": 46, "name": "Abigail Peterson"}, {"id": 9, "name": "Acme Corporation"}]`

---

## 5. Step 3 — Test script chalao

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
$env:ODOO_API_KEY = "<AAPKI_KEY>"
python apptesting\odoo\odoo_test.py
```

Config library ko aise diya jaata hai (script me pehle se hai):

```python
config = {
    "base_url": "http://localhost:8069",   # localhost par http allowed hai
    "database": "odoo_test",
    "auth": {"type": "bearer", "token": "<AAPKI_KEY>"},
}
```

### Script kya test karti hai

| # | Test | Kya check hota hai |
|---|---|---|
| A1 | connection | `erp.test_connection()` |
| A2 | 10 entities read | customers se financial_records tak, mapping sahi hai |
| A3 | get by id | order → uska customer |
| B1 | query | sort, `contains`, `startswith`, `total__gt`, paging |
| C1 | customer **create + update** | naya customer, phir phone/city badlo, wapas padh ke check |
| C2 | **sales order + lines** | order banao (product line ke saath), Odoo ka `action_confirm` chalao |
| C3 | **invoice** | draft invoice banao, `action_post` se post karo |
| C4 | **bulk create** | 2 products ek transaction me |
| C5 | **file upload** | customer par attachment |
| D1 | errors | galat id → `NotFoundError`; galat field → error (chupchaap ignore nahi) |
| E1 | async + incremental sync | 3 entities parallel; sync me naya customer aata hai |
| F1 | **cleanup (delete)** | script ne jo banaya sab delete (order cancel, invoice draft, phir delete) |

Script apne banaye records ke naam `PYERP-TEST` se shuru karti hai aur end me sab delete
kar deti hai.

### Expected output (end me)

```
SUMMARY
PASS  A1 connection                        0.6s
PASS  A2 read all 10 entities              4.0s
...
PASS  F1 cleanup (delete)                  4.7s

12 pass, 0 fail
```

(2026-12-02 ko Odoo `19.0-20261123` image par yahi result aaya tha.)

---

## 6. Output samjho

- **Relations id ke roop me aate hain.** `currency: '1'`, `country: '233'`, `customer_id: '9'` —
  yeh Odoo record ids hain, naam nahi. Naam chahiye to related record alag se `get` karo, ya
  `raw` dekho. Yeh library ka design hai ([docs/providers/odoo.md](../../docs/providers/odoo.md)).
- **Order/invoice lines:** read karne par sirf line ids milte hain (`raw["order_line"]`), lines
  ka detail nahi. Likhte waqt `items` de sakte ho; update me di gayi lines purani lines ko
  **replace** karti hain.
- **`payments 0 rows`:** demo data me payments hote hi nahi. Galti nahi hai.
- **Products ka `sku` None:** demo products me *Internal Reference* (`default_code`) khaali hai.
- **Galat field par HTTP 500:** Odoo khud aise field par 500 deta hai (andar `ValueError`).
  Library use `ServerError` bana deti hai; create dobara retry nahi hota (duplicate ka khatra).

---

## 7. Odoo-specific cheezein (`execute`)

Koi bhi Odoo method library se bula sakte ho:

```python
# Sales order confirm
erp.execute("call", model="sale.order", method="action_confirm", params={"ids": [25]})

# Invoice post
erp.execute("call", model="account.move", method="action_post", params={"ids": [57]})

# Count
erp.execute("call", model="res.partner", method="search_count", params={"domain": []})
```

---

## 8. Odoo band / reset karna

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge\apptesting\odoo
docker compose stop        # band karo, data bacha rahega (wapas: docker compose up -d)
docker compose down        # containers hatao, data bacha rahega
docker compose down -v     # SAB delete: database bhi. Phir se Step 1 karna padega
```

---

## 9. Common errors aur fix

| Error | Fix |
|---|---|
| `docker: command not found` / `cannot connect to the Docker daemon` | Docker Desktop kholo aur running hone do |
| `port is already allocated` (8069) | Koi aur Odoo chal raha hai. Use band karo, ya compose me `8069:8069` ki jagah `8070:8069` karo aur `$env:ODOO_URL = "http://localhost:8070"` |
| Browser me `localhost:8069` nahi khulta | `docker compose ps` dekho; `docker compose logs odoo` me error padho. Pehli baar `odoo-init` chalaya tha? |
| `Database odoo_test not found` | `docker compose run --rm odoo-init` chalao |
| `InvalidCredentialsError` / 401 `Invalid apikey` | Key galat ya expire. Step 2 se nayi key banao |
| `ODOO_API_KEY set nahi hai` | Usi terminal me `$env:ODOO_API_KEY = "..."` |
| `odoo json2 needs bearer auth` | Config me `"type": "bearer"` rakho (`basic` sirf `api: "jsonrpc"` ke saath) |
| `NotFoundError` on model | Woh app install nahi hai (Apps menu se install karo) |

---

## Quick checklist

- [ ] Docker Desktop running
- [ ] `docker compose run --rm odoo-init` (sirf pehli baar)
- [ ] `docker compose up -d` aur http://localhost:8069 khula (`admin` / `admin`)
- [ ] My Preferences → Account Security → **New API Key** copy ki
- [ ] `$env:ODOO_API_KEY` set karke `python apptesting\odoo\odoo_test.py` → 12 pass
- [ ] Kaam khatam: `docker compose stop`
