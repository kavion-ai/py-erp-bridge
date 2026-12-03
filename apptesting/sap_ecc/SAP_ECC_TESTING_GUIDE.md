# SAP ECC (RFC) testing guide (Hinglish)

Script: [../common/readonly_smoke_test.py](../common/readonly_smoke_test.py) (sirf read).
Library docs: [docs/providers/sap_ecc.md](../../docs/providers/sap_ecc.md),
[docs/sap-rfc.md](../../docs/sap-rfc.md).

Status: 🚫 abhi tak live test nahi hua. Sirf mock tests (fake RFC connection): `pytest -k ecc`.

ECC HTTP nahi, **RFC** protocol use karta hai. Iske liye do cheezein chahiye:

1. **SAP NW RFC SDK** (C library) — SAP Support Portal se download, **S-user** chahiye.
2. **PyRFC** (`pyrfc` Python package) — SDK ke upar. SAP ne PyRFC 28 May 2026 ko archive kar diya
   aur ab maintain nahi karta ([docs/sap-rfc.md](../../docs/sap-rfc.md)). Library apna connection
   factory bhi accept karti hai, agar company ke paas koi doosra RFC client ho.

## Step 0: System kahan se milega

| Raasta | Kya test hoga | Note |
|---|---|---|
| Company ka ECC **DEV / QAS** system | Sab (customers, vendors, materials, orders) | Sabse sahi. Basis team se RFC user + network access |
| SAP partner / customer ka sandbox | Sab | Unki permission |
| **ABAP Platform Trial** (Docker, free) | Sirf RFC connection + `RFC_READ_TABLE` | ECC nahi hai: KNA1/LFA1/VBAK jaise business tables nahi hote. Bahut bhaari (RAM 16 GB+, disk ~100 GB) |

S-user ke bina NW RFC SDK nahi milta, isliye free raasta practically band hai. **Production
(PRD) par test mat karo** — `RFC_READ_TABLE` badi tables par system ko slow kar sakta hai.

## Step 1: RFC user (Basis team)

- SU01 me user type **System** ya **Communications**
- Authorizations: `S_RFC` (function groups: `SDTX` for RFC_READ_TABLE, `SYST`, aur BAPIs ke
  groups), `S_TABU_NAM` / `S_TABU_DIS` (KNA1, LFA1, MARA, MARD, VBAK, VBAP, EKKO, EKPO, VBRK, BKPF...)
- Gateway port `33NN` (NN = system number) tumhari machine se reachable ho (VPN / firewall)

Connection check (PowerShell):

```powershell
Test-NetConnection sap-dev.company.local -Port 3300   # 33 + system number
```

## Step 2: NW RFC SDK + PyRFC install

Ye repo install steps nahi deta (SDK SAP ka licensed software hai). Aam tareeka (PyRFC ke purane
README ke hisaab se; apne SDK version ke notes zaroor padho):

```powershell
# SDK unzip kiya, jaise C:\nwrfcsdk
$env:SAPNWRFC_HOME = "C:\nwrfcsdk"
$env:PATH = "C:\nwrfcsdk\lib;$env:PATH"
pip install pyrfc
python -c "import pyrfc; print(pyrfc.__version__)"
```

PyRFC archived hai, isliye naye Python version ke liye wheel na mile to Python 3.11 venv try karo.
Phir sabse simple RFC call:

```powershell
python -c "from py_erp_bridge import ERPClient, config_from_env; erp = ERPClient('sap_ecc', config_from_env('ECC')); print(erp.execute('call', function='STFC_CONNECTION', params={'REQUTEXT': 'hello'})); erp.close()"
```

`nwrfcsdk/` folder gitignore me hai.

## Step 3: Env (PowerShell)

SAP GUI logon entry se values:

```powershell
$env:ECC_RFC__ASHOST = "sap-dev.company.local"
$env:ECC_RFC__SYSNR = "00"
$env:ECC_RFC__CLIENT = "100"
$env:ECC_RFC__USER = "..."
$env:ECC_RFC__PASSWD = "..."
```

Load balancing (message server) wale system me `ECC_RFC__MSHOST`, `ECC_RFC__SYSID`,
`ECC_RFC__GROUP` (zaroorat ho to `ECC_RFC__MSSERV`) use karo.

## Step 4: Smoke test

```powershell
python apptesting/common/readonly_smoke_test.py sap_ecc
```

- Sorting ECC par nahi hai (RFC_READ_TABLE), isliye A5 me koi filter `UnsupportedOperationError`
  de to wo expected ho sakta hai.
- `DATA_BUFFER_EXCEEDED` error = table ki row 512 characters se lambi; [docs/sap-rfc.md](../../docs/sap-rfc.md)
  me apna table reader lagane ka tareeka hai.

## Kya bhejna hai

Pura output. Writes (BAPIs: sales order, purchase order) DEV system confirm hone ke baad alag script
se, aur sirf Basis team ki permission ke saath.
