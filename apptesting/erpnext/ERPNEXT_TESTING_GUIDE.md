# ERPNext v16 local testing guide (Hinglish)

Script: [erpnext_test.py](erpnext_test.py) · Compose: [docker-compose.yml](docker-compose.yml)

Har step ke commands **PowerShell** aur **Git Bash** dono me diye hain; jo shell use kar rahe ho
wahi chalao.

> PowerShell me `curl` asal me `Invoke-WebRequest` ka alias hai, isliye bash wale `curl` commands
> wahan seedhe nahi chalte. PowerShell me `Invoke-RestMethod` use karo (neeche diya hai), ya
> `curl.exe` likho.

## Step 1: ERPNext chalao

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge\apptesting\erpnext
docker compose up -d        # pehli baar site banne me 5-10 minute
docker compose ps           # create-site "Exited (0)" ho jaye to site ready hai
```

Site ready hai ya nahi, check karo:

```powershell
(Invoke-RestMethod http://localhost:8080/api/method/ping).message      # jawab: pong
```

`http://localhost:8080` khulega. Login: `Administrator` / `admin`.

## Step 2: Setup wizard

Browser me wizard bhar do, ya API se.

**PowerShell:**

```powershell
$base = "http://localhost:8080"

# Login; cookie $s (session) me save hoti hai
Invoke-RestMethod -Method Post "$base/api/method/login" -SessionVariable s `
  -ContentType "application/json" -Body '{"usr":"Administrator","pwd":"admin"}'

$setup = @{
  args = @{
    language          = "English"
    country           = "India"
    timezone          = "Asia/Kolkata"
    currency          = "INR"
    full_name         = "Administrator"
    email             = "admin@example.com"
    password          = "admin"
    company_name      = "PyERP Test Co"
    company_abbr      = "PTC"
    chart_of_accounts = "Standard"
    fy_start_date     = "2026-04-01"
    fy_end_date       = "2027-03-31"
  }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post -WebSession $s -ContentType "application/json" -Body $setup `
  "$base/api/method/frappe.desk.page.setup_wizard.setup_wizard.setup_complete"
# jawab: message = @{status=ok}  (1-2 minute lag sakte hain)
```

**Git Bash:**

```bash
curl -s -c c.txt -X POST http://localhost:8080/api/method/login \
  -H 'Content-Type: application/json' -d '{"usr":"Administrator","pwd":"admin"}'
curl -s -b c.txt -X POST http://localhost:8080/api/method/frappe.desk.page.setup_wizard.setup_wizard.setup_complete \
  -H 'Content-Type: application/json' -d '{"args":{"language":"English","country":"India",
  "timezone":"Asia/Kolkata","currency":"INR","full_name":"Administrator","email":"admin@example.com",
  "password":"admin","company_name":"PyERP Test Co","company_abbr":"PTC","chart_of_accounts":"Standard",
  "fy_start_date":"2026-04-01","fy_end_date":"2027-03-31"}}'
```

> v16 me **demo data nahi** hota. Script khud customer, item, stock, orders, invoice, payment banati hai.

Setup hua ya nahi, check karo (PowerShell, same `$s` session):

```powershell
(Invoke-RestMethod -WebSession $s "$base/api/resource/Company").data    # name: PyERP Test Co
```

## Step 3: API key

*User > Administrator > Settings > API Access > Generate Keys*, ya API se.

> Dhyan do: generate karne par **purana secret band** ho jata hai. Key pehle se hai to dobara
> generate mat karo.

**PowerShell** (Step 2 wala `$s` session chahiye; naya PowerShell window hai to pehle login wali
line dobara chalao):

```powershell
$keys = (Invoke-RestMethod -Method Post -WebSession $s -ContentType "application/json" `
  -Body '{"user":"Administrator"}' `
  "$base/api/method/frappe.core.doctype.user.user.generate_keys").message

$env:ERPNEXT_API_KEY = "$($keys.api_key):$($keys.api_secret)"   # Step 4 ke liye seedha set
$env:ERPNEXT_API_KEY                                            # check
```

**Git Bash:**

```bash
curl -s -b c.txt -X POST http://localhost:8080/api/method/frappe.core.doctype.user.user.generate_keys \
  -H 'Content-Type: application/json' -d '{"user":"Administrator"}'
```

`api_key` aur `api_secret` dono chahiye. Key sahi hai ya nahi, check karo (PowerShell):

```powershell
(Invoke-RestMethod "$base/api/method/frappe.auth.get_logged_user" `
  -Headers @{ Authorization = "token $env:ERPNEXT_API_KEY" }).message    # jawab: Administrator
```

## Step 4: Test chalao

Library ke folder (repo root) se chalao, venv active karke:

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
.\.venv\Scripts\Activate.ps1

$env:ERPNEXT_API_KEY = "<api_key>:<api_secret>"   # Step 3 me set kar diya ho to skip
$env:ERPNEXT_TIME_ZONE = "Asia/Kolkata"            # site ka time zone (default yahi)
python apptesting\erpnext\erpnext_test.py
```

Optional: `$env:VERBOSE = "1"` se failure par poora traceback dikhega.

Webhook test ke liye ERPNext container `host.docker.internal:8765` par aapke PC ko call karta hai.
Windows Firewall puche to Python ko allow karo.

## Band / saaf karna

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge\apptesting\erpnext
docker compose stop        # band karo (data bacha rehta hai)
docker compose start       # wapas chalao
docker compose down -v     # band karo aur saara data delete (phir Step 1 se shuru)
```

## Dhyan do

- `email`/`phone` (customer, supplier) sirf **create** par jaate hain; update par library mana
  karti hai (ERPNext inhe primary Contact se leta hai).
- Submitted document pehle **cancel**, phir delete. GL / stock ledger wale documents ERPNext
  cancel ke baad bhi delete nahi karne deta (`LinkExistsError`) — yeh ERPNext ka rule hai.
- Har run naye naam banata hai (`PYERP-TEST ... <time>`), isliye dobara chala sakte ho.
