"""Prueba en Windows (GitHub Actions): instala Couchpad, lo usa como lo haría un móvil y lo cierra."""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import aiohttp
import mss
import mss.tools

OUT = Path("smoke")
OUT.mkdir(exist_ok=True)
DATA = Path(os.environ["APPDATA"]) / "Couchpad"
EXE = Path(os.environ["ProgramFiles"]) / "Couchpad" / "Couchpad.exe"
B = "http://127.0.0.1:8765"
bad = []
LINES = []


def check(name, ok, extra=""):
    print(("OK   " if ok else "FALLO"), name, extra, flush=True)
    LINES.append(f"{'OK' if ok else 'FALLO'} {name} {extra}")
    if not ok:
        bad.append(name)


def shot(name):
    with mss.mss() as s:
        im = s.grab(s.monitors[1])
        mss.tools.to_png(im.rgb, im.size, output=str(OUT / f"{name}.png"))


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True, errors="replace")


async def until(f, t=25):
    end = time.time() + t
    while time.time() < end:
        try:
            r = await f()
            if r:
                return r
        except Exception:
            pass
        await asyncio.sleep(0.4)


async def main():
    async with aiohttp.ClientSession() as h:
        async def ping():
            async with h.get(B + "/ping") as r:
                return await r.json()

        t0 = time.time()
        r = sh("dist\\Couchpad-Setup.exe", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/LOG=smoke\\setup.log")
        check("instalador", r.returncode == 0 and EXE.exists(), f"código {r.returncode}")
        p = await until(ping, 40)
        check("la app se abre sola", bool(p), f"{p} en {time.time() - t0:.0f} s")
        if not p:
            return
        time.sleep(2)
        shot("1-tras-instalar")
        check("regla de red", sh("netsh", "advfirewall", "firewall", "show", "rule", "name=Couchpad").returncode == 0)
        check("regla del nombre", sh("netsh", "advfirewall", "firewall", "show", "rule", "name=Couchpad mDNS").returncode == 0)
        run = sh("reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run", "/v", "Couchpad").stdout
        check("inicio con Windows", str(EXE).lower() in run.lower())
        cfg = json.loads((DATA / "config.json").read_text(encoding="utf-8"))
        k = cfg["token"]
        async with h.get(f"{B}/config?k={k}") as r:
            c = await r.json()
        check("config", c["screen"] and c["icons"], json.dumps({x: c[x] for x in ("host", "mdns", "browser", "ip")}))
        for path, kind in ((f"/screen?k={k}&w=640&q=50", "image/jpeg"), ("/fonts/instrument-sans-600.woff2", ""), ("/", "text/html")):
            async with h.get(B + path) as r:
                body = await r.read()
                check(path.split("?")[0], r.status == 200 and len(body) > 5000 and kind in r.headers.get("Content-Type", ""), f"{len(body)} bytes")
        async with h.ws_connect(f"{B}/ws?k={k}&c=movil") as ws:
            got = {}
            await ws.send_json({"t": "ping"})
            await ws.send_json({"t": "vol", "get": 1})
            await ws.send_json({"t": "at", "a": "start"})
            await ws.send_json({"t": "at", "a": "end"})
            end = time.time() + 4
            while time.time() < end and not {"pong", "wins"} <= set(got):
                try:
                    m = await ws.receive_json(timeout=1)
                    got[m["t"]] = m
                except asyncio.TimeoutError:
                    pass
            check("latido", "pong" in got)
            check("lista de ventanas", "wins" in got, json.dumps(got.get("wins"))[:160])
            import ctypes
            await ws.send_json({"t": "halo", "on": True})
            await asyncio.sleep(1)
            for i in range(12):
                await ws.send_json({"t": "m", "x": 6, "y": 3, "dx": 6, "dy": 3})
                await asyncio.sleep(0.03)
            find = ctypes.windll.user32.FindWindowW
            lens = find(None, "Couchpad lens")
            check("lupa del ratón", bool(lens) and bool(ctypes.windll.user32.IsWindowVisible(lens)))
            await asyncio.sleep(2)
            check("la lupa se va al parar", bool(lens) and not ctypes.windll.user32.IsWindowVisible(lens))
            await ws.send_json({"t": "halo", "on": False})
            time.sleep(1)
            shot("2-movil-conectado")
            async with h.ws_connect(f"{B}/ws?k={k}&c=movil") as ws2:
                m = await ws.receive(timeout=5)
                while m.type == aiohttp.WSMsgType.TEXT:
                    m = await ws.receive(timeout=5)
                check("una conexión por móvil", ws.close_code == 4002, str(ws.close_code))
                await ws2.close()
        # vincular otro móvil: la ventana sale en el PC y se rechaza al cerrarla
        async with h.post(B + "/pair", json={"name": "Pixel 9"}, headers={"Origin": "http://192.168.1.50:8765"}) as r:
            pr = await r.json()
        time.sleep(1.5)
        shot("3-vincular")
        async with h.get(f"{B}/pair?rid={pr['rid']}") as r:
            check("vincular espera respuesta", (await r.json())["state"] == "wait")
        # abrirlo otra vez no saca avisos: enseña la ventana de siempre
        r = subprocess.run([str(EXE)], timeout=25)
        check("abrir dos veces", r.returncode == 0 and (await ping())["pid"] == p["pid"])
        time.sleep(1.5)
        shot("4-segunda-vez")
        async with h.get(f"{B}/pair?rid={pr['rid']}") as r:
            check("vincular se rechaza si se quita", (await r.json())["state"] == "no")
        # el .exe suelto: una versión distinta toma el relevo sin preguntar
        async with h.post(B + "/local/quit", headers={"X-Couchpad": "1"}) as r:
            check("cierre limpio", r.status == 200)
        async def gone():
            return str(p["pid"]) not in sh("tasklist", "/FI", f"PID eq {p['pid']}", "/NH").stdout
        check("se cierra del todo", bool(await until(gone, 10)))
        t0 = time.time()
        subprocess.Popen(["dist\\Couchpad.exe"])
        p2 = await until(ping, 40)
        check("versión portátil", bool(p2), f"{time.time() - t0:.0f} s")
        old = Path("old/Couchpad.exe")
        if old.exists() and p2:
            async with h.post(B + "/local/quit", headers={"X-Couchpad": "1"}):
                pass
            time.sleep(4)
            subprocess.Popen([str(old)])
            async def oldup():
                return "v" not in (await ping())
            check("arranca la versión anterior", bool(await until(oldup, 40)))
            time.sleep(3)
            shot("5-version-anterior")
            subprocess.Popen(["dist\\Couchpad.exe"])
            async def newup():
                return "v" in (await ping())
            check("actualizar encima de la anterior", bool(await until(newup, 40)))
    text = (DATA / "couchpad.log").read_text(encoding="utf-8")
    (OUT / "couchpad.log").write_text(re.sub(r"k=[\w-]+", "k=…", text), encoding="utf-8")
    print(text)
    check("tipo de red", re.search(r"Tipo de red: (pública|privada|dominio)", text) is not None, str(re.findall(r"tipo de red.*", text, re.I)[:1]))
    check("sin errores en el registro", "Traceback" not in text and "No se pudo abrir la ventana" not in text)


asyncio.run(main())
print("\nFALLOS:", bad or "ninguno")
(OUT / "result.txt").write_text("\n".join(LINES), encoding="utf-8")
sys.exit(bool(bad))
