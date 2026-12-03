# py-erp-bridge local me kaise install karein (Hinglish)

Library abhi PyPI par publish nahi hai, isliye `pip install py-erp-bridge` nahi chalega.
Local folder se install karna padega. Library ka folder:

```
C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
```

Zaroorat: **Python 3.11 ya naya** (`python --version` se check karo). Saare commands PowerShell ke hain.

> `Activate.ps1` par "running scripts is disabled" error aaye to ek baar yeh chalao:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

---

## Tareeka 1: Library ke apne folder me (testing / development)

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
.\.venv\Scripts\Activate.ps1        # .venv nahi hai to pehle: python -m venv .venv
pip install -e ".[dev]"
```

`".[dev]"` ka matlab:

| Hissa | Matlab |
|---|---|
| `-e` | **editable** install: `src/` me code badloge to dobara install nahi karna padega |
| `.` | **current folder** (jahan `pyproject.toml` hai) |
| `[dev]` | extra tools bhi do: pytest, ruff, mypy (sirf library chahiye to `pip install -e .`) |

Isi liye `".[dev]"` sirf tab chalta hai jab aap **library ke folder ke andar** ho.

---

## Tareeka 2: Kisi doosre folder / project se install karna

`.` ki jagah library ke folder ka **poora path** likho. `[dev]` path ke end me lagta hai, aur
pura cheez **double quotes** me rakho (PowerShell `[ ]` ko alag samajhta hai):

```powershell
cd C:\path\to\mera-project
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Sirf library (normal use ke liye yahi kaafi hai)
pip install -e "C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge"

# Library + dev tools (pytest, ruff, mypy)
pip install -e "C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge[dev]"
```

Relative path bhi chalta hai. Jaise agar aapka project `new-lib\mera-project` me hai:

```powershell
pip install -e "..\py-erp-bridge"
pip install -e "..\py-erp-bridge[dev]"
```

> **Dhyan do:** naya venv ho to library usi venv me install hogi jo **abhi active** hai.
> Har project ka apna venv hota hai, isliye har project me ek baar install karna hai.

`requirements.txt` me likhna ho to:

```
-e C:/Users/asif.khan/Documents/github/new-lib/py-erp-bridge
```

---

## Install check karo

```powershell
python -c "import py_erp_bridge; print('OK', py_erp_bridge.__file__)"
pip show py-erp-bridge
```

`OK ...\py-erp-bridge\src\py_erp_bridge\__init__.py` dikhe to install sahi hai.

---

## Test chalao

Library ke folder me (Tareeka 1 ke baad):

```powershell
pytest -k s4hana                                   # mock tests, internet nahi chahiye
$env:SAP_API_KEY = "<aapki key>"
python apptesting\sap_provider\s4hana_sandbox_test.py           # real SAP sandbox
```

Doosre folder se SAP test script chalani ho to uska poora path do:

```powershell
$env:SAP_API_KEY = "<aapki key>"
python C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge\apptesting\sap_provider\s4hana_sandbox_test.py
```

Apne code me:

```python
from py_erp_bridge import ERPClient
```

---

## Tareeka 3: Wheel file banao (doosre computer / team ke liye)

```powershell
cd C:\Users\asif.khan\Documents\github\new-lib\py-erp-bridge
pip install build
python -m build            # dist\ folder me .whl file banegi
dir dist                   # file ka exact naam dekho
```

Windows par pip `*` wildcard nahi samajhta, isliye file ka **poora naam** likho
(version aapke build ke hisaab se alag hoga):

```powershell
pip install "dist\py_erp_bridge-0.1.0-py3-none-any.whl"
pip install "dist\py_erp_bridge-0.1.0-py3-none-any.whl[dev]"    # dev tools ke saath
```

Yeh `.whl` file kisi ko bhi bhej sakte ho; woh apne venv me isi command se install kar lega.
Wheel **editable nahi** hota: code badla to dobara build + install karna padega.

---

## Common problems

| Error | Fix |
|---|---|
| `does not appear to be a Python project` | Galat folder ya path. Path me `pyproject.toml` hona chahiye |
| `ModuleNotFoundError: No module named 'py_erp_bridge'` | Galat venv active hai. Wahi venv activate karo jisme install kiya |
| `requires a different Python` | Python 3.11+ install karo |
| `[dev]` ke saath ajeeb error | Path + `[dev]` ko double quotes me rakho |
| Uninstall karna ho | `pip uninstall py-erp-bridge` |
