"""Prueba en Windows (GitHub Actions): la lupa que sigue al ratón."""
import ctypes as ct
import subprocess
import sys
import time
from ctypes import wintypes as w
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path("smoke")
OUT.mkdir(exist_ok=True)
LINES, bad = [], []

BACK = """
import ctypes, tkinter as tk
ctypes.windll.shcore.SetProcessDpiAwareness(2)
r = tk.Tk(); r.overrideredirect(True); r.geometry(f"{r.winfo_screenwidth()}x{r.winfo_screenheight()}+0+0"); r.attributes("-topmost", True)
c = tk.Canvas(r, bg="white", highlightthickness=0, cursor="arrow"); c.pack(fill="both", expand=True)
for i in range(60): c.create_text(20 + (i % 3) * 330, 20 + i // 3 * 34, anchor="nw", font=("Segoe UI", 13), text=f"Line {i}: read this from across the room")
c.create_rectangle(480, 380, 520, 420, fill="#ff0000", width=0)
r.after(60000, r.destroy); r.mainloop()
"""


class CI(ct.Structure):
    _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("cur", ct.c_void_p), ("pt", w.POINT)]


def check(name, ok, extra=""):
    LINES.append(f"{'OK' if ok else 'FALLO'} [Lupa] {name} {extra}")
    print(LINES[-1], flush=True)
    if not ok:
        bad.append(name)


def flags():
    c = CI(size=ct.sizeof(CI))
    ct.windll.user32.GetCursorInfo(ct.byref(c))
    return c.flags


def wiggle(x, y, secs):
    """Mueve el ratón y termina en x, y."""
    end, i = time.time() + secs, 0
    while time.time() < end:
        i += 1
        ct.windll.user32.SetCursorPos(x + (i % 20) - 10, y)
        time.sleep(0.01)
    ct.windll.user32.SetCursorPos(x, y)


def child():
    from lens import Lens
    ln = Lens()
    ln.set(True)
    time.sleep(1)
    wiggle(500, 400, 30)


def main():
    import logging

    import mss
    from PIL import Image, ImageChops
    from lens import Lens
    logging.basicConfig(level=logging.INFO)
    ct.windll.shcore.SetProcessDpiAwareness(2)
    u = ct.WinDLL("user32")
    u.FindWindowW.restype = u.GetForegroundWindow.restype = u.WindowFromPoint.restype = ct.c_void_p
    u.WindowFromPoint.argtypes = [w.POINT]
    u.GetWindowDisplayAffinity.argtypes = [ct.c_void_p, ct.POINTER(w.DWORD)]
    back = subprocess.Popen([sys.executable, "-c", BACK])
    time.sleep(4)

    def grab():
        with mss.mss() as s:
            im = s.grab(s.monitors[1])
            return Image.frombytes("RGB", im.size, im.rgb)
    u.SetCursorPos(500, 400)
    time.sleep(0.5)
    clean, front, f0 = grab(), u.GetForegroundWindow(), flags()
    ln = Lens()
    ln.set(True)
    time.sleep(1)
    check("no aparece si el ratón está quieto", not ln.visible, str(ln.error or ""))
    n = [0]
    wiggle(500, 400, 1)
    seen = set()
    t = time.time()
    while time.time() - t < 0.8:
        seen.add(id(ln.last))
        ct.windll.user32.SetCursorPos(500 + len(seen) % 2, 400)
        time.sleep(0.004)
    ct.windll.user32.SetCursorPos(500, 400)
    time.sleep(0.25)
    hw = u.FindWindowW(None, "Couchpad lens")
    aff = w.DWORD()
    u.GetWindowDisplayAffinity(hw, ct.byref(aff))
    check("aparece al mover", ln.visible, str(ln.error or ""))
    check("queda fuera de las capturas", aff.value == 0x11, hex(aff.value))
    f1 = flags()
    LINES.append(f"INFO [Lupa] puntero normal: antes {f0}, con la lupa {f1}")
    during = grab()
    diff = ImageChops.difference(clean, during).getbbox()
    check("no sale en la vista del móvil", diff is None, str(diff))
    check("no roba el foco ni los clics", u.GetForegroundWindow() == front and u.WindowFromPoint(w.POINT(500, 400)) != hw)
    if ln.last:
        side, raw, x, y = ln.last
        im = Image.frombytes("RGBA", (side, side), raw, "raw", "BGRA")
        rgb = Image.merge("RGB", im.split()[:3])
        row = [rgb.getpixel((i, side // 2 - 30)) for i in range(side)]
        red = sum(1 for p in row if p[0] > 200 and p[1] < 60 and p[2] < 60)
        check("amplía al doble", 76 <= red <= 84, f"40 px -> {red} px")
        black = im.getchannel("A").point(lambda v: 255 - v)
        full = during.copy()
        box = (x, y, x + side, y + side)
        full.paste(ImageChops.add(ImageChops.multiply(during.crop(box), Image.merge("RGB", [black] * 3)), rgb), box[:2])
        full.save(OUT / "lupa.png")
        rgb.save(OUT / "lupa-sola.png")
    check("fluidez", len(seen) > 20, f"{len(seen) / 0.8:.0f} fotogramas por segundo")
    time.sleep(1.8)
    check("se va al quedarse quieto", not ln.visible)
    check("vuelve el puntero normal", flags() == f0, str(flags()))
    wiggle(500, 400, 0.4)
    ln.set(False)
    ln.set(True)
    time.sleep(0.8)
    wiggle(500, 400, 0.4)
    check("apagar y encender seguido", ln.visible)
    ln.set(False)
    time.sleep(0.8)
    check("al apagarla no queda nada", not u.FindWindowW(None, "Couchpad lens") and flags() == f0)
    # si la app se cierra de golpe con la lupa puesta, el puntero tiene que volver
    p = subprocess.Popen([sys.executable, __file__, "child"])
    time.sleep(4)
    f2 = flags()
    p.kill()
    p.wait()
    time.sleep(1)
    check("cierre brusco: el puntero vuelve", flags() == f0, f"con la lupa {f2}, después {flags()}")
    back.kill()


if len(sys.argv) > 1:
    child()
    sys.exit()
try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    check("prueba completa", False, repr(e))
with open(OUT / "result.txt", "a", encoding="utf-8") as fh:
    fh.write("\n" + "\n".join(LINES))
sys.exit(bool(bad))
