"""
Ventana de Couchpad en el PC: conectar el móvil, el permiso de red y vincular otro móvil.

Todo se dibuja con Pillow sobre un lienzo de Tk, con los mismos colores, letra y botones cápsula
que la app del móvil. Sigue el tema claro u oscuro de Windows.
"""
import logging
import queue
import threading

log = logging.getLogger("mando")

DARK = dict(bg=("#050505", "#050505"), card="#111111", text="#F2F2F2", muted="#9A9A9A", btn="#1E1E1E", btn_hot="#2C2C2C",
            btn_fg="#F2F2F2", main="#F2F2F2", main_hot="#FFFFFF", main_fg="#050505", on="#F2F2F2", knob_on="#050505",
            off="#2E2E2E", knob_off="#9A9A9A", ok="#4ADE80", focus="#8A8A8A", dark=True)
AERO = dict(bg=("#6FC3F0", "#EAF8E6"), card="#F6FBFE", text="#0B3954", muted="#1F4E6B", btn="#DDF1FC", btn_hot="#C4E6FA",
            btn_fg="#0B3954", main="#1683BE", main_hot="#0F74AB", main_fg="#FFFFFF", on="#1683BE", knob_on="#FFFFFF",
            off="#B9D6E6", knob_off="#FFFFFF", ok="#2E9E3A", focus="#0B3954", dark=False)
W = 380                                                  # ancho en puntos; el alto depende de cada pantalla
SS = 3                                                   # suavizado de los bordes


def windows_uses_light():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return bool(winreg.QueryValueEx(k, "AppsUseLightTheme")[0])
    except Exception:
        return False


class Painter:
    """Dibuja en puntos sobre una imagen a la escala de la pantalla."""

    def __init__(self, h, scale, pal, res):
        from PIL import Image, ImageDraw
        self.k, self.pal, self.res, self.w, self.h = scale, pal, res, W, h
        self.im = Image.new("RGB", (round(W * scale), round(h * scale)), pal["bg"][0])
        if pal["bg"][0] != pal["bg"][1]:
            strip = Image.new("RGB", (1, 2))
            strip.putpixel((0, 0), self._rgb(pal["bg"][0]))
            strip.putpixel((0, 1), self._rgb(pal["bg"][1]))
            self.im.paste(strip.resize(self.im.size, Image.BILINEAR))
        self.d = ImageDraw.Draw(self.im)
        self.zones = []                                  # (id, x0, y0, x1, y1) de lo que se puede pulsar

    @staticmethod
    def _rgb(c):
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

    def font(self, size, bold=False):
        from PIL import ImageFont
        return ImageFont.truetype(str(self.res / "fonts" / f"instrument-sans-{600 if bold else 400}.ttf"), round(size * self.k))

    def shape(self, x0, y0, x1, y1, r, fill=None, outline=None, width=0):
        from PIL import Image, ImageDraw
        k = self.k
        box = (round(x0 * k), round(y0 * k), round(x1 * k), round(y1 * k))
        w, h = box[2] - box[0], box[3] - box[1]
        m = Image.new("L", (w * SS, h * SS), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), min(r * k, w / 2, h / 2) * SS,
                                            fill=255 if fill else 0, outline=255, width=max(1, round(width * k * SS)) if outline else 0)
        self.im.paste(self._rgb(fill or outline), box[:2], m.resize((w, h), Image.LANCZOS))

    def text(self, y, s, size, bold=False, color=None, x=None, anchor="ma", gap=1.35):
        """Texto centrado (o en x). Admite varias líneas. Devuelve la y siguiente."""
        f = self.font(size, bold)
        for line in s.split("\n"):
            self.d.text(((W / 2 if x is None else x) * self.k, y * self.k), line, font=f, fill=color or self.pal["text"], anchor=anchor)
            y += size * gap
        return y

    def width(self, s, size, bold=False):
        return self.font(size, bold).getlength(s) / self.k

    def button(self, id_, x0, y0, x1, y1, label, main=False, state=None):
        p, hot = self.pal, state == id_
        self.shape(x0, y0, x1, y1, 99, fill=p["main_hot" if hot else "main"] if main else p["btn_hot" if hot else "btn"])
        self.d.text(((x0 + x1) / 2 * self.k, (y0 + y1) / 2 * self.k), label, font=self.font(15, True),
                    fill=p["main_fg"] if main else p["btn_fg"], anchor="mm")
        self.zones.append((id_, x0, y0, x1, y1))

    def toggle(self, id_, x1, yc, on):
        p, x0 = self.pal, x1 - 48
        self.shape(x0, yc - 14, x1, yc + 14, 99, fill=p["on" if on else "off"])
        c = x1 - 14 if on else x0 + 14
        self.shape(c - 10, yc - 10, c + 10, yc + 10, 99, fill=p["knob_on" if on else "knob_off"])

    def logo(self, y, size=44):
        from PIL import Image, ImageDraw
        n = round(size * self.k)
        im = Image.open(self.res / "icon.png").convert("RGBA").resize((n, n), Image.LANCZOS)
        m = Image.new("L", (n * SS, n * SS), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, n * SS - 1, n * SS - 1), n * SS * 0.26, fill=255)
        self.im.paste(im, (round(W / 2 * self.k - n / 2), round(y * self.k)), m.resize((n, n), Image.LANCZOS))


