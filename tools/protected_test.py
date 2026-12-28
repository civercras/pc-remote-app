"""Prueba en Windows (GitHub Actions): Couchpad con permisos normales frente a una ventana de administrador."""
import asyncio
import ctypes as ct
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes as w
from pathlib import Path

import aiohttp

OUT = Path("smoke")
OUT.mkdir(exist_ok=True)
EXE = Path("dist/app/Couchpad/Couchpad.exe").resolve()
B = "http://127.0.0.1:8765"
u, k, a = ct.WinDLL("user32"), ct.WinDLL("kernel32", use_last_error=True), ct.WinDLL("advapi32", use_last_error=True)
u.GetForegroundWindow.restype = w.HWND
u.FindWindowW.restype = u.GetShellWindow.restype = w.HWND
u.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
for f in ("SetForegroundWindow", "IsIconic"):
    getattr(u, f).argtypes = [w.HWND]
u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ct.c_int]
u.GetWindowThreadProcessId.argtypes = [w.HWND, ct.POINTER(w.DWORD)]
k.GetCurrentProcess.restype = k.OpenProcess.restype = w.HANDLE
k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ct.POINTER(w.HANDLE)]
a.DuplicateTokenEx.argtypes = [w.HANDLE, w.DWORD, ct.c_void_p, ct.c_int, ct.c_int, ct.POINTER(w.HANDLE)]
a.SetTokenInformation.argtypes = [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD]
a.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ct.POINTER(ct.c_void_p)]
a.CreateProcessWithTokenW.argtypes = [w.HANDLE, w.DWORD, w.LPCWSTR, w.LPWSTR, w.DWORD, ct.c_void_p, w.LPCWSTR, ct.c_void_p, ct.c_void_p]
LINES, bad = [], []


class SI(ct.Structure):
    _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR)] + [(f"n{i}", w.DWORD) for i in range(8)] + \
               [("show", w.WORD), ("c2", w.WORD), ("r2", ct.c_void_p), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]


