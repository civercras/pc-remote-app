"""Microsoft Store: mete dist/app/Couchpad en un paquete MSIX (dist/Couchpad-Store.msix), sin firmar: lo firma Microsoft."""
import glob
import json
import re
import shutil
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

root = Path(__file__).resolve().parent.parent
pkg = root / "dist" / "store"
VERSION = re.search(r'^VERSION = "(.*)"', (root / "server.py").read_text(encoding="utf-8"), re.M).group(1)


def assets(out):
    icon = Image.open(root / "icon.png").convert("RGBA")

    def save(name, w, h, k):
        s = round(min(w, h) * k)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        im.alpha_composite(icon.resize((s, s), Image.LANCZOS), ((w - s) // 2, (h - s) // 2))
        im.save(out / name)
    out.mkdir(parents=True)
    for sc in (100, 125, 150, 200, 400):
        f = sc / 100
        save(f"Square44x44Logo.scale-{sc}.png", round(44 * f), round(44 * f), 1)
        save(f"Square150x150Logo.scale-{sc}.png", round(150 * f), round(150 * f), .56)
        save(f"Wide310x150Logo.scale-{sc}.png", round(310 * f), round(150 * f), .56)
        save(f"StoreLogo.scale-{sc}.png", round(50 * f), round(50 * f), 1)
    for px in (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 256):
        for kind in ("", "_altform-unplated", "_altform-lightunplated"):
            save(f"Square44x44Logo.targetsize-{px}{kind}.png", px, px, 1)


def kit(name):
    found = sorted(glob.glob(rf"C:\Program Files (x86)\Windows Kits\10\bin\10.*\x64\{name}"))
    return found[-1]


def main():
    ident = json.loads((root / "store" / "identity.json").read_text(encoding="utf-8"))
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(root / "dist" / "app" / "Couchpad", pkg)
    assets(pkg / "Assets")
    version = ".".join((VERSION.split(".") + ["0", "0"])[:3]) + ".0"      # la cuarta cifra es de la Store
    m = (root / "store" / "AppxManifest.xml").read_text(encoding="utf-8")
    for k, v in (("@NAME@", ident["name"]), ("@PUBLISHER@", ident["publisher"]),
                 ("@PUBLISHER_DISPLAY@", ident["publisher_display_name"]), ("@VERSION@", version)):
        m = m.replace(k, escape(v, {'"': "&quot;"}))
    (pkg / "AppxManifest.xml").write_text(m, encoding="utf-8")
    cfg = root / "dist" / "priconfig.xml"
    pri = kit("makepri.exe")
    subprocess.run([pri, "createconfig", "/cf", str(cfg), "/dq", "en-us", "/pv", "10.0.0", "/o"], check=True)
    subprocess.run([pri, "new", "/pr", str(pkg), "/cf", str(cfg), "/of", str(pkg / "resources.pri"), "/mn", str(pkg / "AppxManifest.xml"), "/o"], check=True)
    out = root / "dist" / "Couchpad-Store.msix"
    subprocess.run([kit("makeappx.exe"), "pack", "/d", str(pkg), "/p", str(out), "/o"], check=True)
    print(out, version, round(out.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