class Panel:
    """Una sola ventana que cambia de pantalla: network · connect · done · pair · error."""

    def __init__(self, get_url, T, res, get_autostart, set_autostart, windows=True):
        self.get_url, self.T, self.res, self.windows = get_url, T, res, windows
        self.get_autostart, self.set_autostart = get_autostart, set_autostart
        self.q, self.lock, self.thread = queue.Queue(), threading.Lock(), None
        self.root, self.connected = None, lambda: False

    # ---------------- se llaman desde cualquier hilo
    def _open(self, view, **data):
        with self.lock:
            self.q.put((view, data))
            if not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def show(self):
        self._open("connect", front=True)

    def show_error(self, title, text):
        self._open("error", title=title, text=text)

    def phone_connected(self):
        if self.thread and self.thread.is_alive():
            self.q.put(("phone", {}))

    def ask_pair(self, name, code, answer):
        self._open("pair", name=name, code=code, answer=answer)

    def ask_firewall(self, request):
        """Explica el permiso y lo pide al pulsar. Espera a la respuesta (o a que se cierre la ventana)."""
        done = threading.Event()
        self._open("network", request=request, done=done)
        while not done.wait(0.3):
            if not self.thread.is_alive():
                return

    def wait_closed(self):
        if self.thread:
            self.thread.join()

    # ---------------- hilo de la ventana
    def _run(self):
        try:
            self._window()
        except Exception as e:
            log.warning("No se pudo abrir la ventana: %s", e)
        finally:
            self._finish()
            self.root = None

    def _finish(self):
        """Al cerrar la ventana, lo que esperaba respuesta la recibe."""
        d = getattr(self, "data", None) or {}
        if d.get("done"):
            d["done"].set()
        if d.get("answer"):
            d.pop("answer")(False)

    def _window(self):
        import tkinter as tk
        from PIL import Image, ImageTk
        self.view, self.data, self.hot, self.focus, self.copied, self.busy = None, {}, None, None, False, False
        root = self.root = tk.Tk()
        root.withdraw()
        root.title("Couchpad")
        root.resizable(False, False)
        self.pal = AERO if windows_uses_light() else DARK
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96)
        try:
            self._icon = ImageTk.PhotoImage(Image.open(self.res / "icon.png").resize((64, 64)), master=root)
            root.iconphoto(True, self._icon)
        except Exception:
            pass
        self.canvas = tk.Canvas(root, bd=0, highlightthickness=0, bg=self.pal["bg"][0])
        self.canvas.pack()
        self.canvas.bind("<Motion>", lambda e: self._hover(self._at(e.x, e.y)))
        self.canvas.bind("<Leave>", lambda e: self._hover(None))
        self.canvas.bind("<ButtonRelease-1>", lambda e: self._press(self._at(e.x, e.y)))
        for key, step in (("<Tab>", 1), ("<Shift-Tab>", -1), ("<ISO_Left_Tab>", -1)):
            try:
                root.bind(key, lambda e, step=step: self._move_focus(step))
            except tk.TclError:
                pass                                     # ISO_Left_Tab solo existe en Linux
        root.bind("<Return>", lambda e: self._press(self.focus or self.default))
        root.bind("<space>", lambda e: self._press(self.focus or self.default))
        root.bind("<Escape>", lambda e: root.destroy())
        self._poll()
        root.mainloop()

    def _poll(self):
        try:
            while True:
                view, data = self.q.get_nowait()
                if view == "phone":
                    if self.view == "connect":
                        self._go("done")
                elif view == "network_result":
                    self.busy = False
                    d = self.data.get("done")
                    self._go("connect")                  # con o sin permiso, lo siguiente es el QR
                    if d:
                        d.set()
                else:
                    if self.view == "pair" and self.data.get("answer"):
                        self.data.pop("answer")(False)
                    self._go(view, **data)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _go(self, view, **data):
        first = self.view is None
        self.view, self.data, self.hot, self.focus, self.copied = view, data, None, None, False
        self._paint()
        if first or data.get("front") or view in ("pair", "error", "network"):
            r = self.root
            if first:
                w, h = self.photo.width(), self.photo.height()
                r.geometry(f"+{(r.winfo_screenwidth() - w) // 2}+{max(20, (r.winfo_screenheight() - h) // 2 - 20)}")
            r.deiconify()
            self._frame()
            r.attributes("-topmost", True)
            r.after(500, lambda: r.attributes("-topmost", view == "pair"))
            r.focus_force()

    def _frame(self):
        """Barra de título del color de la app (Windows 10/11)."""
        if not self.windows:
            return
        try:
            import ctypes
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            r, g, b = Painter._rgb(self.pal["bg"][0])
            for attr, value in ((20, int(self.pal["dark"])), (35, r | g << 8 | b << 16)):
                v = ctypes.c_int(value)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)
        except Exception:
            pass

    # ---------------- dibujo
    def render(self):
        """-> Painter con la pantalla actual. Aparte de Tk para poder probarlo sin ventana."""
        T, pal, view, d = self.T, self.pal, self.view, self.data
        hot = self.hot

        def new(h):
            return Painter(h, self.scale, pal, self.res)

        self.default = None
        if view == "connect":
            p = new(566)
            y = p.text(18, T("Conecta tu móvil"), 24, True)
            p.text(y + 2, T("Escanea el código con la cámara.\nLos dos en la misma Wi-Fi."), 14, color=pal["muted"])
            self._qr(p, 108, 256)
            live = self.connected()
            s = T("Móvil conectado" if live else "Esperando a tu móvil")
            w = p.width(s, 14)
            p.shape(W / 2 - w / 2 - 14, 384, W / 2 - w / 2 - 6, 392, 9, fill=pal["ok" if live else "muted"])
            p.text(379, s, 14, color=pal["muted"], x=W / 2 + 4)
            self._autostart(p, 418)
            p.button("copy", 24, 494, W - 24, 542, T("¡Copiado!") if self.copied else T("Copiar enlace"), state=hot)
        elif view == "done":
            p = new(376)
            p.shape(W / 2 - 34, 26, W / 2 + 34, 94, 99, fill=pal["ok"])
            k = p.k
            pts = [((W / 2 + x) * k * SS, (60 + yy) * k * SS) for x, yy in ((-14, 1), (-4, 11), (15, -10))]
            self._check(p, pts)
            y = p.text(112, T("Móvil conectado"), 24, True)
            p.text(y + 4, T("Couchpad se queda junto al reloj.\nYa puedes cerrar esta ventana."), 14, color=pal["muted"])
            self._autostart(p, 220)
            p.button("close", 24, 304, W - 24, 352, T("Cerrar"), main=True, state=hot)
            self.default = "close"
        elif view == "network":
            p = new(330)
            p.logo(24, 60)
            y = p.text(100, T("Un permiso y listo"), 24, True)
            p.text(y + 4, T("Windows te preguntará si Couchpad puede\nrecibir a tu móvil. Solo pasa esta vez."), 14, color=pal["muted"])
            if self.busy:
                p.button("", 24, 202, W - 24, 250, T("Esperando a Windows"))
                p.zones.clear()
            else:
                p.button("allow", 24, 202, W - 24, 250, T("Permitir"), main=True, state=hot)
                p.button("later", 24, 258, W - 24, 306, T("Ahora no"), state=hot)
                self.default = "allow"
        elif view == "pair":
            p = new(344)
            y = p.text(22, T("¿Dejas entrar a este móvil?"), 22, True)
            p.text(y + 4, T("{0} quiere controlar este PC.\nComprueba que ves el mismo número.", d["name"]), 14, color=pal["muted"])
            p.shape(W / 2 - 76, 116, W / 2 + 76, 236, 32, fill=pal["card"])
            p.d.text((W / 2 * p.k, 176 * p.k), d["code"], font=p.font(68, True), fill=pal["text"], anchor="mm")
            p.button("no", 24, 268, W / 2 - 4, 316, T("Ahora no"), state=hot)
            p.button("yes", W / 2 + 4, 268, W - 24, 316, T("Permitir"), main=True, state=hot)
        else:                                            # error
            p = new(226)
            y = p.text(24, d.get("title", ""), 17, True)
            p.text(y + 6, d.get("text", ""), 14, color=pal["muted"])
            p.button("close", 24, 154, W - 24, 202, T("Cerrar"), main=True, state=hot)
            self.default = "close"
        if self.focus:
            for id_, x0, y0, x1, y1 in p.zones:
                if id_ == self.focus:
                    p.shape(x0 - 3, y0 - 3, x1 + 3, y1 + 3, 99 if y1 - y0 < 55 else 23, outline=pal["focus"], width=2)
        self.zones = p.zones
        return p

    def _autostart(self, p, y):
        pal = self.pal
        p.shape(24, y, W - 24, y + 60, 20, fill=pal["btn_hot" if self.hot == "auto" and pal["dark"] else "card"])
        p.d.text((44 * p.k, (y + 30) * p.k), self.T("Iniciar con Windows"), font=p.font(15), fill=pal["text"], anchor="lm")
        p.toggle("auto", W - 42, y + 30, self.get_autostart())
        p.zones.append(("auto", 24, y, W - 24, y + 60))

    def _check(self, p, pts):
        from PIL import Image, ImageDraw
        w, h = p.im.size
        m = Image.new("L", (w * SS, round(110 * p.k) * SS), 0)
        dr, t = ImageDraw.Draw(m), 7 * p.k * SS
        dr.line(pts, fill=255, width=round(t), joint="curve")
        for x, y in (pts[0], pts[-1]):
            dr.ellipse((x - t / 2, y - t / 2, x + t / 2, y + t / 2), fill=255)
        m = m.resize((w, round(110 * p.k)), Image.LANCZOS)
        p.im.paste(p._rgb("#050505" if self.pal["dark"] else "#FFFFFF"), (0, 0), m)

    def _qr(self, p, y, size):
        import qrcode
        from PIL import Image
        x = (W - size) / 2
        p.shape(x, y, x + size, y + size, 28, fill="#FFFFFF")
        qr = qrcode.QRCode(box_size=1, border=0)
        qr.add_data(self.get_url())
        im = qr.make_image(fill_color="black", back_color="white")
        im = getattr(im, "get_image", lambda: im)().convert("RGB")
        n = im.width
        cell = int((size - 40) * p.k // n)                # celdas enteras: el código se lee mejor
        im = im.resize((cell * n, cell * n), Image.NEAREST)
        p.im.paste(im, (round(W / 2 * p.k - im.width / 2), round((y + size / 2) * p.k - im.height / 2)))

    def _paint(self):
        from PIL import ImageTk
        p = self.render()
        self.photo = ImageTk.PhotoImage(p.im, master=self.root)
        self.canvas.configure(width=p.im.width, height=p.im.height)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")

    # ---------------- ratón y teclado
    def _at(self, x, y):
        x, y = x / self.scale, y / self.scale
        return next((z[0] for z in self.zones if z[1] <= x <= z[3] and z[2] <= y <= z[4]), None)

    def _hover(self, id_):
        if id_ != self.hot:
            self.hot = id_
            self.canvas.configure(cursor="hand2" if id_ else "")
            self._paint()

    def _move_focus(self, step):
        ids = [z[0] for z in self.zones]
        if ids:
            self.focus = ids[(ids.index(self.focus) + step) % len(ids)] if self.focus in ids else ids[0 if step > 0 else -1]
            self._paint()
        return "break"

    def _press(self, id_):
        if id_ == "close":
            self.root.destroy()
        elif id_ == "copy":
            self.root.clipboard_clear()
            self.root.clipboard_append(self.get_url())
            self.copied = True
            self._paint()
            self.root.after(1800, self._uncopy)
        elif id_ == "auto":
            self.set_autostart(not self.get_autostart())
            self._paint()
        elif id_ in ("yes", "no"):
            self.data.pop("answer", lambda ok: None)(id_ == "yes")
            self.root.destroy()
        elif id_ == "later":
            self.q.put(("network_result", {}))
        elif id_ == "allow":
            self.busy = True
            request = self.data["request"]
            self._paint()

            def ask():
                try:
                    request()
                finally:
                    self.q.put(("network_result", {}))
            threading.Thread(target=ask, daemon=True).start()

    def _uncopy(self):
        self.copied = False
        if self.view == "connect":
            self._paint()
