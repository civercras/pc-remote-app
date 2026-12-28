"""Prueba en Windows (GitHub Actions) del paquete de Microsoft Store: lo firma con un certificado de usar y tirar, lo instala y lo usa."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from store_package import kit, root

import mss
import mss.tools

OUT = root / "smoke"
OUT.mkdir(exist_ok=True)
ident = json.loads((root / "store" / "identity.json").read_text(encoding="utf-8"))
B = "http://127.0.0.1:8765"
LINES, bad = [], []


def check(name, ok, extra=""):
    LINES.append(f"{'OK' if ok else 'FALLO'} [Store] {name} {extra}")
    print(LINES[-1], flush=True)
    if not ok:
        bad.append(name)


def ps(cmd):
    env = {k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}      # la de pwsh confunde a Windows PowerShell
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "$ProgressPreference='SilentlyContinue'; " + cmd], capture_output=True, text=True, errors="replace", env=env)
    if r.returncode or r.stderr.strip():
        LINES.append("     PowerShell: " + " ".join(r.stderr.split())[:700])
        print(LINES[-1])
    return r.stdout.strip()


def call(path, post=False, headers=None):
    try:
        req = urllib.request.Request(B + path, method="POST" if post else "GET", headers=headers or {})
        with urllib.request.urlopen(req, timeout=3) as r:
            return r.read()
    except Exception:
        return None


def until(f, t=30):
    end = time.time() + t
    while time.time() < end:
        r = f()
        if r:
            return r
        time.sleep(0.5)


def shot(name):
    with mss.mss() as s:
        im = s.grab(s.monitors[1])
        mss.tools.to_png(im.rgb, im.size, output=str(OUT / f"{name}.png"))


# sin restos de la prueba anterior
call("/local/quit", True, {"X-Couchpad": "1"})
time.sleep(4)
subprocess.run(["taskkill", "/IM", "Couchpad.exe", "/F"], capture_output=True)
un = Path(os.environ["ProgramFiles"]) / "Couchpad" / "unins000.exe"
if un.exists():
    subprocess.run([str(un), "/VERYSILENT", "/SUPPRESSMSGBOXES"])
    time.sleep(5)
shutil.rmtree(Path(os.environ["APPDATA"]) / "Couchpad", ignore_errors=True)
for r in ("Couchpad", "Couchpad mDNS"):
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={r}"], capture_output=True)

signed = root / "dist" / "test.msix"
shutil.copy(root / "dist" / "Couchpad-Store.msix", signed)
pfx, pub = root / "dist" / "test.pfx", ident["publisher"].replace("'", "''")
ps(f"$c = New-SelfSignedCertificate -Type Custom -Subject '{pub}' -KeyUsage DigitalSignature -FriendlyName test "
   "-CertStoreLocation Cert:\\CurrentUser\\My -TextExtension @('2.5.29.37={text}1.3.6.1.5.5.7.3.3','2.5.29.19={text}'); "
   f"$p = ConvertTo-SecureString test -AsPlainText -Force; Export-PfxCertificate -Cert $c -FilePath '{pfx}' -Password $p | Out-Null; "
   f"Import-PfxCertificate -FilePath '{pfx}' -Password $p -CertStoreLocation Cert:\\LocalMachine\\TrustedPeople | Out-Null")
r = subprocess.run([kit("signtool.exe"), "sign", "/fd", "SHA256", "/f", str(pfx), "/p", "test", str(signed)], capture_output=True, text=True)
check("firma de prueba", r.returncode == 0, r.stderr[-300:])
ps(f"Add-AppxPackage -Path '{signed}'")
fam = ps(f"(Get-AppxPackage -Name '{ident['name']}').PackageFamilyName")
check("se instala", bool(fam), fam)
if fam:
    where = ps(f"(Get-AppxPackage -Name '{ident['name']}').InstallLocation")
    data = Path(os.environ["LOCALAPPDATA"]) / "Packages" / fam / "LocalCache" / "Roaming" / "Couchpad"
    subprocess.run(["explorer.exe", f"shell:AppsFolder\\{fam}!Couchpad"])
    p = until(lambda: call("/ping"), 45)
    check("se abre", bool(p), (p or b"").decode()[:160])
    time.sleep(3)
    shot("6-store")
    rules = ps("Get-NetFirewallApplicationFilter -All | Where-Object { $_.Program -like '*WindowsApps*Couchpad.exe' } | "
               "ForEach-Object { $r = $_ | Get-NetFirewallRule; $q = $r | Get-NetFirewallPortFilter; \"$($q.Protocol) $($q.LocalPort) $($r.Profile) $($r.Action)\" }")
    check("reglas de red del paquete", "8765" in rules and "5353" in rules and "Block" not in rules, rules.replace("\n", " | "))
    cfg = data / "config.json"
    check("guarda sus ajustes", cfg.exists(), str(data))
    if cfg.exists():
        k = json.loads(cfg.read_text(encoding="utf-8"))["token"]
        for path in (f"/screen?k={k}&w=640&q=50", "/", "/fonts/instrument-sans-600.woff2"):
            check(path.split("?")[0], len(call(path) or b"") > 5000)
    ps(f"Invoke-CommandInDesktopPackage -PackageFamilyName '{fam}' -AppId Couchpad -Command '{where}\\Couchpad.exe' -Args '--diagnostico'")
    log = data / "couchpad.log"
    read = lambda: log.read_text(encoding="utf-8") if log.exists() else ""
    d = until(lambda: re.search(r"Diagnóstico: (.*)", read()), 30)
    check("inicio con Windows", bool(d) and d.group(1) == "Store=True red=True inicio=[False, True, False]", d.group(1) if d else "sin respuesta")
    check("no toca el registro", "Couchpad" not in subprocess.run(["reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run"], capture_output=True, text=True, errors="replace").stdout)
    check("cierre limpio", call("/local/quit", True, {"X-Couchpad": "1"}) is not None)
    time.sleep(5)
    text = re.sub(r"k=[\w-]+", "k=…", read())
    (OUT / "store.log").write_text(text, encoding="utf-8")
    print(text)
    check("sin errores en el registro", bool(text) and "Traceback" not in text and "No se pudo" not in text)
    ps(f"Get-AppxPackage -Name '{ident['name']}' | Remove-AppxPackage")
    check("se desinstala sin restos", not ps(f"(Get-AppxPackage -Name '{ident['name']}').Name") and not data.exists())
print("\nFALLOS:", bad or "ninguno")
with open(OUT / "result.txt", "a", encoding="utf-8") as f:
    f.write("\n" + "\n".join(LINES))
sys.exit(bool(bad))
