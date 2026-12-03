# Infor CloudSuite (M3) testing guide (Hinglish)

Script: [../common/readonly_smoke_test.py](../common/readonly_smoke_test.py) (sirf read).
Library docs: [docs/providers/infor.md](../../docs/providers/infor.md).

Status: 🚫 abhi tak live test nahi hua. Sirf mock tests: `pytest -k infor`.

Library sirf **Infor M3** (CloudSuite Industrial Enterprise / Distribution / Fashion etc. jo M3 par
chalte hain) ke liye hai, ION API Gateway ke `m3api-rest/v2/execute` se. **LN aur SyteLine (CSI)**
alag API hain, unpar ye test nahi chalega.

## Step 0: System kahan se milega

Infor ka **free trial nahi** hai.

| Raasta | Note |
|---|---|
| Company ka Infor CloudSuite **TST / TRN tenant** | Sabse aasaan |
| Infor partner ka demo tenant | Partner program |
| Kisi M3 customer ka test tenant | Unki permission + admin |

**PRD tenant par test mat karo.**

## Step 1: Backend Service app aur .ionapi file

Infor OS portal (Ming.le) me, admin role ke saath:

1. **ION API > Authorized Apps > Add**
2. Type: **Backend Service**, name `py-erp-bridge-test`, save.
3. Usi app par **Download Credentials** → *Create Service Account* ✔ → user chuno (jiske M3
   rights hain) → download. Ek `.ionapi` file milegi.

File me `ti`, `ci`, `cs`, `iu`, `pu`, `ot`, `saak`, `sask` hone chahiye. Library inme se koi missing
ho to saaf error deti hai.

> `.ionapi` file password jaisi hai. `*.ionapi` gitignore me hai; phir bhi repo ke bahar rakho.

## Step 2: M3 authority

Service account ke M3 user ko in MI programs par authority chahiye (read): `CRS610MI`
(customers), `CRS620MI` (suppliers), `MMS200MI` (items), `OIS100MI` (sales orders), `PPS200MI`
(purchase orders). Exact transactions [capabilities](../../docs/capabilities.md) me.

## Step 3: Pehle ION API Swagger me ek call

Infor OS > **ION API > Available APIs > M3** > Swagger UI me `CRS610MI/LstByNumber` chala ke
dekho ki data aata hai. Library ka request format third-party guides se liya gaya hai, isliye
Swagger ka request / response copy karke bhejo — usse compare karenge.

## Step 4: Env (PowerShell) aur smoke test

```powershell
$env:INFOR_IONAPI_FILE = "C:\keys\py-erp-bridge-test.ionapi"
$env:INFOR_CONO = "100"   # M3 company (optional, warna user ka default)
$env:INFOR_DIVI = "AAA"   # division (optional)
python apptesting/common/readonly_smoke_test.py infor
```

Kisi bhi MI transaction ko seedha bhi chala sakte ho. List/Get ke liye `read_only=True` zaroor do;
uske bina library use write transaction maanti hai:

```powershell
python -c "from py_erp_bridge import ERPClient; from py_erp_bridge.providers.infor import load_ionapi; import os; erp = ERPClient('infor', load_ionapi(os.environ['INFOR_IONAPI_FILE'])); print(erp.execute('mi', program='CRS610MI', transaction='LstByNumber', record={}, read_only=True)); erp.close()"
```

## Kya dekhna hai

- M3 lists paging nahi karti; `max_records` (default 10,000) se zyada ho to library error deti hai,
  truncate nahi karti.
- Filters sirf list transaction ke input fields par equality hain; baaki filters `UnsupportedOperationError`.
- Pura output aur Step 3 ka Swagger request/response chat me bhejo.
