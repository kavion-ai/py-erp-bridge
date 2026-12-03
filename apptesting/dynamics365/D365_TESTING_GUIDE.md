# Dynamics 365 Finance & Operations testing guide (Hinglish)

Script: [d365_test.py](d365_test.py)

Library ka `dynamics365` adapter **Finance & Operations** (F&O) ke liye hai: OData v4, URL
`https://XXXX.operations.dynamics.com/data/...`. **Business Central** aur **Dataverse / Sales
(CRM)** alag API hain, unka trial is test ke kaam ka nahi.

F&O local install nahi hota (Docker bhi nahi). Free raasta: Microsoft ka **Finance 30 din ka
trial**, jisme Contoso demo data (company `USMF`) hota hai.

> Menu aur sign-up pages Microsoft badalta rehta hai. Neeche jo naam likhe hain wo na milein to
> page par "Finance trial" / "Microsoft Entra applications" search karo.

## Step 1: Trial lo

1. Finance aur Supply Chain Management par ab sirf **Request a demo** hai (self-service trial
   nahi). Free trial sirf **Dynamics 365 Project Operations** par hai: wahi **Try for free**
   dabao. Ban jaane ke baad URL dekho:
   - `...operations.dynamics.com` → F&O hai, aage badho.
   - sirf `...crm.dynamics.com` → ye Dataverse hai; library ka adapter isse baat nahi karta.
     Yahin ruk jao.
2. **Work ya school email** chahiye (`@gmail.com`, `@outlook.com` nahi chalte). Office ka email
   do; agar tumhari company ka Microsoft 365 tenant hai to trial usi tenant me banega.
3. Form bharo. Environment banne me kuch minute se kuch ghante lag sakte hain; email aayega.
4. Login ke baad address bar ka URL copy karo, sirf host tak:
   `https://XXXX.operations.dynamics.com` (ye `D365_BASE_URL` hai, end me `/` nahi).
5. Upar right me company **USMF** dikhni chahiye.

Check: kya left menu me **System administration** module dikh raha hai? Step 3 ke liye wahan
access chahiye. Agar trial sirf read-only / guided tour wala hai aur System administration nahi
khulta, to Step 3 nahi hoga; tab Step 4 ka raasta B try karo.

## Step 2: Entra app registration (Azure)

Library server-to-server **client credentials** se token leti hai. Uske liye ek app chahiye:

1. Usi work account se <https://portal.azure.com> kholo (ya <https://entra.microsoft.com>).
2. **Microsoft Entra ID > App registrations > New registration**
   - Name: `py-erp-bridge-test`
   - Supported account types: *Accounts in this organizational directory only*
   - Redirect URI: khaali
   - **Register**
3. Overview page se copy karo:
   - **Application (client) ID** → `D365_CLIENT_ID`
   - **Directory (tenant) ID** → `D365_TENANT_ID`
4. **Certificates & secrets > Client secrets > New client secret** → description `test`,
   expiry 3 months → **Add**. Turant **Value** column copy karo (baad me nahi dikhta) →
   `D365_CLIENT_SECRET`.

"You do not have access to register applications" aaye to tenant admin se app banwao, ya Step 4
raasta B lo.

## Step 3: App ko F&O me map karo

F&O me jao: **System administration > Setup > Microsoft Entra applications**
(purane naam: *Azure Active Directory applications*).

- **New**
- Client Id: Step 2 wala client id
- Name: `py-erp-bridge-test`
- User ID: `Admin` (trial me jo admin user hai)
- **Save**

Iske bina token to milega par F&O har request par 401 dega.

## Step 4: Token aur connection check

PowerShell me (values apni daalo):

```powershell
$env:D365_BASE_URL = "https://XXXX.operations.dynamics.com"
$env:D365_TENANT_ID = "..."
$env:D365_CLIENT_ID = "..."
$env:D365_CLIENT_SECRET = "..."
```

### Raasta A: client credentials (asli tareeka, library yahi use karti hai)

```powershell
$tok = Invoke-RestMethod -Method Post `
  "https://login.microsoftonline.com/$env:D365_TENANT_ID/oauth2/v2.0/token" `
  -Body @{ grant_type = "client_credentials"; client_id = $env:D365_CLIENT_ID;
           client_secret = $env:D365_CLIENT_SECRET; scope = "$env:D365_BASE_URL/.default" }
$h = @{ Authorization = "Bearer $($tok.access_token)" }
Invoke-RestMethod "$env:D365_BASE_URL/data/CustomersV3?`$top=1&cross-company=true" -Headers $h |
  ConvertTo-Json -Depth 3
