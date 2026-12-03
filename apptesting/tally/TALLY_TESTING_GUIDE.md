# TallyPrime local testing guide (Hinglish)

Script: [tally_test.py](tally_test.py)

TallyPrime Windows app hai (Docker nahi). **Educational mode** free hai aur license nahi maangta.
Library Tally se **XML over HTTP** (port 9000) baat karti hai; Tally ka koi login/API key nahi hota.

> Menu ke naam TallyPrime release ke hisaab se thode alag ho sakte hain. Neeche jo likha hai wahan
> na mile to *F1 (Help)* me "Settings" dhoondo, ya Tally ki help site dekho.

## Step 1: TallyPrime install karo

1. <https://tallysolutions.com/download/> se TallyPrime download karo aur install karo
   (default folder theek hai).
2. Pehli baar kholne par license screen aayegi: **Work in Educational Mode** chuno.

Educational mode ki limit jo test ko lagti hai: voucher sirf mahine ki **1, 2 aur 31** tareekh par
ban sakte hain. Isliye script default me is mahine ki 1 tareekh use karti hai.

## Step 2: Test company banao

*Create Company* (ya `Alt+K` > *Create*):

| Field | Value |
|---|---|
| Company name | `PyERP Test Co` |
| Country / State | India / Maharashtra |
| Financial year beginning | `1-Apr-2026` (aaj ki date jis FY me hai) |
| Books beginning | `1-Apr-2026` |

Baaki default rehne do; `Ctrl+A` se save. "Maintain inventory" on rehna chahiye (default on hai).
GST abhi enable mat karo.

> Alag test company hi use karo. Library delete nahi karti, aur script har run me naye records
> banati hai.

## Step 3: XML server on karo (port 9000)

*F1 (Help) > Settings > Connectivity > Client/Server configuration* (purane release me
*F1 > Settings > Advanced Configuration*):

- TallyPrime is acting as: **Both** (ya Server)
- Enable ODBC: **Yes**
- Port: **9000**

Save karo aur TallyPrime **band karke dobara kholo**, company bhi khol do. Windows Firewall puche to
sirf *Private network* allow karo. Is port par koi password nahi hota, isliye ise network par
expose mat karo.

Server chal raha hai ya nahi, check karo:

**PowerShell:**

```powershell
(Invoke-WebRequest http://localhost:9000 -UseBasicParsing).Content
# jawab: <RESPONSE>TallyPrime Server is Running</RESPONSE>
```

Company khuli hai ya nahi (yahi request library ka health check bhejti hai):

```powershell
$body = @'
<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>
<ID>Companies</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
</STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="Companies" ISMODIFY="No"><TYPE>Company</TYPE>
<NATIVEMETHOD>NAME</NATIVEMETHOD></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>
'@
(Invoke-WebRequest http://localhost:9000 -Method Post -Body $body -ContentType "text/xml" -UseBasicParsing).Content
# jawab me <COMPANY NAME="PyERP Test Co"> hona chahiye
```

**Git Bash:**

```bash
curl -s http://localhost:9000
curl -s -X POST http://localhost:9000 -H 'Content-Type: text/xml' --data-binary \
  '<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE><ID>Companies</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME="Companies" ISMODIFY="No"><TYPE>Company</TYPE><NATIVEMETHOD>NAME</NATIVEMETHOD></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>'
```

## Step 4: Test chalao

Library ke folder (repo root) se, venv active karke. TallyPrime khula rehna chahiye.

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
.\.venv\Scripts\Activate.ps1

$env:TALLY_COMPANY = "PyERP Test Co"        # Tally me company ka exact naam
# $env:TALLY_VOUCHER_DATE = "20261201"      # optional; 1/2/31 tareekh, company ke FY me
python apptesting\tally\tally_test.py
```

Optional: `$env:VERBOSE = "1"` se failure par poora traceback dikhega.

Run ke baad Tally me dekh sakte ho: *Display More Reports > Day Book* (voucher date par), aur
*Chart of Accounts > Ledgers* me `PYERP-TEST ...` ledgers.

## Script kya check karti hai

| Test | Kya |
|---|---|
| A1–A2 | Connection, saari entities read, default groups |
| B1–B2 | Customer (ledger) create, address `LEDMAILINGDETAILS.LIST` se, saare fields wapas aate hain, alter, rename mana |
| B3 | Same naam se dobara create → `ConflictError` (Tally khud overwrite kar deta hai); missing customer update → `NotFoundError` |
| B4–B6 | Vendor, Sales/Expense ledgers, bulk create, unit + stock item + opening stock (inventory quantity) |
| C1–C3 | Sales, Receipt, Journal voucher import; `invoices` / `payments` / `financial_records` me wahi voucher (MASTERID) milta hai, aur voucher types mix nahi hote |
| C4 | Unbalanced voucher library rokti hai; galat ledger par Tally ka error (HTTP 200 ke andar) pakda jata hai |
| D1–D3 | Local filter, ek hi page, sort mana, galat date format, missing record, galat parent group, **galat company par error** (kisi aur company ka data nahi) |
| E1 | Async parallel; incremental sync mana (Tally me modified field nahi) |

Pehle run (12/16) me 4 library bug mile aur fix hue; details `docs/providers/tally.md` me.
Address (`region`/`postal_code`/`country`) seedha nahi likh sakte: Tally inhe
`LEDMAILINGDETAILS.LIST` se nikalta hai, aur `APPLICABLEFROM` ke bina chupchaap drop karta hai.

## Reset

Library delete nahi karti. Sab saaf karna ho to company hi delete karo: *Alt+K > Alter* > company
chuno > `Alt+D`, phir Step 2 se dobara.

## Dhyan do

- TallyPrime aur company **khuli** honi chahiye; band ho to connection error aata hai.
- Har run naye naam banata hai (`PYERP-TEST ... <time>`), isliye dobara chala sakte ho.
- Voucher date galat ho (FY se bahar, ya Educational me 1/2/31 ke alawa) to C1–C3 Tally ke error
  ke saath fail honge; `TALLY_VOUCHER_DATE` set karo.
