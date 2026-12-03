# Oracle Fusion Cloud ERP testing guide (Hinglish)

Script: [../common/readonly_smoke_test.py](../common/readonly_smoke_test.py) (sirf read).
Library docs: [docs/providers/oracle_fusion.md](../../docs/providers/oracle_fusion.md).

Status: 🚫 abhi tak live test nahi hua. Sirf mock tests: `pytest -k fusion`.

## Step 0: System kahan se milega

Oracle Fusion ERP ka **free trial nahi** hai. **Oracle Cloud Free Tier** (cloud.oracle.com) me
sirf infrastructure (VM, database) hai, Fusion Applications nahi.

| Raasta | Note |
|---|---|
| Company ka Fusion **test / dev pod** (`xxxx-test.fa.ocs.oraclecloud.com`) | Sabse aasaan |
| Oracle partner (OPN) ka demo environment | Partner hona padta hai |
| Kisi Fusion customer ka test pod | Unki permission + unka admin |

**Production pod par test mat karo.**

## Step 1: Integration user

Fusion admin (*Security Console*) se ek user banwao, roles ke saath jo in REST resources ko
**read** kar sakein:

| Library entity | REST resource (library ka assumption) |
|---|---|
| customers | `crmRestApi/.../accounts` |
| vendors | `fscmRestApi/.../suppliers` |
| products | `fscmRestApi/.../itemsV2` |
| inventory | `fscmRestApi/.../inventoryOnhandBalances` |
| sales_orders | `fscmRestApi/.../salesOrdersForOrderHub` |
| purchase_orders | `fscmRestApi/.../purchaseOrders` |
| invoices | `fscmRestApi/.../receivablesInvoices` |
| payments | `fscmRestApi/.../payablesPayments` |
| employees | `hcmRestApi/.../workers` |
| financial_records | `fscmRestApi/.../journalBatches` |

(`...` = `resources/11.13.18.05`, config `version` se badal sakte ho.)

Sahi naam [capabilities](../../docs/capabilities.md) me hain. Inme se kai **unconfirmed** hain —
isi test ka kaam hai ye pakka karna.

Data access bhi chahiye (business unit / ledger), warna list khaali aayegi.

## Step 2: URL

Fusion login URL ka host: `https://xxxx.fa.ocs.oraclecloud.com` (path ke bina).

## Step 3: Pehle browser / PowerShell se check

```powershell
$env:FUSION_BASE_URL = "https://xxxx.fa.ocs.oraclecloud.com"
$env:FUSION_AUTH__TYPE = "basic"
$env:FUSION_AUTH__USERNAME = "..."
$env:FUSION_AUTH__PASSWORD = "..."
$pair = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("$($env:FUSION_AUTH__USERNAME):$($env:FUSION_AUTH__PASSWORD)"))
Invoke-RestMethod "$env:FUSION_BASE_URL/fscmRestApi/resources/11.13.18.05/suppliers?limit=1" `
  -Headers @{ Authorization = "Basic $pair" } | ConvertTo-Json -Depth 4
```

`items` ke saath JSON aana chahiye. 401 = user/password; 403 = role nahi; 404 = resource ka naam
ya version galat (wahi library ka bug hoga, output bhejo).

SSO-only users par basic auth nahi chalta; tab OAuth (identity domain me confidential app) chahiye —
[docs](../../docs/providers/oracle_fusion.md) dekho.

## Step 4: describe se field names pakke karo

```powershell
python -c "from py_erp_bridge import ERPClient, config_from_env; erp = ERPClient('oracle_fusion', config_from_env('FUSION')); import json; print(json.dumps(erp.execute('describe', entity='vendors'), indent=1)[:3000]); erp.close()"
```

Har entity (`customers`, `products`, ...) ke liye chala sakte ho. Isse attributes ki list milti hai.

## Step 5: Smoke test

```powershell
python apptesting/common/readonly_smoke_test.py oracle_fusion
```

## Kya bhejna hai

- Pura output, khaaskar A2 me kaunsi entity FAIL hui (404 = resource naam galat) aur WARN me kaunse
  fields nahi mile.
- Step 4 ka `describe` output un entities ka jo fail huin.

Writes (create/update) test pod confirm hone ke baad alag script se.
