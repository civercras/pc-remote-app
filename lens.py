"""Lupa que sigue al ratón: una burbuja con lo que hay debajo ampliado, para verlo de lejos.

Aparece al mover el ratón y se desvanece cuando se queda quieto. Es una ventana que no recibe
clics ni foco y que Windows deja fuera de las capturas: así no se ve a sí misma ni sale en el móvil.
"""
import atexit
import logging
import sys
import threading
import time

from PIL import Image, ImageChops, ImageDraw, ImageFilter

log = logging.getLogger("mando")
IS_WIN = sys.platform == "win32"

ZOOM = 2.0            # aumento
STILL = 1.1           # segundos quieto antes de desaparecer
FADE_IN, FADE_OUT = 0.12, 0.28
WAKE = 4              # píxeles que hay que mover para que aparezca: un roce no la enciende


def size_for(height):
    """Diámetro de la burbuja según la altura de la pantalla (260 px en 1080p)."""
    return max(180, int(height * 0.24)) // 2 * 2


def art(d):
    """Máscara redonda y marco (borde claro y sombra suave), ya con alfa premultiplicado. -> (lado, margen, máscara, marco)"""
    pad = max(12, d // 12)
    side, k = d + pad * 2, 4
    ring = max(2, d // 90)

    def disc(r, blur=0, dy=0):
        im = Image.new("L", (side * k, side * k), 0)
        c = side * k / 2
        ImageDraw.Draw(im).ellipse([c - r * k, c - r * k + dy * k, c + r * k, c + r * k + dy * k], fill=255)
        im = im.resize((side, side), Image.LANCZOS)
        return im.filter(ImageFilter.GaussianBlur(blur)) if blur else im

    r = d / 2
    inner, outer, edge = disc(r - ring), disc(r), disc(r + 1)
    border = ImageChops.subtract(outer, inner)                                   # borde claro
    line = ImageChops.subtract(edge, outer).point(lambda v: v * 90 // 255)       # línea oscura: se ve sobre fondos claros
    shadow = disc(r, pad / 3.2, pad / 5).point(lambda v: v * 110 // 255)
    shadow = ImageChops.multiply(shadow, ImageChops.invert(edge))
    white = border.point(lambda v: v * 250 // 255)
    alpha = ImageChops.add(ImageChops.add(border, line), shadow)
    return side, pad, Image.merge("RGBA", [inner] * 4), Image.merge("RGBA", [white, white, white, alpha])


def opaque(im):
    """GDI deja el alfa a cero. Sin esto, Pillow da por transparente la captura al ampliarla y sale negra."""
    return ImageChops.add(im, Image.new("RGBA", im.size, (0, 0, 0, 255)))


def compose(content, mask, frame):
    """Contenido (BGRA, sin alfa útil) recortado en círculo, con el marco encima. Premultiplicado."""
    return ImageChops.add(ImageChops.multiply(opaque(content), mask), frame)


class Lens:
    def __init__(self):
        self.on = False
        self.thread = None
        self.visible = False          # para las pruebas
        self.last = None              # último fotograma (lado, bytes BGRA premultiplicados, x, y)
        self.error = None
        self.lock = threading.Lock()

    def set(self, on):
        with self.lock:
            if self.on == bool(on):
                return
            self.on = bool(on)
            if self.on and self.thread is None and IS_WIN:
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()
        log.info("Lupa del ratón: %s", "sí" if self.on else "no")

    def _run(self):
        while True:
            try:
                _Win(self).loop()
            except Exception as e:
                self.error = e
                log.warning("No se pudo mostrar la lupa del ratón: %s", e)
            self.visible = False
            with self.lock:
                if not self.on or self.error:         # si la han vuelto a encender mientras se cerraba, sigue
                    self.thread, self.error, self.on = None, None, False
                    return


class _Win:
    """La parte de Windows: ventana, captura y dibujo."""

    def __init__(self, lens):
        import ctypes as ct
        from ctypes import wintypes as w
        self.ct, self.w, self.lens = ct, w, lens
        # copias propias de las DLL: los tipos que se declaran aquí no afectan al resto de la app
        self.u, self.g = ct.WinDLL("user32"), ct.WinDLL("gdi32")
        V, I, U = ct.c_void_p, ct.c_int, ct.c_uint

        class BLEND(ct.Structure):
            _fields_ = [("op", ct.c_ubyte), ("flags", ct.c_ubyte), ("alpha", ct.c_ubyte), ("fmt", ct.c_ubyte)]

        class CURSORINFO(ct.Structure):
            _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("cur", V), ("pt", w.POINT)]

        class ICONINFO(ct.Structure):
            _fields_ = [("icon", w.BOOL), ("hx", w.DWORD), ("hy", w.DWORD), ("mask", V), ("color", V)]

        class BMI(ct.Structure):
            _fields_ = [("size", w.DWORD), ("wd", w.LONG), ("ht", w.LONG), ("planes", w.WORD), ("bits", w.WORD),
                        ("comp", w.DWORD), ("img", w.DWORD), ("x", w.LONG), ("y", w.LONG), ("used", w.DWORD), ("imp", w.DWORD),
                        ("colors", w.DWORD * 3)]
        self.BLEND, self.CURSORINFO, self.ICONINFO, self.BMI = BLEND, CURSORINFO, ICONINFO, BMI

        def sig(dll, name, res, *args):
            f = getattr(dll, name)
            f.restype, f.argtypes = res, args
        u, g = self.u, self.g
        sig(u, "CreateWindowExW", V, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, I, I, I, I, V, V, V, V)
        sig(u, "DestroyWindow", w.BOOL, V)
        sig(u, "ShowWindow", w.BOOL, V, I)
        sig(u, "SetWindowPos", w.BOOL, V, V, I, I, I, I, U)
        sig(u, "SetWindowDisplayAffinity", w.BOOL, V, w.DWORD)
        sig(u, "UpdateLayeredWindow", w.BOOL, V, V, ct.POINTER(w.POINT), ct.POINTER(w.SIZE), V, ct.POINTER(w.POINT), w.DWORD, ct.POINTER(BLEND), w.DWORD)
        sig(u, "GetDC", V, V)
        sig(u, "ReleaseDC", I, V, V)
        sig(u, "GetCursorInfo", w.BOOL, ct.POINTER(CURSORINFO))
        sig(u, "GetIconInfo", w.BOOL, V, ct.POINTER(ICONINFO))
        sig(u, "CopyImage", V, V, U, I, I, U)
        sig(u, "LoadCursorW", V, V, V)
        sig(u, "DestroyCursor", w.BOOL, V)
        sig(u, "DrawIconEx", w.BOOL, V, I, I, V, I, I, U, V, U)
        sig(u, "PeekMessageW", w.BOOL, ct.POINTER(w.MSG), V, U, U, U)
        sig(u, "DispatchMessageW", ct.c_ssize_t, ct.POINTER(w.MSG))
        sig(u, "MonitorFromPoint", V, w.POINT, w.DWORD)
        sig(u, "GetSystemMetrics", I, I)
        sig(g, "CreateCompatibleDC", V, V)
        sig(g, "DeleteDC", w.BOOL, V)
        sig(g, "SelectObject", V, V, V)
        sig(g, "DeleteObject", w.BOOL, V)
        sig(g, "CreateDIBSection", V, V, ct.POINTER(BMI), U, ct.POINTER(V), V, w.DWORD)
        sig(g, "BitBlt", w.BOOL, V, I, I, I, I, V, I, I, w.DWORD)
        self.mag = None
        try:
            m = ct.WinDLL("Magnification.dll")
            m.MagShowSystemCursor.argtypes = [w.BOOL]
            if m.MagInitialize():
                self.mag = m
        except (OSError, AttributeError):
            pass
        self.hidden = False
        self.cur_cache = {}
        self.bits = []

    def dib(self, n):
        """Imagen de n x n en memoria -> (dc, puntero a los píxeles)."""
        ct = self.ct
        dc = self.g.CreateCompatibleDC(None)
        b = self.BMI(size=40, wd=n, ht=-n, planes=1, bits=32)
        p = ct.c_void_p()
        h = self.g.CreateDIBSection(dc, ct.byref(b), 0, ct.byref(p), None, 0)
        if not h:
            raise OSError("CreateDIBSection")
        old = self.g.SelectObject(dc, h)
        self.bits.append((dc, h, old))
        return dc, p.value

    def pointer(self, show):
        """Oculta el puntero normal mientras se ve el ampliado, para no ver dos."""
        if self.mag and self.hidden == show:
            if self.mag.MagShowSystemCursor(show):
                self.hidden = not show

    def cursor(self, h):
        """Puntero actual a mayor tamaño -> (cursor, ancho, alto, punto activo x, y, propio) o None."""
        if h in self.cur_cache:
            return self.cur_cache[h]
        ct, u = self.ct, self.u
        out = None
        base = max(16, u.GetSystemMetrics(13))
        n = int(base * ZOOM)
        ii = self.ICONINFO()
        arrow = u.LoadCursorW(None, 32512)
        for c, own in ((h, True), (h, False), (arrow, True), (arrow, False)):
            # copia con el dibujo grande del propio puntero; si no se puede, el normal estirado o la flecha de siempre
            big = u.CopyImage(c, 2, n, n, 0x4000) if own else c
            if not big:
                continue
            if u.GetIconInfo(big, ct.byref(ii)):
                for b in (ii.mask, ii.color):
                    if b:
                        self.g.DeleteObject(b)
                k = 1 if own else ZOOM
                out = (big, n, int(ii.hx * k), int(ii.hy * k), own)
                break
            if own:
                u.DestroyCursor(big)
        if len(self.cur_cache) > 24:
            self.drop_cursors()
        self.cur_cache[h] = out
        return out

    def drop_cursors(self):
        for c in self.cur_cache.values():
            if c and c[4]:
                self.u.DestroyCursor(c[0])
        self.cur_cache.clear()

    def loop(self):
        ct, w, u, g, lens = self.ct, self.w, self.u, self.g, self.lens
        d = size_for(u.GetSystemMetrics(1))
        side, pad, mask, frame = art(d)
        src = int(d / ZOOM) + 2
        # por capas, no recibe clics, sin barra de tareas, sin foco, siempre encima
        hwnd = u.CreateWindowExW(0x80000 | 0x20 | 0x80 | 0x08000000 | 0x8, "Static", "Couchpad lens", 0x80000000,
                                 0, 0, side, side, None, None, None, None)
        if not hwnd:
            raise OSError("CreateWindowEx")
        zoom = bool(u.SetWindowDisplayAffinity(hwnd, 0x11))     # fuera de las capturas (Windows 10 2004 o posterior)
        if not zoom:
            log.info("Este Windows no deja excluir la lupa de las capturas: solo se muestra el marco")
        blank = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        small_dc, small_px = self.dib(src)
        big_dc, big_px = self.dib(side)
        restore = lambda: self.pointer(True)
        atexit.register(restore)
        ci, msg = self.CURSORINFO(size=ct.sizeof(self.CURSORINFO)), w.MSG()
        anchor, moved, alpha, shown, prev = None, 0.0, 0.0, False, time.perf_counter()
        try:
            while lens.on:
                while u.PeekMessageW(ct.byref(msg), None, 0, 0, 1):
                    u.DispatchMessageW(ct.byref(msg))
                now = time.perf_counter()
                dt, prev = min(0.1, now - prev), now
                if not u.GetCursorInfo(ct.byref(ci)):              # pantalla bloqueada o aviso de permisos
                    alpha = 0.0
                x, y = ci.pt.x, ci.pt.y
                if anchor is None:
                    anchor = (x, y)
                if abs(x - anchor[0]) + abs(y - anchor[1]) >= (WAKE if alpha == 0 else 1):
                    anchor, moved = (x, y), now
                live = moved and now - moved < STILL
                alpha = min(1.0, alpha + dt / FADE_IN) if live else max(0.0, alpha - dt / FADE_OUT)
                if alpha == 0:
                    if shown:
                        self.pointer(True)
                        u.ShowWindow(hwnd, 0)
                        shown = lens.visible = False
                    time.sleep(0.02)
                    continue
                if zoom:
                    dc = u.GetDC(None)
                    g.BitBlt(small_dc, 0, 0, src, src, dc, x - src // 2, y - src // 2, 0x00CC0020)
                    u.ReleaseDC(None, dc)
                    g.GdiFlush()                                 # GDI trabaja por lotes: hay que esperar antes de leer los píxeles
                    im = Image.frombuffer("RGBA", (src, src), ct.string_at(small_px, src * src * 4), "raw", "RGBA", 0, 1)
                    # el píxel que señala el ratón queda justo en el centro
                    half, c = side / 2 / ZOOM, src // 2 + 0.5
                    im = opaque(im).transform((side, side), Image.AFFINE, (1 / ZOOM, 0, c - half, 0, 1 / ZOOM, c - half), Image.BILINEAR)
                    ct.memmove(big_px, im.tobytes(), side * side * 4)
                    cur = self.cursor(ci.cur) if ci.cur else None
                    if cur:
                        u.DrawIconEx(big_dc, side // 2 - cur[2], side // 2 - cur[3], cur[0], cur[1], cur[1], 0, None, 3)
                    g.GdiFlush()
                    im = Image.frombuffer("RGBA", (side, side), ct.string_at(big_px, side * side * 4), "raw", "RGBA", 0, 1)
                    im = compose(im, mask, frame)
                else:
                    im = ImageChops.add(blank, frame)
                raw = im.tobytes()
                ct.memmove(big_px, raw, len(raw))
                pos, size, zero = w.POINT(x - side // 2, y - side // 2), w.SIZE(side, side), w.POINT(0, 0)
                a = alpha * alpha * (3 - 2 * alpha)
                bl = self.BLEND(0, 0, int(255 * a), 1)
                u.UpdateLayeredWindow(hwnd, None, ct.byref(pos), ct.byref(size), big_dc, ct.byref(zero), 0, ct.byref(bl), 2)
                if not shown:
                    u.ShowWindow(hwnd, 8)                        # sin robar el foco
                    u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x13)   # por encima de todo
                    shown = lens.visible = True
                if zoom:
                    self.pointer(not (live and cur))              # si no hay puntero grande, se deja el normal
                lens.last = (side, raw, pos.x, pos.y)
                time.sleep(max(0.001, 1 / 60 - (time.perf_counter() - now)))
        finally:
            self.pointer(True)
            atexit.unregister(restore)
            if self.mag:
                self.mag.MagUninitialize()
            u.DestroyWindow(hwnd)
            self.drop_cursors()
            for dc, h, old in self.bits:
                g.SelectObject(dc, old)
                g.DeleteObject(h)
                g.DeleteDC(dc)
