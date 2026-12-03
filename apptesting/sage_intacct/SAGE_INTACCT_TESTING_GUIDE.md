# Sage Intacct testing guide (Hinglish)

Script: [../common/readonly_smoke_test.py](../common/readonly_smoke_test.py) (sirf read).
Library docs: [docs/providers/sage_intacct.md](../../docs/providers/sage_intacct.md).

Status: 🚫 abhi tak live test nahi hua. Sirf mock tests: `pytest -k intacct`.

Library Intacct ki **naye REST API** (`https://api.intacct.com/ia/api/v1`) se baat karti hai,
purani XML API se nahi.

## Step 0: System kahan se milega

Sage Intacct ka **self-service free trial nahi** hai.

| Raasta | Note |
|---|---|
| Company ka Intacct **sandbox** company | Customers sandbox khareed sakte hain |
| **Sage Intacct Marketplace Partner / developer program** | Developer sandbox milta hai; apply karna padta hai (paid ho sakta hai) |
| Kisi Intacct customer ka sandbox | Unki permission + admin |

**Production company par test mat karo.**

## Step 1: App register karo (developer portal)

Sage developer portal (<https://developer.sage.com/intacct/>) par login karke ek application
banao. Client **ID** aur **secret** copy karo.

## Step 2: Company me app allow karo (Intacct admin)

Intacct me: *Company > Company Info > Security* (ya *Setup > Company > Security*) →
**Authorized client applications** me Step 1 ka client id add karo.

## Step 3: Web Services user

*Company > Admin > Web Services users* me ek user banao (ya maujood use karo), permissions:
Accounts Receivable, Accounts Payable, Inventory, General Ledger, Purchasing, Order Entry — *read*.

Username ka format `user@COMPANYID` hai. Kuch sources multi-entity ke liye `user@COMPANYID|ENTITY`
bhi likhte hain — pehle bina entity ke try karo.

## Step 4: Env set karo (PowerShell)

```powershell
$env:INTACCT_AUTH__TYPE = "oauth2_client_credentials"
$env:INTACCT_AUTH__TOKEN_URL = "https://api.intacct.com/ia/api/v1/oauth2/token"
$env:INTACCT_AUTH__CLIENT_ID = "..."
$env:INTACCT_AUTH__CLIENT_SECRET = "..."
$env:INTACCT_AUTH__EXTRA_PARAMS = '{"username": "wsuser@COMPANYID"}'
# multi-entity company me ek entity chuni ho to:
# $env:INTACCT_ENTITY_ID = "..."
```

Token check:

```powershell
Invoke-RestMethod -Method Post $env:INTACCT_AUTH__TOKEN_URL -Body @{
  grant_type = "client_credentials"; client_id = $env:INTACCT_AUTH__CLIENT_ID;
  client_secret = $env:INTACCT_AUTH__CLIENT_SECRET; username = "wsuser@COMPANYID" }
```

`access_token` aana chahiye. Error aaye to pura message bhejo — library ka token request format
(username body me) bhi isi se pakka hoga.

## Step 5: Smoke test

```powershell
python apptesting/common/readonly_smoke_test.py sage_intacct
```

## Kya dekhna hai

- Lists sirf mapped fields laati hain, `get` sab fields — isliye A2 WARN kam aane chahiye; jo aaye
  wo field naam galat ho sakta hai.
- Record id system `key` hai; screen par dikhne wala id `raw["id"]` me.
- Native query ka format bhi check karo:

```powershell
python -c "from py_erp_bridge import ERPClient, config_from_env; erp = ERPClient('sage_intacct', config_from_env('INTACCT')); print(erp.execute('query', body={'object': 'accounts-receivable/customer', 'fields': ['id', 'name'], 'size': 3})); erp.close()"
```

Pura output chat me bhejo. Writes sandbox confirm hone ke baad.