```

Ek customer ka JSON aana chahiye. Galtiyan:

| Error | Matlab |
|---|---|
| `AADSTS700016` | client id galat ya galat tenant |
| `AADSTS7000215` | secret galat (Value copy karo, Secret ID nahi) |
| `401` F&O se | Step 3 nahi hua, ya user disabled |
| `403` | mapped user ke paas role nahi (Admin use karo) |

### Raasta B: app registration ke bina (sirf agar A possible nahi)

[Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) install karo, phir:

```powershell
az login --allow-no-subscriptions
$env:D365_TOKEN = az account get-access-token --resource $env:D365_BASE_URL --query accessToken -o tsv
```

Ye tumhare user ka token hai (1 ghante chalta hai). `D365_TOKEN` set ho to script bearer token
use karti hai. Pakka nahi hai ki har tenant me Azure CLI ko F&O ka token mile; error aaye to
error ka text bhej do.

## Step 5: Library install aur script chalao

Repo root se (pehle se install hai to skip):

```powershell
pip install -e ".[dev]"
python apptesting/dynamics365/d365_test.py
```

Pura error stack chahiye to `$env:VERBOSE = "1"` set karke chalao.

Optional env (Contoso USMF ke defaults ke alawa kuch ho to):

| Env | Default | Kahan use |
|---|---|---|
| `D365_COMPANY` | `usmf` | sab reads/writes |
| `D365_CUSTOMER_GROUP` | `10` | customer create |
| `D365_VENDOR_GROUP` | `10` | vendor create |
| `D365_JOURNAL_NAME` | `GenJrn` | journal header |
| `D365_ITEM` / `D365_SITE` / `D365_WAREHOUSE` | `A0001` / `1` / `11` | sales order line |
| `D365_ITEM_GROUP`, `D365_ITEM_MODEL_GROUP`, `D365_STORAGE_GROUP`, `D365_TRACKING_GROUP` | `Audio`, `FIFO`, `SiteWH`, `None` | product create |

## Tests

| # | Kya check hota hai |
|---|---|
| A1 | connection (`GET /data`) |
| A2 | library ke collection names (`CustomersV3`, `VendorsV2`, ...) environment ki entity list me hain; `LegalEntities` print |
| A3 | har mapped field (jaise `OrganizationName`, `TotalInvoiceAmount`) asli record me hai |
| A4 / A5 | saari 7 entities read; get by id (invoice ka 4 hisso wala key bhi) |
| B1 | customer create (email ke saath), naam update, email update (chupchaap drop to nahi hota) |
| B2 | `@odata.etag`: sahi etag se update chale, purane se `ConflictError` |
| B3 | same account dobara create → error, record na badle; missing customer update → `NotFoundError` |
| B4 | vendor create + update |
| B5 | sales order header + line (`SalesOrderLinesV2` custom entity); header me lines mana |
| B6 | purchase order header |
| B7 | ledger journal header create + update |
| B8 | released product create (dekhna hai ki `ReleasedProductsV2` par create chalta hai ya nahi) |
| B9 | bulk create (`$batch`) aur `create_atomic` me ek kharab record → kuch nahi bane |
| D1 | `contains`/`startswith` (wildcard), `eq`, `in`, sort desc, `select`, paging, date filter, `*` mana, unmapped mana |
| D2 | `cross_company` par kai companies; normal me sirf `usmf` |
| D3 | missing record `NotFoundError`, unknown field error |
| D4 | galat company (`zzzz`) → error aana chahiye, khaali list nahi |
| E1 | async parallel + incremental sync |
| Z1 | script ke banaye records delete |

## Result bhejo

Pura output (khaaskar **SUMMARY** aur har `FAIL` line) chat me paste karo. A2/A3 fail ho to
unka poora message bhejo: usse pata chalega library ka kaunsa naam galat hai.

## Saaf-safai

Z1 sab delete karta hai. Z1 fail ho to F&O me naam `PYERP-TEST` / account `PY<time>` se dhoondo
aur haath se delete karo. Kaam khatam hone par Azure me app ka client secret delete kar do.
Trial 30 din baad khud band ho jata hai.