class PI(ct.Structure):
    _fields_ = [("p", w.HANDLE), ("t", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


def say(kind, name, extra=""):
    LINES.append(f"{kind} [Protegidas] {name} {extra}")
    print(LINES[-1], flush=True)


def check(name, ok, extra=""):
    say("OK" if ok else "FALLO", name, extra)
    if not ok:
        bad.append(name)


def run_medium(cmd):
    """Lanza un programa con los permisos de una app normal, aunque la prueba sea administradora."""
    t, d, sid = w.HANDLE(), w.HANDLE(), ct.c_void_p()
    a.OpenProcessToken(k.GetCurrentProcess(), 0xF01FF, ct.byref(t))
    a.DuplicateTokenEx(t, 0x02000000, None, 2, 1, ct.byref(d))
    a.ConvertStringSidToSidW("S-1-16-8192", ct.byref(sid))
    label = (ct.c_void_p * 2)(sid.value, 0x20)
    if not a.SetTokenInformation(d, 25, label, ct.sizeof(label)):
        say("INFO", "SetTokenInformation", str(ct.get_last_error()))
    si, pi = SI(), PI()
    si.cb = ct.sizeof(SI)
    if not a.CreateProcessWithTokenW(d, 1, None, ct.create_unicode_buffer(cmd), 0, None, str(Path.cwd()), ct.byref(si), ct.byref(pi)):
        say("INFO", "CreateProcessWithTokenW", str(ct.get_last_error()))
    return pi.pid


def level(pid):
    a.GetTokenInformation.argtypes = [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD)]
    a.GetSidSubAuthority.argtypes, a.GetSidSubAuthority.restype = [ct.c_void_p, w.DWORD], ct.POINTER(w.DWORD)
    t, n, buf = w.HANDLE(), w.DWORD(), ct.create_string_buffer(256)
    a.OpenProcessToken(k.OpenProcess(0x1000, False, pid), 8, ct.byref(t))
    a.GetTokenInformation(t, 25, buf, 256, ct.byref(n))
    return hex(a.GetSidSubAuthority(ct.cast(buf, ct.POINTER(ct.c_void_p))[0], 0)[0])


def fg():
    b = ct.create_unicode_buffer(200)
    h = u.GetForegroundWindow()
    u.GetWindowTextW(h, b, 200) if h else None
    return b.value


def pid_of(h):
    p = w.DWORD()
    u.GetWindowThreadProcessId(h, ct.byref(p))
    return p.value


def front(title):
    h = u.FindWindowW(None, title)
    u.keybd_event(0x12, 0, 0, 0)
    u.SetForegroundWindow(h)
    u.keybd_event(0x12, 0, 2, 0)
    time.sleep(1.2)
    return fg()


def cursor():
    p = w.POINT()
    u.GetCursorPos(ct.byref(p))
    return p.x, p.y


WIN = "import tkinter as t; r=t.Tk(); r.title('{0}'); r.geometry('500x300+{1}+120'); r.mainloop()"


async def main():
    subprocess.run(["taskkill", "/IM", "Couchpad.exe", "/F"], capture_output=True)
    time.sleep(1)
    data = Path(os.environ["APPDATA"]) / "Couchpad"                       # sin las preguntas del primer día
    data.mkdir(parents=True, exist_ok=True)
    (data / "config.json").write_text(json.dumps({"port": 8765, "token": "prueba-prueba-prueba", "welcomed": True, "firewall_asked": True}), encoding="utf-8")
    # en un PC normal el Explorador no es administrador; en GitHub sí, así que se cambia por uno normal
    subprocess.run(["reg", "add", r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon", "/v", "AutoRestartShell", "/t", "REG_DWORD", "/d", "0", "/f"], capture_output=True)
    subprocess.run(["taskkill", "/IM", "explorer.exe", "/F"], capture_output=True)
    time.sleep(2)
    # el Explorador no arranca sin administrador en GitHub: una ventana normal hace de escritorio para Windows
    (OUT / "desk.py").write_text("import tkinter as t, ctypes as c\nr=t.Tk(); r.title('Escritorio de prueba'); r.attributes('-toolwindow',1); r.geometry('1000x700+0+0'); r.update()\n"
                                 "h=int(r.wm_frame(),16); c.windll.user32.SetShellWindow.argtypes=[c.c_void_p]; c.windll.user32.SetShellWindow(h); r.mainloop()\n", encoding="utf-8")
    run_medium(f'"{sys.executable}" "{(OUT / "desk.py").resolve()}"')
    time.sleep(4)
    subprocess.Popen([sys.executable, "-c", WIN.format("Protegida", 80)])
    pid = run_medium(f'"{EXE}"')
    run_medium(f'"{sys.executable}" -c "{WIN.format("Normal", 420)}"')
    async with aiohttp.ClientSession() as h:
        up = None
        for _ in range(80):
            try:
                async with h.get(B + "/ping") as r:
                    up = await r.json()
                    break
            except Exception:
                await asyncio.sleep(0.5)
        check("Couchpad arranca", bool(up))
        if not up:
            return
        await asyncio.sleep(2)
        e = u.FindWindowW("Shell_TrayWnd", None)
        say("INFO", "escritorio", str(u.GetShellWindow()))
        say("INFO", "niveles", f"Couchpad {level(up['pid'])}, Protegida {level(pid_of(u.FindWindowW(None, 'Protegida')))}, Normal {level(pid_of(u.FindWindowW(None, 'Normal')))}, Explorador {level(pid_of(e)) if e else '-'}")
        cfg = json.loads((Path(os.environ["APPDATA"]) / "Couchpad" / "config.json").read_text(encoding="utf-8"))
        async with h.ws_connect(f"{B}/ws?k={cfg['token']}&c=prueba") as ws:
            last = {}

            async def listen():
                async for m in ws:
                    d = json.loads(m.data)
                    if d["t"] == "win":
                        last.clear()
                        last.update(d)
            task = asyncio.create_task(listen())

            async def do(**m):
                await ws.send_json(m)
                await asyncio.sleep(1.4)

            async def moves():
                c0 = cursor()
                for _ in range(6):
                    await ws.send_json({"t": "m", "x": 12, "y": 7})
                await asyncio.sleep(0.5)
                await ws.send_json({"t": "m", "x": -40, "y": -20})
                await asyncio.sleep(0.4)
                return cursor() != c0
            # el caso de Pablo: minimizar deja delante una ventana protegida
            front("Protegida")
            check("la normal, delante", front("Normal") == "Normal", fg())
            await asyncio.sleep(0.8)
            check("no la marca como protegida", last.get("lock") is False, str(last))
            await do(t="wnd", a="min")
            check("al minimizar no se queda la protegida", fg() != "Protegida", repr(fg()))
            check("el ratón sigue respondiendo", await moves())
            check("ofrece volver a abrir", last.get("back") is True, str(last))
            await do(t="wnd", a="reopen")
            check("la vuelve a abrir", fg() == "Normal", repr(fg()))
            await asyncio.sleep(0.5)
            check("y el botón vuelve a minimizar", last.get("back") is False, str(last))
            # delante de verdad: se avisa y se puede salir
            check("la protegida, delante", front("Protegida") == "Protegida", fg())
            await asyncio.sleep(0.8)
            check("se avisa al móvil", last.get("lock") is True, str(last))
            say("INFO", "ratón con la protegida delante", str(await moves()))
            await do(t="wnd", a="leave")
            check("se sale de ella", fg() != "Protegida", repr(fg()))
            check("el ratón vuelve", await moves())
            check("vuelve a la última normal", fg() == "Normal", repr(fg()))
            # y si no queda ninguna otra ventana, al escritorio
            subprocess.run(["taskkill", "/FI", "WINDOWTITLE eq Normal", "/F"], capture_output=True)
            await asyncio.sleep(0.5)
            check("solo queda la protegida", front("Protegida") == "Protegida", fg())
            await do(t="wnd", a="leave")
            check("sin más ventanas también se sale", fg() != "Protegida", repr(fg()))
            check("y el ratón vuelve", await moves())
            task.cancel()
        async with h.post(B + "/local/quit", headers={"X-Couchpad": "1"}):
            pass


asyncio.run(main())
log = Path(os.environ["APPDATA"]) / "Couchpad" / "couchpad.log"
(OUT / "protegidas.log").write_text(log.read_text(encoding="utf-8") if log.exists() else "sin registro", encoding="utf-8")
subprocess.run(["taskkill", "/FI", "WINDOWTITLE eq Protegida", "/F"], capture_output=True)
subprocess.run(["taskkill", "/FI", "WINDOWTITLE eq Normal", "/F"], capture_output=True)
subprocess.run(["taskkill", "/FI", "WINDOWTITLE eq Escritorio de prueba", "/F"], capture_output=True)
with open(OUT / "result.txt", "a", encoding="utf-8") as f:
    f.write("\n" + "\n".join(LINES))
sys.exit(bool(bad))
