# Oracle NetSuite testing guide (Hinglish)

Script: [../common/readonly_smoke_test.py](../common/readonly_smoke_test.py) (sirf read, kuch nahi
likhta). Library docs: [docs/providers/netsuite.md](../../docs/providers/netsuite.md).

Status: 🚫 abhi tak live test nahi hua. Sirf mock tests: `pytest -k netsuite`.

## Step 0: System kahan se milega

NetSuite ka **koi free trial ya free developer account nahi** hai. Raaste:

| Raasta | Kya milta hai | Note |
|---|---|---|
| Company ka NetSuite **sandbox** account | Production ki copy, alag account id (`1234567_SB1`) | Sabse aasaan, agar company NetSuite use karti hai |
| **SuiteCloud Developer Network (SDN)** | Partner program, development account | Paid membership, Oracle se apply karna |
| Kisi NetSuite customer / partner ke saath | Unka sandbox | Unki permission aur unka admin chahiye |

**Production account par test mat karo.** Script read-only hai, phir bhi pehle sandbox.

## Step 1: Features on karo (admin)

*Setup > Company > Enable Features > SuiteCloud* tab:

- **REST Web Services** ✔
- **OAuth 2.0** ✔
- **SuiteAnalytics Workbook** ✔ (SuiteQL ke liye)

Save.

## Step 2: Role aur user

Ek integration role banao (*Setup > Users/Roles > Manage Roles > New*), permissions:

- Setup: **Log in using OAuth 2.0 Access Tokens**, **REST Web Services**
- Lists: Customers, Vendors, Items, Employees — *View*
- Transactions: Sales Order, Purchase Order, Invoice, Customer Payment — *View*
- Certificate mapping karne wale ke paas: **OAuth 2.0 Authorized Applications Management**

Ye role ek user ko assign karo.

## Step 3: Integration record (client id)

*Setup > Integration > Manage Integrations > New*:

- Name: `py-erp-bridge-test`
- Authentication: sirf **Client Credentials (Machine to Machine) Grant** ✔, scope **REST Web
  Services** ✔ (Token-based auth aur Authorization code band)
- Save → **Client ID** turant copy karo (dobara nahi dikhta) → `NETSUITE_AUTH__CLIENT_ID`

## Step 4: Certificate (key pair) banao aur map karo

Library JWT ko apni **private key** se sign karti hai; NetSuite ko **certificate** dete hain.
Git Bash me (OpenSSL Git ke saath aata hai):

```bash
openssl req -new -x509 -newkey rsa:3072 -nodes -days 365 \
  -keyout netsuite_private.pem -out netsuite_cert.pem -subj "/CN=py-erp-bridge-test"
```

`*.pem` gitignore me hai; phir bhi in files ko repo ke bahar rakho.

*Setup > Integration > Manage Authentication > OAuth 2.0 Client Credentials (M2M) Setup > Create
New*:

- Entity: Step 2 wala user, Role: integration role, Application: `py-erp-bridge-test`
- Certificate: `netsuite_cert.pem` upload
- Save → **Certificate ID** copy → `NETSUITE_AUTH__KEY_ID`

> Sandbox refresh hone par ye mapping mit jaati hai; dobara karni padti hai.

## Step 5: Account id aur URL

*Setup > Company > Company Information > Company URLs* → **SuiteTalk (SOAP and REST web
services)**, jaise `https://1234567-sb1.suitetalk.api.netsuite.com`.

## Step 6: Env set karo (PowerShell)

```powershell
pip install -e ".[dev]"     # jwt extra dev me shamil hai
$acct = "https://1234567-sb1.suitetalk.api.netsuite.com"
$env:NETSUITE_BASE_URL = $acct
$env:NETSUITE_AUTH__TYPE = "oauth2_jwt_assertion"
$env:NETSUITE_AUTH__TOKEN_URL = "$acct/services/rest/auth/oauth2/v1/token"
$env:NETSUITE_AUTH__CLIENT_ID = "..."
$env:NETSUITE_AUTH__KEY_ID = "..."
$env:NETSUITE_AUTH__ALGORITHM = "PS256"
$env:NETSUITE_AUTH__SCOPES = '["rest_webservices"]'
$env:NETSUITE_AUTH__PRIVATE_KEY = Get-Content -Raw C:\keys\netsuite_private.pem
```

## Step 7: Chalao

```powershell
python apptesting/common/readonly_smoke_test.py netsuite
```

Lists har record ka alag GET karti hain (default concurrency 4), isliye pehli baar thoda slow hoga.

Iske baad SuiteQL alag se check karo:

```powershell
python -c "from py_erp_bridge import ERPClient, config_from_env; erp = ERPClient('netsuite', config_from_env('NETSUITE')); print(erp.execute('suiteql', query='SELECT id, companyname FROM customer', limit=3)); erp.close()"
```

## Common errors

| Error | Matlab |
|---|---|
| `invalid_client` / `invalid_grant` token par | client id galat, certificate map nahi, ya `KEY_ID` galat |
| `Invalid login attempt` | role par "Log in using OAuth 2.0 Access Tokens" nahi |
| 403 kisi record par | role me us record type ki View permission nahi |
| `PS256` error | `NETSUITE_AUTH__ALGORITHM=RS256` try karo |

## Kya dekhna hai

- A2 WARN me jo fields "raw me nahi mile" — NetSuite khaali fields bhejta hi nahi, isliye 2–3
  records me check karo ki field naam sach me galat hai ya sirf khaali hai.
- Pura output chat me bhejo. Writes (create/update/delete) ka test sandbox milne ke baad alag
  script se karenge.
