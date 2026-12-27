"""Ficha del .exe (nombre, autor y versión): es lo que enseñan Windows, el Administrador de tareas y los avisos."""
import re
from pathlib import Path

root = Path(__file__).resolve().parent.parent
v = re.search(r'^VERSION = "(.*)"', (root / "server.py").read_text(encoding="utf-8"), re.M).group(1)
n = (tuple(int(x) for x in v.split(".")) + (0, 0, 0, 0))[:4]
fields = {"CompanyName": "Pablo Grasa", "FileDescription": "Couchpad", "FileVersion": v, "InternalName": "Couchpad",
          "LegalCopyright": "© 2026 Pablo Grasa · MIT", "OriginalFilename": "Couchpad.exe", "ProductName": "Couchpad", "ProductVersion": v}
strings = ", ".join(f"StringStruct({k!r}, {x!r})" for k, x in fields.items())
(root / "version_info.txt").write_text(
    f"VSVersionInfo(ffi=FixedFileInfo(filevers={n}, prodvers={n}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
    f"  kids=[StringFileInfo([StringTable('040904B0', [{strings}])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n",
    encoding="utf-8")
print(v)
