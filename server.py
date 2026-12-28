#!/usr/bin/env python3
"""
Couchpad - servidor para el ordenador.

Sirve la interfaz web al móvil y ejecuta en el PC las acciones que llegan
por WebSocket (mover ratón, clics, scroll, atajos, escribir texto...).
También informa de la ventana activa y envía capturas para la vista de pantalla.

Uso:
    python server.py            -> modo normal
    python server.py --simular  -> no toca ratón ni teclado, solo muestra lo que haría
"""
import asyncio
import io
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web, WSMsgType

VERSION = "1.5.2"
FROZEN = getattr(sys, "frozen", False)               # True dentro del .exe


def in_store_package():
    """True si Windows ejecuta la versión de Microsoft Store (paquete MSIX)."""
    if sys.platform != "win32":
        return False
    import ctypes
    n = ctypes.c_uint32(0)
    try:
        return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) != 15700   # APPMODEL_ERROR_NO_PACKAGE
    except AttributeError:
        return False


STORE = in_store_package()                           # aquí la red y el inicio con Windows los declara el paquete
# RES: archivos de la app (página, icono). DATA: configuración y registro.
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if FROZEN:
    _appdata = Path(os.environ.get("APPDATA") or Path.home())
    DATA = _appdata / "Couchpad"
    _legacy = _appdata / "MandoPC"                      # la app se llamaba Mando PC hasta la 1.1.1
    if _legacy.is_dir() and not DATA.exists():
        try:
            _legacy.rename(DATA)
        except OSError:
            DATA = _legacy                              # si no se puede mover, se sigue usando la antigua
else:
    DATA = Path(__file__).resolve().parent
DATA.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = DATA / "config.json"
WHEEL_DELTA = 120  # unidades de Windows por "muesca" de rueda

log = logging.getLogger("mando")


def detect_lang():
    """Idioma de los avisos del PC: español si Windows (o el sistema) está en español; si no, inglés."""
    forced = os.environ.get("MANDO_LANG", "").lower()
    if forced in ("es", "en"):
        return forced
    try:
        if sys.platform == "win32":
            import ctypes
            return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
        import locale
        loc = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or (locale.getlocale()[0] or "")
        return "es" if loc.lower().startswith("es") else "en"
    except Exception:
        return "en"


LANG = detect_lang()
EN = {
    "Conecta tu móvil": "Connect your phone",
    "Escanea el código con la cámara.\nLos dos en la misma Wi-Fi.": "Scan the code with your camera.\nBoth on the same Wi-Fi.",
    "Esperando a tu móvil": "Waiting for your phone",
    "Móvil conectado": "Phone connected",
    "Couchpad se queda junto al reloj.\nYa puedes cerrar esta ventana.": "Couchpad stays next to the clock.\nYou can close this window.",
    "Copiar enlace": "Copy link", "¡Copiado!": "Copied!", "Cerrar": "Close",
    "Iniciar con Windows": "Start with Windows",
    "Un permiso y listo": "One quick permission",
    "Windows te preguntará si Couchpad puede\nrecibir a tu móvil. Solo pasa esta vez.": "Windows will ask if Couchpad can let\nyour phone in. It only happens once.",
    "Permitir": "Allow", "Ahora no": "Not now", "Esperando a Windows": "Waiting for Windows",
    "¿Dejas entrar a este móvil?": "Let this phone in?",
    "{0} quiere controlar este PC.\nComprueba que ves el mismo número.": "{0} wants to control this PC.\nCheck that you see the same number.",
    "Un móvil": "A phone",
    "Abrir Couchpad": "Open Couchpad", "Salir": "Quit",
    "\n  Couchpad {0} en marcha": "\n  Couchpad {0} is running", "  (MODO SIMULACIÓN)": "  (SIMULATION MODE)",
    "  Abre esto en el móvil (misma Wi-Fi):\n": "  Open this on your phone (same Wi-Fi):\n",
    "  Si no carga, prueba cambiando la IP por: {0}\n": "  If it doesn't load, try this IP instead: {0}\n",
    "  Ctrl+C para cerrar.\n": "  Press Ctrl+C to stop.\n",
    "\n  El puerto {0} está ocupado por otro programa.\n": "\n  Port {0} is in use by another program.\n",
    "Otro programa está usando el puerto {0}": "Another program is using port {0}",
    "Ciérralo y vuelve a abrir Couchpad.": "Close it and open Couchpad again.",
}


def T(s, *a):
    """Texto en el idioma del PC (las cadenas se escriben en español)."""
    r = EN.get(s, s) if LANG == "en" else s
    return r.format(*a) if a else r

DEFAULT_CONFIG = {
    "port": 8765,
    "token": "",
    "apps": [
        {"name": "Navegador", "cmd": "start \"\" https://www.google.com"},
        {"name": "Explorador", "cmd": "explorer"},
        {"name": "Bloc de notas", "cmd": "notepad"},
        {"name": "Calculadora", "cmd": "calc"},
        {"name": "Admin. tareas", "cmd": "taskmgr"},
        {"name": "Spotify", "cmd": "start \"\" spotify:"},
    ],
    "shortcuts": [
        {"name": "Captura", "keys": ["win", "shift", "s"]},
        {"name": "Emojis", "keys": ["win", "."]},
        {"name": "Ajustes de Windows", "keys": ["win", "i"]},
    ],
    # Sección TV: webs que se abren en el navegador por defecto ("browser" = abrir el navegador)
    "tv": [
        {"name": "Navegador", "kind": "browser"},
        {"name": "YouTube", "url": "https://www.youtube.com"},
        {"name": "Netflix", "url": "https://www.netflix.com"},
        {"name": "Prime Video", "url": "https://www.primevideo.com"},
        {"name": "Disney+", "url": "https://www.disneyplus.com"},
        {"name": "Movistar Plus+", "url": "https://ver.movistarplus.es"} if LANG == "es"
        else {"name": "Max", "url": "https://play.max.com"},
        {"name": "Twitch", "url": "https://www.twitch.tv"},
        {"name": "Spotify", "url": "https://open.spotify.com"},
    ],
}

MAX_TV = 40


def clean_tv(items):
    """Valida una lista TV enviada por el móvil: solo webs http(s) y el navegador."""
    out = []
    if not isinstance(items, list):
        raise ValueError("lista TV no válida")
    for it in items[:MAX_TV]:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name", "")).strip()[:40]
        if it.get("kind") == "browser":
            out.append({"name": name or "Navegador", "kind": "browser"})
            continue
        url = str(it.get("url", "")).strip()[:500]
        if not re.match(r"^https?://[^\s/$.?#][^\s]*$", url, re.I):
            continue
        out.append({"name": name or url, "url": url})
    return out

# Nombres de tecla que acepta el protocolo -> atributo de pynput.keyboard.Key
PYNPUT_KEYS = {
    "ctrl": "ctrl", "alt": "alt", "shift": "shift", "win": "cmd",
    "tab": "tab", "enter": "enter", "esc": "esc", "backspace": "backspace",
    "delete": "delete", "space": "space",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "home": "home", "end": "end", "pgup": "page_up", "pgdn": "page_down",
    "printscreen": "print_screen",
    "vol_up": "media_volume_up", "vol_down": "media_volume_down",
    "mute": "media_volume_mute", "play_pause": "media_play_pause",
    "next": "media_next", "prev": "media_previous",
    **{f"f{i}": f"f{i}" for i in range(1, 13)},
}


def valid_key(name):
    return isinstance(name, str) and (
        name in PYNPUT_KEYS or (len(name) == 1 and name.isprintable())
    )


# ---------------------------------------------------------------- config

def load_config():
    exists = CONFIG_PATH.exists()
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if exists else {}
    changed = not exists
    for k, v in DEFAULT_CONFIG.items():
        if k not in cfg:
            cfg[k] = json.loads(json.dumps(v))
            changed = True
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(9)
        changed = True
    if not cfg.get("id"):
        cfg["id"] = secrets.token_hex(8)                # identidad fija: el móvil reconoce este PC aunque cambie de IP
        changed = True
    if changed:
        save_config(cfg)
    return cfg


def save_config(cfg):
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


# ---------------------------------------------------------------- ventanas (Windows)

class WinApi:
    """Ventana en primer plano y acciones sobre ella. Solo en Windows."""

    SW_MINIMIZE, SW_MAXIMIZE, SW_RESTORE = 6, 3, 9
    WM_CLOSE = 0x0010
    DESKTOP_CLASSES = {"Progman", "WorkerW"}
    IGNORE_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd"}

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.ct = ctypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        u.GetForegroundWindow.restype = w.HWND
        u.GetWindowTextLengthW.argtypes = [w.HWND]
        u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
        u.IsZoomed.argtypes = [w.HWND]
        u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        k.OpenProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
        k.CloseHandle.argtypes = [w.HANDLE]
        self.u, self.k, self.w = u, k, w
        for f, args in (("IsWindowVisible", [w.HWND]), ("IsWindow", [w.HWND]), ("IsIconic", [w.HWND]), ("SetForegroundWindow", [w.HWND]),
                        ("GetWindow", [w.HWND, w.UINT]), ("GetWindowLongW", [w.HWND, ctypes.c_int]), ("FindWindowW", [w.LPCWSTR, w.LPCWSTR])):
            getattr(u, f).argtypes = args
        u.GetWindow.restype = u.FindWindowW.restype = u.GetShellWindow.restype = w.HWND
        self.a = ctypes.windll.advapi32
        self.a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
        self.a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        self.a.GetSidSubAuthorityCount.argtypes, self.a.GetSidSubAuthorityCount.restype = [ctypes.c_void_p], ctypes.POINTER(ctypes.c_ubyte)
        self.a.GetSidSubAuthority.argtypes, self.a.GetSidSubAuthority.restype = [ctypes.c_void_p, w.DWORD], ctypes.POINTER(w.DWORD)
        self.level = self._level(os.getpid()) or 0x2000
        self.shielded = {}    # pid -> si Windows protege sus ventanas de Couchpad
        self.mini = None      # última ventana minimizada desde el móvil: [hwnd, ventana que quedó delante, hora]
        self.paths = {}       # exe -> ruta completa, para sacar su icono
        self.icons = {}       # ruta -> PNG (o None si no tiene)

    def _class(self, hwnd):
        buf = self.ct.create_unicode_buffer(256)
        self.u.GetClassNameW(hwnd, buf, 256)
        return buf.value

    def foreground(self):
        """-> (hwnd, {"title", "exe"}) o (None, None) si no interesa."""
        hwnd = self.u.GetForegroundWindow()
        if not hwnd:
            return None, None
        cls = self._class(hwnd)
        if cls in self.IGNORE_CLASSES:
            return None, None
        if cls in self.DESKTOP_CLASSES:
            return hwnd, {"title": "Escritorio", "exe": "desktop"}
        n = self.u.GetWindowTextLengthW(hwnd)
        buf = self.ct.create_unicode_buffer(n + 1)
        self.u.GetWindowTextW(hwnd, buf, n + 1)
        pid = self.w.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        exe = ""
        h = self.k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            size = self.w.DWORD(1024)
            pbuf = self.ct.create_unicode_buffer(1024)
            if self.k.QueryFullProcessImageNameW(h, 0, pbuf, self.ct.byref(size)):
                exe = os.path.basename(pbuf.value)
                self.paths[exe.lower()] = pbuf.value
            self.k.CloseHandle(h)
        return hwnd, {"title": buf.value, "exe": exe.lower()}

    # ------------------------------------------------ ventanas protegidas y "volver a abrir"

    def _level(self, pid):
        """Nivel de permisos de un proceso (0x2000 normal, 0x3000 administrador). None si Windows no deja mirarlo."""
        ct, w = self.ct, self.w
        h = self.k.OpenProcess(0x1000, False, pid)
        if not h:
            return None
        tok = w.HANDLE()
        try:
            if not self.a.OpenProcessToken(h, 8, ct.byref(tok)):                  # TOKEN_QUERY
                return None
            n, buf = w.DWORD(), ct.create_string_buffer(256)
            if not self.a.GetTokenInformation(tok, 25, buf, 256, ct.byref(n)):    # TokenIntegrityLevel
                return None
            sid = ct.cast(buf, ct.POINTER(ct.c_void_p))[0]
            return self.a.GetSidSubAuthority(sid, self.a.GetSidSubAuthorityCount(sid)[0] - 1)[0]
        finally:
            if tok:
                self.k.CloseHandle(tok)
            self.k.CloseHandle(h)

    def protected(self, hwnd):
        """True si la ventana tiene más permisos que Couchpad (p. ej. el Administrador de tareas).

        Mientras una ventana así está delante, Windows ignora el ratón y el teclado que mandan las apps normales."""
        pid = self.w.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        if pid.value not in self.shielded:
            level = self._level(pid.value)
            if len(self.shielded) > 300:
                self.shielded.clear()
            self.shielded[pid.value] = level is None or level > self.level
        return self.shielded[pid.value]

    def _activate(self, hwnd):
        """Pone una ventana delante. Windows solo hace caso a quien acaba de usar el teclado: se pulsa una tecla vacía."""
        if self.u.IsIconic(hwnd):
            self.u.ShowWindow(hwnd, self.SW_RESTORE)
        for key in (0xE8, 0x12):                                                   # sin asignar; y Alt, si no basta
            self.u.keybd_event(key, 0, 0, 0)
            self.u.SetForegroundWindow(hwnd)
            self.u.keybd_event(key, 0, 2, 0)
            for _ in range(8):
                if self.u.GetForegroundWindow() == hwnd:
                    return True
                time.sleep(0.02)
        return False

    def _next_normal(self, skip):
        """La siguiente ventana que sí se puede manejar, en el orden de Alt+Tab."""
        return next((h for h in self._switchable(40) if h != skip and not self.u.IsIconic(h) and not self.protected(h)), None)

    def minimize(self, hwnd):
        below = next((h for h in self._switchable(40) if h != hwnd and not self.u.IsIconic(h)), None)
        if not below or self.protected(below):                                     # que no quede delante una ventana que bloquea el mando
            self._activate(self._next_normal(hwnd) or self.u.GetShellWindow())
        self.u.ShowWindow(hwnd, self.SW_MINIMIZE)
        if not self._free(12):
            self.escape()
        self.mini = [hwnd, None, time.time()]

    def _free(self, tries=20):
        """True en cuanto delante hay algo que Couchpad sí puede manejar."""
        for _ in range(tries):
            fg = self.u.GetForegroundWindow()
            if fg and not self.protected(fg):
                return True
            time.sleep(0.03)
        return False

    def escape(self):
        """Sale de una ventana protegida. Desde ahí Windows no acepta teclas ni cambios de ventana, pero sí que una
        ventana normal se restaure (y al hacerlo pasa delante). Si no hay ninguna, se termina en el escritorio."""
        back = self._next_normal(None)
        if back:
            self.u.ShowWindow(back, 7)                                             # minimizar sin activar
            self.u.ShowWindow(back, self.SW_RESTORE)
            if self._free():
                return True
        tray = self.u.FindWindowW("Shell_TrayWnd", None)
        if tray:
            self.u.PostMessageW(tray, 0x111, 407, 0)                               # WM_COMMAND: mostrar el escritorio
            if self._free(40):
                return True
        # último recurso: una ventana propia casi invisible toma el turno y se lo pasa al escritorio
        u, w = self.u, self.w
        u.CreateWindowExW.restype = w.HWND
        u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [self.ct.c_int] * 4 + [w.HWND, w.HANDLE, w.HANDLE, self.ct.c_void_p]
        u.DestroyWindow.argtypes = [w.HWND]
        u.SwitchToThisWindow.argtypes = [w.HWND, w.BOOL]
        own = u.CreateWindowExW(0x40000, "STATIC", "Couchpad", 0x10CF0000, -50, -50, 20, 20, None, None, None, None)
        how = ""
        if own:
            for how in ("crear", "restaurar", "cambiar"):
                if how == "restaurar":
                    u.ShowWindow(own, 6)
                    u.ShowWindow(own, self.SW_RESTORE)
                elif how == "cambiar":
                    u.SwitchToThisWindow(own, True)
                if self._free(8):
                    break
            else:
                how = ""
            if how and u.GetShellWindow():
                u.SetForegroundWindow(u.GetShellWindow())
            u.DestroyWindow(own)
            log.info("Salida con ventana propia: %s", how or "no")
            if how and self._free(10):
                return True
        log.info("No se pudo salir de la ventana protegida")
        return False

    def can_reopen(self, fg):
        """True mientras el botón de minimizar deba volver a abrir lo que acaba de minimizar."""
        if not self.mini:
            return False
        hwnd, front, when = self.mini
        if not self.u.IsWindow(hwnd) or not self.u.IsIconic(hwnd):
            self.mini = None
        elif front is None:
            if time.time() - when > 0.5:
                self.mini[1] = fg
        elif fg != front:                                                          # ya está con otra cosa
            self.mini = None
        return self.mini is not None

    # ------------------------------------------------ lista de ventanas y cursor de texto

    SWITCHER_CLASSES = {"MultitaskingViewFrame", "XamlExplorerHostIslandWindow", "ForegroundStaging",
                        "TaskSwitcherWnd", "Windows.UI.Core.CoreWindow"}

    def _exe_of(self, hwnd):
        pid = self.w.DWORD()
        self.u.GetWindowThreadProcessId(hwnd, self.ct.byref(pid))
        h = self.k.OpenProcess(0x1000, False, pid.value)
        if not h:
            return ""
        try:
            size = self.w.DWORD(1024)
            pbuf = self.ct.create_unicode_buffer(1024)
            if self.k.QueryFullProcessImageNameW(h, 0, pbuf, self.ct.byref(size)):
                exe = os.path.basename(pbuf.value).lower()
                self.paths[exe] = pbuf.value
                return exe
        finally:
            self.k.CloseHandle(h)
        return ""

    def _switchable(self, limit=15):
        """Ventanas que salen en Alt+Tab, en el mismo orden (de más a menos reciente)."""
        ct, w = self.ct, self.w
        u = self.u
        dwm = ct.windll.dwmapi
        out = []

        @ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cb(hwnd, _):
            try:
                if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd, 4):          # GW_OWNER
                    return True
                if u.GetWindowLongW(hwnd, -20) & 0x80:                           # WS_EX_TOOLWINDOW
                    return True
                n = u.GetWindowTextLengthW(hwnd)
                if n == 0:
                    return True
                cloaked = ct.c_int(0)
                dwm.DwmGetWindowAttribute(hwnd, 14, ct.byref(cloaked), 4)        # DWMWA_CLOAKED
                if cloaked.value:
                    return True
                cls = self._class(hwnd)
                if cls in self.DESKTOP_CLASSES or cls in self.IGNORE_CLASSES or cls in self.SWITCHER_CLASSES:
                    return True
                out.append(hwnd)
            except Exception:
                pass
            return len(out) < limit

        u.EnumWindows(cb, 0)
        return out

    def alt_tab_windows(self, limit=15):
        out = []
        for hwnd in self._switchable(limit):
            buf = self.ct.create_unicode_buffer(512)
            self.u.GetWindowTextW(hwnd, buf, 512)
            out.append({"title": buf.value, "exe": self._exe_of(hwnd)})
        return out

    def caret_active(self):
        """True si la ventana activa tiene un cursor de texto (se está escribiendo en un cuadro)."""
        ct, w = self.ct, self.w

        class GTI(ct.Structure):
            _fields_ = [("cbSize", w.DWORD), ("flags", w.DWORD), ("hwndActive", w.HWND), ("hwndFocus", w.HWND),
                        ("hwndCapture", w.HWND), ("hwndMenuOwner", w.HWND), ("hwndMoveSize", w.HWND),
                        ("hwndCaret", w.HWND), ("rcCaret", w.RECT)]
        g = GTI()
        g.cbSize = ct.sizeof(GTI)
        if not self.u.GetGUIThreadInfo(0, ct.byref(g)):
            return False
        return bool(g.hwndCaret) or bool(g.flags & 1)                             # GUI_CARETBLINKING

    # ------------------------------------------------ iconos

    def default_browser(self):
        """Ruta del navegador por defecto (desde el registro), o None."""
        try:
            import winreg
            key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                progid = winreg.QueryValueEx(k, "ProgId")[0]
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command") as k:
                cmd = winreg.QueryValueEx(k, None)[0]
            m = re.match(r'\s*"([^"]+)"|\s*(\S+)', cmd)
            path = m.group(1) or m.group(2)
            if path and os.path.exists(path):
                self.paths[os.path.basename(path).lower()] = path
                return path
        except Exception as e:
            log.debug("navegador por defecto: %s", e)
        return None

    def icon_png(self, path, size=96):
        """Icono de un ejecutable en PNG con transparencia, o None."""
        if path in self.icons:
            return self.icons[path]
        png = None
        try:
            png = self._extract(path, size)
        except Exception as e:
            log.debug("icono de %s: %s", path, e)
        self.icons[path] = png
        return png

    def _extract(self, path, size):
        ct, w = self.ct, self.w
        u, g = ct.windll.user32, ct.windll.gdi32

        class ICONINFO(ct.Structure):
            _fields_ = [("fIcon", w.BOOL), ("xHotspot", w.DWORD), ("yHotspot", w.DWORD),
                        ("hbmMask", w.HBITMAP), ("hbmColor", w.HBITMAP)]

        class BIH(ct.Structure):
            _fields_ = [("biSize", w.DWORD), ("biWidth", w.LONG), ("biHeight", w.LONG), ("biPlanes", w.WORD),
                        ("biBitCount", w.WORD), ("biCompression", w.DWORD), ("biSizeImage", w.DWORD),
                        ("biXPelsPerMeter", w.LONG), ("biYPelsPerMeter", w.LONG),
                        ("biClrUsed", w.DWORD), ("biClrImportant", w.DWORD)]

        u.PrivateExtractIconsW.argtypes = [w.LPCWSTR, ct.c_int, ct.c_int, ct.c_int,
                                           ct.POINTER(w.HICON), ct.POINTER(w.UINT), w.UINT, w.UINT]
        u.PrivateExtractIconsW.restype = w.UINT
        u.GetIconInfo.argtypes = [w.HICON, ct.POINTER(ICONINFO)]
        u.DestroyIcon.argtypes = [w.HICON]
        u.GetDC.restype = w.HDC
        u.GetDC.argtypes = [w.HWND]
        u.ReleaseDC.argtypes = [w.HWND, w.HDC]
        g.GetDIBits.argtypes = [w.HDC, w.HBITMAP, w.UINT, w.UINT, ct.c_void_p, ct.POINTER(BIH), w.UINT]
        g.DeleteObject.argtypes = [w.HGDIOBJ]

        hicon = w.HICON()
        got = u.PrivateExtractIconsW(path, 0, size, size, ct.byref(hicon), None, 1, 0)
        if got in (0, 0xFFFFFFFF) or not hicon:
            return None
        ii = ICONINFO()
        data = None
        try:
            if not u.GetIconInfo(hicon, ct.byref(ii)) or not ii.hbmColor:
                return None
            bih = BIH()
            bih.biSize, bih.biWidth, bih.biHeight = ct.sizeof(BIH), size, -size
            bih.biPlanes, bih.biBitCount, bih.biCompression = 1, 32, 0
            buf = ct.create_string_buffer(size * size * 4)
            hdc = u.GetDC(None)
            try:
                if not g.GetDIBits(hdc, ii.hbmColor, 0, size, buf, ct.byref(bih), 0):
                    return None
                data = bytearray(buf.raw)
                if not any(data[3::4]):                    # icono antiguo sin alfa: usar la máscara
                    mbuf = ct.create_string_buffer(size * size * 4)
                    g.GetDIBits(hdc, ii.hbmMask, 0, size, mbuf, ct.byref(bih), 0)
                    mask = mbuf.raw
                    data[3::4] = bytes(0 if mask[i] else 255 for i in range(0, len(mask), 4))
            finally:
                u.ReleaseDC(None, hdc)
        finally:
            if ii.hbmColor:
                g.DeleteObject(ii.hbmColor)
            if ii.hbmMask:
                g.DeleteObject(ii.hbmMask)
            u.DestroyIcon(hicon)
        from PIL import Image
        im = Image.frombuffer("RGBA", (size, size), bytes(data), "raw", "BGRA", 0, 1)
        out = io.BytesIO()
        im.save(out, "PNG")
        return out.getvalue()

    def window_action(self, action):
        if action == "reopen":
            if self.mini and self.u.IsWindow(self.mini[0]):
                self._activate(self.mini[0])
            self.mini = None
            return
        if action == "leave":
            self.escape()
            return
        hwnd, info = self.foreground()
        if not hwnd or info["exe"] == "desktop":
            return
        if action == "min":
            self.minimize(hwnd)
        elif action == "max":
            self.u.ShowWindow(hwnd, self.SW_RESTORE if self.u.IsZoomed(hwnd) else self.SW_MAXIMIZE)
        elif action == "close":
            self.u.PostMessageW(hwnd, self.WM_CLOSE, 0, 0)

    def screen_size(self):
        return self.u.GetSystemMetrics(0), self.u.GetSystemMetrics(1)


# ---------------------------------------------------------------- captura de pantalla

class Grabber:
    """Captura el monitor principal en JPEG (mss + Pillow)."""

    def __init__(self):
        import mss  # noqa: F401  (comprobar que están instalados)
        from PIL import Image  # noqa: F401

    def grab(self, width, quality):
        import mss
        from PIL import Image
        factory = getattr(mss, "MSS", None) or mss.mss
        with factory() as s:
            shot = s.grab(s.monitors[1])
        im = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.BILINEAR)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality)
        return buf.getvalue()


# ---------------------------------------------------------------- entrada

class RealInput:
    """Controla ratón y teclado de verdad con pynput (+ ctypes en Windows)."""

    def __init__(self, winapi=None):
        from pynput.keyboard import Controller as KC, Key
        from pynput.mouse import Controller as MC, Button
        self.kb, self.ms = KC(), MC()
        self.buttons = {"l": Button.left, "r": Button.right, "m": Button.middle}
        self.keys = {n: getattr(Key, a) for n, a in PYNPUT_KEYS.items() if hasattr(Key, a)}
        self.winapi = winapi
        self.win = sys.platform == "win32"
        if self.win:
            import ctypes
            self.user32 = ctypes.windll.user32
        self.rem = [0, 0]

    def _k(self, name):
        return self.keys.get(name, name)

    def press(self, name):
        self.kb.press(self._k(name))

    def release(self, name):
        self.kb.release(self._k(name))

    def move(self, dx, dy):
        self.ms.move(dx, dy)

    def moveto(self, fx, fy):
        """Mueve a una posición relativa (0..1) del monitor principal."""
        if self.winapi:
            w, h = self.winapi.screen_size()
        else:
            w, h = 1920, 1080
        self.ms.position = (int(fx * (w - 1)), int(fy * (h - 1)))

    def button(self, b, down):
        (self.ms.press if down else self.ms.release)(self.buttons[b])

    def wheel(self, v, h):
        """v, h en unidades de Windows (120 = una muesca). v>0 sube, h>0 derecha."""
        if self.win:
            # Windows acepta deltas menores de 120: scroll suave
            if v:
                self.user32.mouse_event(0x0800, 0, 0, v, 0)   # MOUSEEVENTF_WHEEL
            if h:
                self.user32.mouse_event(0x1000, 0, 0, h, 0)   # MOUSEEVENTF_HWHEEL
            return
        self.rem[0] += v
        self.rem[1] += h
        nv, nh = int(self.rem[0] / WHEEL_DELTA), int(self.rem[1] / WHEEL_DELTA)
        self.rem[0] -= nv * WHEEL_DELTA
        self.rem[1] -= nh * WHEEL_DELTA
        if nv or nh:
            self.ms.scroll(nh, nv)

    def type(self, s):
        self.kb.type(s)

    def launch(self, cmd):
        flags = 0x08000000 if self.win else 0  # CREATE_NO_WINDOW
        subprocess.Popen(cmd, shell=True, creationflags=flags)

    def open_url(self, url):
        if self.win:
            os.startfile(url)          # navegador por defecto
        else:
            import webbrowser
            webbrowser.open(url)

    def open_browser(self, path):
        if path:
            subprocess.Popen([path])
        else:
            self.open_url("https://www.google.com")

    def power(self, action):
        """Bloquear, suspender, reiniciar o apagar (reiniciar/apagar con 10 s para cancelar)."""
        if not self.win:
            log.info("[energía] %s (solo funciona en Windows)", action)
            return
        import ctypes
        no_window = 0x08000000
        if action == "lock":
            ctypes.windll.user32.LockWorkStation()
        elif action == "sleep":
            ctypes.windll.powrprof.SetSuspendState(False, False, False)
        elif action == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "10"], creationflags=no_window)
        elif action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "10"], creationflags=no_window)
        elif action == "cancel":
            subprocess.Popen(["shutdown", "/a"], creationflags=no_window)

    def window(self, action):
        if self.winapi:
            self.winapi.window_action(action)
        else:  # sin WinAPI: atajos equivalentes
            combo = {"min": ["win", "down"], "max": ["win", "up"], "close": ["alt", "f4"], "reopen": ["alt", "tab"], "leave": ["win", "d"]}[action]
            ks = [self._k(k) for k in combo]
            for k in ks:
                self.kb.press(k)
            for k in reversed(ks):
                self.kb.release(k)


class Halo:
    """Anillo amarillo alrededor del cursor para verlo de lejos. Ventana transparente que no recibe clics."""

    def __init__(self):
        self.on = False
        self.thread = None

    def set(self, on):
        self.on = bool(on)
        if self.on and not (self.thread and self.thread.is_alive()) and IS_WIN:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        log.info("Cursor resaltado: %s", "sí" if self.on else "no")

    def _run(self):
        try:
            import ctypes
            import tkinter as tk
            from ctypes import wintypes as w
            u = ctypes.windll.user32
            root = tk.Tk()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            key = "#FF00FF"                                  # este color se vuelve transparente
            root.configure(bg=key)
            root.attributes("-transparentcolor", key)
            size = max(100, root.winfo_screenheight() // 8)
            c = tk.Canvas(root, width=size, height=size, bg=key, highlightthickness=0)
            c.pack()
            m = 8
            c.create_oval(m - 3, m - 3, size - m + 3, size - m + 3, outline="#111111", width=3)   # borde oscuro: se ve sobre fondos claros
            c.create_oval(m, m, size - m, size - m, outline="#FFD60A", width=max(6, size // 16))
            c.create_oval(m + 9, m + 9, size - m - 9, size - m - 9, outline="#111111", width=2)
            root.update_idletasks()
            hwnd = u.GetParent(root.winfo_id())
            u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]
            u.SetWindowLongW.argtypes = [w.HWND, ctypes.c_int, ctypes.c_long]
            ex = u.GetWindowLongW(hwnd, -20)
            u.SetWindowLongW(hwnd, -20, ex | 0x80000 | 0x20 | 0x80 | 0x08000000)   # capas, transparente a clics, sin barra de tareas, sin foco
            pt = w.POINT()

            def tick():
                if not self.on:
                    root.destroy()
                    return
                u.GetCursorPos(ctypes.byref(pt))
                root.geometry(f"{size}x{size}+{pt.x - size // 2}+{pt.y - size // 2}")
                root.attributes("-topmost", True)
                root.after(16, tick)
            tick()
            root.mainloop()
        except Exception as e:
            log.warning("No se pudo resaltar el cursor: %s", e)


class Volume:
    """Volumen del sistema con pycaw. Si no está instalado, la app usa las teclas de volumen."""

    def __init__(self):
        import pycaw.pycaw  # noqa: F401  (comprobar que está)

    def _ev(self):
        import comtypes
        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        spk = AudioUtilities.GetSpeakers()
        ev = getattr(spk, "EndpointVolume", None)            # pycaw nuevo
        if ev is None:                                       # pycaw antiguo
            from ctypes import cast, POINTER
            from comtypes import CLSCTX_ALL
            ev = cast(spk.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
        return ev

    def get(self):
        ev = self._ev()
        return round(ev.GetMasterVolumeLevelScalar() * 100), bool(ev.GetMute())

    def set(self, level):
        self._ev().SetMasterVolumeLevelScalar(max(0, min(100, level)) / 100, None)

    def mute(self, on):
        self._ev().SetMute(1 if on else 0, None)


class DryInput:
    """Modo simulación: solo registra lo que haría."""

    def __getattr__(self, name):
        return lambda *a: log.info("[sim] %s %s", name, a)


# ---------------------------------------------------------------- sesión

class Session:
    """Estado de un móvil conectado. Al desconectarse suelta todo lo pulsado."""

    def __init__(self, inp, cfg, winapi=None, volume=None, halo=None):
        self.inp, self.cfg, self.winapi, self.volume, self.halo = inp, cfg, winapi, volume, halo
        self.rv = self.rh = 0.0
        self.held_keys = []
        self.held_btns = set()

    def press(self, k):
        self.inp.press(k)
        if k not in self.held_keys:
            self.held_keys.append(k)

    def release(self, k):
        self.inp.release(k)
        if k in self.held_keys:
            self.held_keys.remove(k)

    def tap(self, k):
        self.press(k)
        self.release(k)

    def combo(self, keys):
        if not isinstance(keys, list) or not 0 < len(keys) <= 5 or not all(map(valid_key, keys)):
            raise ValueError(f"combinación no válida: {keys!r}")
        for k in keys:
            self.press(k)
        for k in reversed(keys):
            self.release(k)

    def scroll(self, y, x):
        self.rv += y * WHEEL_DELTA
        self.rh += x * WHEEL_DELTA
        iv, ih = int(self.rv), int(self.rh)
        self.rv -= iv
        self.rh -= ih
        if iv or ih:
            self.inp.wheel(iv, ih)

    async def handle(self, m):
        t = m.get("t")
        if self.winapi and t in ("c", "bd", "abs", "k", "txt", "at", "app", "tv"):
            self.winapi.mini = None                      # ya se está usando otra ventana: minimizar vuelve a ser minimizar
        if t == "m":
            dx = max(-800, min(800, int(m.get("x", 0))))
            dy = max(-800, min(800, int(m.get("y", 0))))
            self.inp.move(dx, dy)
        elif t == "abs":  # posición absoluta desde la vista de pantalla
            fx = max(0.0, min(1.0, float(m.get("x", 0))))
            fy = max(0.0, min(1.0, float(m.get("y", 0))))
            self.inp.moveto(fx, fy)
            b = m.get("b")
            if b in ("l", "r"):
                for _ in range(max(1, min(3, int(m.get("n", 1))))):   # n=2: doble clic
                    self.inp.button(b, True)
                    self.inp.button(b, False)
        elif t == "c":
            b = m.get("b", "l")
            for _ in range(max(1, min(3, int(m.get("n", 1))))):
                self.inp.button(b, True)
                self.inp.button(b, False)
        elif t == "bd":
            b = m.get("b", "l")
            self.inp.button(b, True)
            self.held_btns.add(b)
        elif t == "bu":
            b = m.get("b", "l")
            self.inp.button(b, False)
            self.held_btns.discard(b)
        elif t == "s":
            self.scroll(max(-20.0, min(20.0, float(m.get("y", 0)))),
                        max(-20.0, min(20.0, float(m.get("x", 0)))))
        elif t == "z":
            d = max(-5, min(5, int(m.get("d", 0))))
            if d:
                self.press("ctrl")
                self.inp.wheel(d * WHEEL_DELTA, 0)
                self.release("ctrl")
        elif t == "k":
            self.combo(m.get("k"))
        elif t == "txt":
            s = str(m.get("s", ""))[:2000]
            if s:
                await asyncio.get_running_loop().run_in_executor(None, self.inp.type, s)
            if m.get("enter"):
                self.tap("enter")
        elif t == "at":  # Alt+Tab con el dial
            a = m.get("a")
            if a == "start":
                wins = []
                if self.winapi:                  # la lista, antes de que aparezca el selector de Windows
                    try:
                        wins = self.winapi.alt_tab_windows()
                    except Exception as e:
                        log.debug("lista de ventanas: %s", e)
                self.press("alt")
                self.tap("tab")
                return {"t": "wins", "list": wins}
            elif a == "next" and "alt" in self.held_keys:
                self.tap("tab")
            elif a == "prev" and "alt" in self.held_keys:
                self.press("shift")
                self.tap("tab")
                self.release("shift")
            elif a == "end":
                if "alt" in self.held_keys:
                    self.release("alt")
        elif t == "wnd":
            a = m.get("a")
            if a in ("min", "max", "close", "reopen", "leave"):
                await asyncio.get_running_loop().run_in_executor(None, self.inp.window, a)
        elif t == "app":
            apps = self.cfg.get("apps", [])
            i = int(m.get("i", -1))
            if 0 <= i < len(apps):
                log.info("Abriendo %s", apps[i]["name"])
                self.inp.launch(apps[i]["cmd"])
        elif t == "tv":
            items = self.cfg.get("tv", [])
            i = int(m.get("i", -1))
            if 0 <= i < len(items):
                it = items[i]
                log.info("Abriendo %s", it.get("name"))
                if it.get("kind") == "browser":
                    self.inp.open_browser(self.winapi.default_browser() if self.winapi else None)
                elif it.get("url"):
                    self.inp.open_url(it["url"])
        elif t == "tvset":
            self.cfg["tv"] = clean_tv(m.get("list"))
            save_config(self.cfg)
            log.info("Sección TV actualizada (%d elementos)", len(self.cfg["tv"]))
        elif t == "power":
            a = m.get("a")
            if a in ("lock", "sleep", "restart", "shutdown", "cancel"):
                log.info("Energía: %s", a)
                if a == "sleep":
                    await asyncio.sleep(0.8)          # que el móvil reciba la respuesta antes de dormir
                await asyncio.get_running_loop().run_in_executor(None, self.inp.power, a)
        elif t == "halo":
            if self.halo:
                self.halo.set(m.get("on"))
        elif t == "vol":
            if "step" in m:                      # sin volumen real: pasos de 2 % con las teclas
                n = max(-50, min(50, int(m["step"])))
                for _ in range(abs(n)):
                    self.tap("vol_up" if n > 0 else "vol_down")
                return None
            vol = self.volume
            if vol is None:
                if "mute" in m:
                    self.tap("mute")
                return {"t": "vol", "level": None, "mute": None}
            if "set" in m:
                vol.set(float(m["set"]))
            if "mute" in m:
                vol.mute(bool(m["mute"]))
            level, muted = vol.get()
            return {"t": "vol", "level": level, "mute": muted}
        elif t == "ping":                                # latido: el móvil sabe así que la conexión sigue viva
            return {"t": "pong"}
        else:
            raise ValueError(f"mensaje desconocido: {t!r}")

    def release_all(self):
        for k in list(reversed(self.held_keys)):
            try:
                self.release(k)
            except Exception:
                pass
        for b in list(self.held_btns):
            try:
                self.inp.button(b, False)
            except Exception:
                pass
        self.held_btns.clear()


# ---------------------------------------------------------------- web

def token_ok(request):
    return secrets.compare_digest(request.query.get("k", ""), request.app["cfg"]["token"])


async def index(request):
    return web.FileResponse(RES / "index.html", headers={"Cache-Control": "no-cache"})


async def manifest(request):
    return web.json_response({
        "name": "Couchpad", "short_name": "Couchpad",
        "start_url": "/", "scope": "/", "display": "fullscreen", "orientation": "portrait",
        "background_color": "#050505", "theme_color": "#050505",
        "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    }, content_type="application/manifest+json")


async def font(request):
    """Las letras de la app van incluidas: la página abre al momento y no depende de internet."""
    name = request.match_info["name"]
    if not re.fullmatch(r"[a-z-]+-\d00\.woff2", name) or not (RES / "fonts" / name).is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(RES / "fonts" / name, headers={"Cache-Control": "max-age=31536000, immutable"})


async def icon(request):
    return web.FileResponse(RES / "icon.png", headers={"Cache-Control": "max-age=86400"})


async def config(request):
    if not token_ok(request):
        raise web.HTTPUnauthorized()
    cfg = request.app["cfg"]
    winapi = request.app["winapi"]
    browser = winapi.default_browser() if winapi else None
    namer = request.app.get("namer")
    return web.json_response({
        "version": VERSION,
        "host": socket.gethostname(),
        "id": request.app["cfg"]["id"],
        "ip": local_ip(),
        "port": request.app["cfg"]["port"],
        "mdns": namer.host if namer and namer.active else "",
        "screen": request.app["grabber"] is not None,
        "icons": winapi is not None,
        "browser": os.path.basename(browser).lower() if browser else "",
        "tv": cfg.get("tv", []),
        "apps": [a["name"] for a in cfg.get("apps", [])],
        "shortcuts": [s for s in cfg.get("shortcuts", []) if all(map(valid_key, s.get("keys", [])))],
    })


async def ping(request):
    """Sin datos sensibles: el móvil comprueba así qué PC responde en una dirección."""
    d = {"app": "mando", "id": request.app["cfg"]["id"], "name": socket.gethostname(), "v": VERSION}
    if is_local(request):
        d["pid"] = os.getpid()
    return web.json_response(d, headers={"Cache-Control": "no-store"})


def is_local(request):
    return request.remote in ("127.0.0.1", "::1")


def origin_ok(origin):
    """Solo páginas servidas desde la red de casa (otro Couchpad) pueden leer respuestas; las de internet, no."""
    try:
        host = urlsplit(origin).hostname or ""
        if host == "localhost" or host.endswith(".local"):
            return True
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


@web.middleware
async def cors(request, handler):
    """El móvil puede cambiar de PC sin recargar: la página de un PC habla con los demás de la red."""
    origin = request.headers.get("Origin", "")
    try:
        res = await handler(request)
    except web.HTTPException as e:
        if origin and origin_ok(origin):
            e.headers["Access-Control-Allow-Origin"] = origin
        raise
    if origin and origin_ok(origin) and not res.prepared:
        res.headers["Access-Control-Allow-Origin"] = origin
        res.headers["Vary"] = "Origin"
    return res


async def peers(request):
    """Otros PCs con Couchpad en la misma red."""
    if not token_ok(request):
        raise web.HTTPUnauthorized()
    namer = request.app.get("namer")
    found = await asyncio.get_running_loop().run_in_executor(None, namer.peers) if namer else []
    return web.json_response({"list": found}, headers={"Cache-Control": "no-store"})


class Pairing:
    """Vincular un móvil sin QR: lo pide el móvil y se acepta en la pantalla del PC."""

    TTL, COOLDOWN = 60, 20

    def __init__(self):
        self.req, self.quiet_until = None, 0

    def ask(self, name):
        now = time.time()
        if now < self.quiet_until or (self.req and self.req["state"] == "wait" and now < self.req["until"]):
            return None                                  # una petición a la vez, y una pausa si se rechaza
        self.req = {"rid": secrets.token_urlsafe(16), "code": f"{secrets.randbelow(90) + 10}", "name": name,
                    "state": "wait", "until": now + self.TTL}
        return self.req

    def answer(self, rid, ok):
        if self.req and self.req["rid"] == rid and self.req["state"] == "wait":
            self.req["state"] = "ok" if ok and time.time() < self.req["until"] else "no"
            if not ok:
                self.quiet_until = time.time() + self.COOLDOWN

    def poll(self, rid):
        r = self.req
        if not r or not secrets.compare_digest(r["rid"], rid):
            return "no"
        if r["state"] == "wait" and time.time() > r["until"]:
            r["state"] = "no"
        return r["state"]


async def pair_ask(request):
    origin = request.headers.get("Origin", "")
    if not origin_ok(origin) or PANEL is None:           # nunca desde una web de internet
        raise web.HTTPForbidden()
    try:
        name = re.sub(r"[^\w .()'-]", "", str((await request.json()).get("name", "")))[:28].strip()
    except Exception:
        name = ""
    pairing = request.app["pairing"]
    r = pairing.ask(name)
    if r is None:
        raise web.HTTPTooManyRequests()
    log.info("Un móvil pide vincularse (%s, %s)", name or "sin nombre", request.remote)
    PANEL.ask_pair(name or T("Un móvil"), r["code"], lambda ok: pairing.answer(r["rid"], ok))
    return web.json_response({"rid": r["rid"], "code": r["code"]})


async def pair_poll(request):
    state = request.app["pairing"].poll(request.query.get("rid", ""))
    d = {"state": state}
    if state == "ok":
        d.update(token=request.app["cfg"]["token"], id=request.app["cfg"]["id"], name=socket.gethostname())
    return web.json_response(d, headers={"Cache-Control": "no-store"})


async def local_cmd(request):
    """Órdenes entre copias de Couchpad en este mismo PC: enseñar la ventana o cerrarse para actualizar."""
    if not is_local(request) or request.headers.get("X-Couchpad") != "1":
        raise web.HTTPForbidden()
    cmd = request.match_info["cmd"]
    if cmd == "show" and PANEL is not None:
        PANEL.show()
    elif cmd == "quit" and request.app["ctl"].get("quit"):
        asyncio.get_running_loop().call_later(0.2, request.app["ctl"]["quit"])
    else:
        raise web.HTTPNotFound()
    return web.json_response({"ok": True})


async def appicon(request):
    """Icono real de una app: /appicon/chrome.exe o /appicon/browser."""
    if not token_ok(request):
        raise web.HTTPUnauthorized()
    winapi = request.app["winapi"]
    if winapi is None:
        raise web.HTTPNotFound()
    name = request.match_info["name"].lower()
    path = winapi.default_browser() if name == "browser" else winapi.paths.get(name)
    if not path:
        raise web.HTTPNotFound()
    png = await asyncio.get_running_loop().run_in_executor(None, winapi.icon_png, path)
    if not png:
        raise web.HTTPNotFound()
    return web.Response(body=png, content_type="image/png", headers={"Cache-Control": "max-age=3600"})


async def screen(request):
    if not token_ok(request):
        raise web.HTTPUnauthorized()
    grabber = request.app["grabber"]
    if grabber is None:
        raise web.HTTPServiceUnavailable(text="Falta mss o Pillow en el PC")
    width = max(320, min(2560, int(request.query.get("w", 1280))))
    quality = max(20, min(90, int(request.query.get("q", 60))))
    try:
        data = await asyncio.get_running_loop().run_in_executor(None, grabber.grab, width, quality)
    except Exception as e:
        log.warning("No se pudo capturar la pantalla: %s", e)
        raise web.HTTPServiceUnavailable(text="No se pudo capturar la pantalla")
    return web.Response(body=data, content_type="image/jpeg", headers={"Cache-Control": "no-store"})


async def watch_window(ws, winapi):
    """Envía al móvil la ventana activa cada vez que cambia."""
    last = None
    if winapi is None:
        await ws.send_json({"t": "win", "title": "", "exe": ""})
        return
    caret = None
    while not ws.closed:
        try:
            hwnd, info = winapi.foreground()
            if info:
                info.update(lock=info["exe"] != "desktop" and winapi.protected(hwnd), back=winapi.can_reopen(hwnd))
            if info and info != last:
                last = info
                await ws.send_json({"t": "win", **info})
            c = winapi.caret_active()
            if c != caret:                       # cuadro de texto activo en el PC: el móvil ofrece el teclado
                caret = c
                await ws.send_json({"t": "caret", "on": c})
        except Exception as e:
            log.debug("ventana activa: %s", e)
        await asyncio.sleep(0.35)


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=8)
    await ws.prepare(request)
    if not token_ok(request):
        log.warning("Conexión rechazada (código incorrecto) desde %s", request.remote)
        await ws.close(code=4001, message=b"token")
        return ws
    # Una sola conexión por móvil: si abre otra (pestaña nueva, reconexión), la anterior se cierra
    cid, live = request.query.get("c", "")[:40], request.app["live"]
    if cid:
        old = live.pop(cid, None)
        live[cid] = ws
        if old is not None and not old.closed:
            asyncio.ensure_future(old.close(code=4002, message=b"replaced"))
    log.info("Móvil conectado: %s", request.remote)
    if PANEL is not None:
        PANEL.phone_connected()
    s = Session(request.app["inp"], request.app["cfg"], request.app["winapi"], request.app["volume"], request.app["halo"])
    watcher = asyncio.create_task(watch_window(ws, request.app["winapi"]))
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            try:
                reply = await s.handle(json.loads(msg.data))
                if reply:
                    await ws.send_json(reply)
            except Exception as e:
                log.warning("Error con %s: %s", msg.data[:120], e)
    finally:
        watcher.cancel()
        s.release_all()
        if live.get(cid) is ws:
            del live[cid]
        log.info("Móvil desconectado: %s", request.remote)
    return ws


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def other_ips(main_ip):
    try:
        ips = {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except Exception:
        return []
    return sorted(ip for ip in ips if ip != main_ip and not ip.startswith("127."))


def mdns_name():
    """Nombre fijo en la red local: couchpad-<nombre del PC>.local"""
    host = re.sub(r"[^a-z0-9-]+", "-", socket.gethostname().lower()).strip("-") or "pc"
    return ("couchpad-" + host)[:63].rstrip("-")


def network_categories():
    """{adaptador: 0 pública, 1 privada, 2 dominio}, preguntando al gestor de redes de Windows (COM, sin PowerShell)."""
    import ctypes
    import uuid
    from ctypes import byref, c_int, c_ulong, c_void_p
    GUID = ctypes.c_byte * 16
    ole = ctypes.oledll.ole32

    def guid(text):
        return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    def call(obj, index, *args):                         # método número "index" de la tabla del objeto
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(c_void_p)))[0]
        fn = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *[c_void_p if hasattr(a, "_obj") else type(a) for a in args])(table[index])
        return fn(obj, *[ctypes.cast(a, c_void_p) if hasattr(a, "_obj") else a for a in args])

    try:
        ole.CoInitializeEx(None, 0)
    except OSError:
        pass                                             # ya estaba iniciado en este hilo
    out, nlm, conns = {}, c_void_p(), c_void_p()
    ole.CoCreateInstance(byref(guid("DCB00C01-570F-4A9B-8D69-199FDBA5723B")), None, 23,
                         byref(guid("DCB00000-570F-4A9B-8D69-199FDBA5723B")), byref(nlm))
    if call(nlm, 9, byref(conns)) < 0:                   # GetNetworkConnections
        return out
    while True:
        conn, got = c_void_p(), c_ulong()
        if call(conns, 8, c_ulong(1), byref(conn), byref(got)) != 0 or not got.value:   # Next
            break
        net, cat, adapter = c_void_p(), c_int(-1), GUID()
        if call(conn, 7, byref(net)) >= 0:               # GetNetwork -> GetCategory, GetAdapterId
            call(net, 18, byref(cat))
            call(conn, 12, byref(adapter))
            out[str(uuid.UUID(bytes_le=bytes(adapter)))] = cat.value
            call(net, 2)                                 # Release
        call(conn, 2)
    call(conns, 2)
    call(nlm, 2)
    return out


def network_private(ip):
    """True si Windows tiene la red de esa IP como privada o de dominio (en una red pública no se anuncia)."""
    if sys.platform != "win32":
        return True
    try:
        import winreg
        # adaptador que tiene esa IP
        guid, base = None, r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
            for i in range(winreg.QueryInfoKey(k)[0]):
                name = winreg.EnumKey(k, i)
                with winreg.OpenKey(k, name) as sub:
                    for value in ("DhcpIPAddress", "IPAddress"):
                        try:
                            v = winreg.QueryValueEx(sub, value)[0]
                        except OSError:
                            continue
                        if ip == v or (isinstance(v, list) and ip in v):
                            guid = name.strip("{}").lower()
        cats = network_categories()
        cat = cats.get(guid)
        log.info("Tipo de red: %s", {0: "pública", 1: "privada", 2: "dominio"}.get(cat, "desconocida"))
        return cat in (1, 2)
    except Exception as e:
        log.warning("No se pudo saber el tipo de red: %s", e)
        return False


class Namer(threading.Thread):
    """Anuncia el PC como <nombre>.local por mDNS, para que el enlace del móvil no dependa de la IP.

    Solo en redes privadas, y se puede desactivar desde el icono del reloj. Si la IP cambia, se actualiza."""

    def __init__(self, cfg, port):
        super().__init__(daemon=True)
        self.cfg, self.port = cfg, port
        self.name = mdns_name()
        self.active = False                              # True mientras se está anunciando
        self.zc = self.info = None
        self.ip = None
        self.seen, self.browser = set(), None
        self.wake = threading.Event()

    @property
    def host(self):
        return f"{self.name}.local"

    def _stop_announce(self):
        if self.zc:
            try:
                self.zc.unregister_all_services()
                self.zc.close()
            except Exception:
                pass
        self.zc = self.info = None
        if self.active:
            log.info("Nombre %s retirado", self.host)
        self.active = False

    def _announce(self, ip):
        from zeroconf import ServiceBrowser, ServiceInfo, Zeroconf
        # De cero cada vez: tras cambiar de red o suspender el PC, los sockets viejos dejan de oír a los móviles
        self._stop_announce()
        info = ServiceInfo("_http._tcp.local.", f"Couchpad ({self.name})._http._tcp.local.",
                           addresses=[socket.inet_aton(ip)], port=self.port, server=f"{self.host}.",
                           properties={"app": "couchpad", "id": self.cfg["id"], "name": socket.gethostname(), "v": VERSION})
        self.zc = Zeroconf()
        self.zc.register_service(info, allow_name_change=True)
        self.seen = set()
        self.browser = ServiceBrowser(self.zc, "_http._tcp.local.", self)
        self.info, self.active = info, True
        log.info("Anunciado en la red como %s (%s)", self.host, ip)

    # avisos de ServiceBrowser
    def add_service(self, zc, type_, name):
        if name.startswith("Couchpad ("):
            self.seen.add(name)

    def update_service(self, zc, type_, name):
        self.add_service(zc, type_, name)

    def remove_service(self, zc, type_, name):
        self.seen.discard(name)

    def peers(self):
        """[{id, name, host, ip, port}] de los demás PCs con Couchpad."""
        zc, out = self.zc, []
        for name in sorted(self.seen):
            try:
                i = zc.get_service_info("_http._tcp.local.", name, timeout=1200) if zc else None
                if not i:
                    continue
                pr = {k.decode(): (v or b"").decode(errors="replace") for k, v in i.properties.items()}
                if pr.get("app") != "couchpad" or not pr.get("id") or pr["id"] == self.cfg["id"]:
                    continue
                addrs = i.parsed_addresses()
                out.append({"id": pr["id"][:40], "name": pr.get("name", "PC")[:40], "host": (i.server or "").rstrip("."),
                            "ip": next((a for a in addrs if "." in a), ""), "port": i.port})
            except Exception as e:
                log.debug("otro PC (%s): %s", name, e)
        return out

    def refresh(self):
        self.wake.set()

    def run(self):
        checked = {}                                     # ip -> (privada, cuándo se comprobó)
        last = time.time()
        while True:
            slept, last = time.time() - last > 75, time.time()     # el bucle dura 30 s: si han pasado más, el PC ha dormido
            try:
                ip = local_ip()
                want = self.cfg.get("mdns", True) and not ip.startswith("127.")
                if want:
                    priv, t = checked.get(ip, (None, 0))
                    if priv is None or time.time() - t > 300:
                        priv = network_private(ip)
                        checked[ip] = (priv, time.time())
                        if not priv:
                            log.info("Red pública o desconocida: no se anuncia el nombre %s", self.host)
                    want = priv
                if want and (not self.active or ip != self.ip or slept):
                    self._announce(ip)
                    self.ip = ip
                elif not want and self.active:
                    self._stop_announce()
            except Exception as e:
                log.warning("Nombre en la red no disponible: %s", e)
                self._stop_announce()
            self.wake.wait(30)
            self.wake.clear()


# ---------------------------------------------------------------- escritorio de Windows
# Icono junto al reloj, ventana con el QR, inicio con Windows y permiso del firewall.

APP_NAME = "Couchpad"
LEGACY_NAME = "Mando PC"                                # nombre anterior (hasta la 1.1.1)
NAMER = None                                            # anuncio del nombre .local (si zeroconf está instalado)
PANEL = None                                            # ventana de Couchpad (panel.py)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NO_WINDOW = 0x08000000
IS_WIN = sys.platform == "win32"


def _startup_lnks():
    folder = Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"
    return [folder / f"{APP_NAME}.lnk", folder / f"{LEGACY_NAME}.lnk"]


def _run_value(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def autostart_command():
    if FROZEN:
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    return f'"{pyw if pyw.exists() else exe}" "{Path(__file__).resolve()}"'


class StoreStartup:
    """"Iniciar con Windows" en la versión de Microsoft Store: lo lleva Windows, no el registro."""
    TASK = "CouchpadStartup"                             # el mismo nombre que en store/AppxManifest.xml

    def _run(self, action):
        out = []

        def work():
            try:
                from winrt.windows.applicationmodel import StartupTask, StartupTaskState as St

                async def go():
                    task = await StartupTask.get_async(self.TASK)
                    if action == "on":
                        state = await task.request_enable_async()
                        if state == St.DISABLED_BY_USER:   # quitado en Ajustes: solo puede volver a activarlo la persona
                            os.startfile("ms-settings:startupapps")
                    elif action == "off":
                        task.disable()
                    return task.state in (St.ENABLED, St.ENABLED_BY_POLICY)
                out.append(asyncio.run(go()))
            except Exception as e:
                log.warning("No se pudo cambiar el inicio con Windows: %r", e)
        t = threading.Thread(target=work, daemon=True)     # en su propio hilo: el de la ventana no puede esperar a WinRT
        t.start()
        t.join(5)
        return bool(out and out[0])

    def enabled(self):
        return self._run("get")

    def set(self, on):
        return self._run("on" if on else "off")


def autostart_enabled():
    if not IS_WIN:
        return False
    if STORE:
        return StoreStartup().enabled()
    if _run_value(APP_NAME) is not None or _run_value(LEGACY_NAME) is not None:
        return True
    return any(p.exists() for p in _startup_lnks())


def set_autostart(on):
    if not IS_WIN:
        return
    if STORE:
        log.info("Iniciar con Windows: %s", "sí" if StoreStartup().set(on) else "no")
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass
        try:                                            # entrada con el nombre antiguo
            winreg.DeleteValue(k, LEGACY_NAME)
        except OSError:
            pass
    for lnk in _startup_lnks():                         # accesos directos antiguos de los .bat
        try:
            lnk.unlink()
        except OSError:
            pass
    log.info("Iniciar con Windows: %s", "sí" if on else "no")


MDNS_RULE = APP_NAME + " mDNS"
ALLOW_FLAG = "--permitir-red"                           # copia elevada de Couchpad que solo añade las reglas y se cierra


def _rule_exists(name):
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
                           capture_output=True, creationflags=NO_WINDOW, timeout=10)
        return r.returncode == 0
    except Exception:
        return True                                     # ante la duda, no molestar


def firewall_ok():
    return not IS_WIN or STORE or _rule_exists(APP_NAME) or _rule_exists(LEGACY_NAME)   # la regla antigua sigue valiendo (mismo puerto)


def add_firewall_rules(port):
    """Ya con permiso de administrador (instalador o copia elevada): deja entrar al móvil por el puerto de Couchpad."""
    for name, rule in ((APP_NAME, f"protocol=TCP localport={port} profile=private,public,domain"),
                       (MDNS_RULE, "protocol=UDP localport=5353 profile=private,domain")):
        for args in (["delete", "rule", f"name={name}"],
                     ["add", "rule", f"name={name}", "dir=in", "action=allow", *rule.split()]):
            subprocess.run(["netsh", "advfirewall", "firewall", *args], capture_output=True, creationflags=NO_WINDOW)


def request_firewall(port):
    """Pide el permiso a Windows una vez. El aviso lleva el nombre y el icono de Couchpad, no los de cmd.exe."""
    if firewall_ok():
        return True
    import ctypes
    args = f"{ALLOW_FLAG} {port}" if FROZEN else f'"{Path(__file__).resolve()}" {ALLOW_FLAG} {port}'
    if ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, args, None, 0) <= 32:
        log.info("Permiso de red rechazado")
        return False
    for _ in range(40):
        time.sleep(0.4)
        if firewall_ok():
            log.info("Permiso de red concedido")
            return True
    return False


def local_call(port, path, post=False):
    """Habla con otra copia de Couchpad en este PC. None si no responde."""
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method="POST" if post else "GET",
                                 headers={"X-Couchpad": "1"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=2) as r:
            return json.loads(r.read())
    except Exception:
        return None


def port_owner(port):
    """PID de quien escucha en el puerto (para versiones antiguas, que no lo dicen ellas)."""
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                             creationflags=NO_WINDOW, timeout=10).stdout
        for line in out.splitlines():
            p = line.split()
            if len(p) >= 5 and p[1].endswith(f":{port}") and p[2].endswith(":0") and p[-1].isdigit():
                return int(p[-1])
    except Exception as e:
        log.warning("No se pudo ver qué usa el puerto %s: %s", port, e)
    return None


def autostart_points_elsewhere():
    """True si el inicio con Windows apunta a otra copia (p. ej. el script antiguo de los .bat)."""
    if not IS_WIN:
        return False
    if any(p.exists() for p in _startup_lnks()) or _run_value(LEGACY_NAME) is not None:
        return True
    cmd = _run_value(APP_NAME)
    return cmd is not None and cmd != autostart_command()


def port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            if IS_WIN:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))
            return False
        except OSError:
            return True


def handle_running_copy(port):
    """Si ya hay un Couchpad en marcha: la misma versión enseña su ventana; una distinta se cierra y sigue esta.

    -> "libre" (seguir), "abierto" (ya estaba, no hay nada que hacer) o "ocupado" (otro programa)."""
    if not port_busy(port):
        return "libre"
    other = local_call(port, "/ping")
    if not other or other.get("app") != "mando":
        return "ocupado"
    if other.get("v") == VERSION and local_call(port, "/local/show", post=True):
        return "abierto"
    if not local_call(port, "/local/quit", post=True) and IS_WIN:
        pid = other.get("pid") or port_owner(port)
        if pid and pid != os.getpid():
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NO_WINDOW)
    log.info("Copia anterior (%s) cerrada: sigue la %s", other.get("v", "antigua"), VERSION)
    for _ in range(40):
        time.sleep(0.25)
        if not port_busy(port):
            return "libre"
    return "ocupado"


class ServerThread(threading.Thread):
    """El servidor web en segundo plano, para que el hilo principal lleve el icono."""

    def __init__(self, app, port):
        super().__init__(daemon=True)
        self.app, self.port = app, port
        self.ready, self.error, self.loop = threading.Event(), None, None

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        runner = web.AppRunner(self.app, access_log=None)
        try:
            self.loop.run_until_complete(runner.setup())
            self.loop.run_until_complete(web.TCPSite(runner, "0.0.0.0", self.port).start())
        except Exception as e:                          # puerto ocupado u otro fallo al arrancar
            self.error = e
            self.ready.set()
            try:
                self.loop.run_until_complete(runner.cleanup())
            except Exception:
                pass
            return
        self.ready.set()
        self.loop.run_forever()
        self.loop.run_until_complete(runner.cleanup())

    def stop(self):
        if self.loop:
            self.loop.call_soon_threadsafe(self.loop.stop)


def heal_autostart():
    """Si "Iniciar con Windows" está activo pero apunta a otra copia o ruta (p. ej. un .exe movido), lo corrige."""
    if not (IS_WIN and FROZEN) or STORE:
        return
    try:
        log.info("Inicio con Windows: %s", _run_value(APP_NAME) or "desactivado")
        if autostart_enabled() and autostart_points_elsewhere():
            set_autostart(True)
            log.info("Inicio con Windows corregido para apuntar a %s", sys.executable)
    except Exception as e:
        log.warning("No se pudo revisar el inicio con Windows: %s", e)


def run_tray(on_quit):
    import pystray
    from PIL import Image

    def quit_(icon, item=None):
        icon.visible = False
        icon.stop()
        on_quit()

    menu = pystray.Menu(
        pystray.MenuItem(T("Abrir Couchpad"), lambda icon, item: PANEL.show(), default=True),
        pystray.MenuItem(T("Iniciar con Windows"), lambda icon, item: set_autostart(not autostart_enabled()),
                         checked=lambda item: autostart_enabled()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(T("Salir"), quit_),
    )
    icon = pystray.Icon("Couchpad", Image.open(RES / "icon.png"), "Couchpad", menu)
    return icon, quit_


def main():
    global PANEL, NAMER
    if ALLOW_FLAG in sys.argv:                           # copia elevada: añade las reglas del firewall y termina
        add_firewall_rules(int(sys.argv[sys.argv.index(ALLOW_FLAG) + 1]))
        return
    # Sin consola (.exe o arranque automático con pythonw): el registro va a mando.log
    handlers = None
    if FROZEN or sys.stdout is None or sys.stderr is None:
        handlers = [logging.FileHandler(DATA / "couchpad.log", encoding="utf-8")]
    logging.getLogger("comtypes").setLevel(logging.ERROR)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%d/%m %H:%M:%S",
                        handlers=handlers)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if sys.platform == "win32":
        try:  # coordenadas reales en pantallas con escalado
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass

    if "--diagnostico" in sys.argv:                      # lo usa la prueba automática del paquete de la Store
        seen = [autostart_enabled()]
        for on in (True, False):
            set_autostart(on)
            seen.append(autostart_enabled())
        log.info("Diagnóstico: Store=%s red=%s inicio=%s", STORE, firewall_ok(), seen)
        return

    cfg = load_config()
    simulate = "--simular" in sys.argv

    winapi = None
    if sys.platform == "win32":
        try:
            winapi = WinApi()
        except Exception as e:
            log.warning("Sin información de ventanas: %s", e)

    grabber = None
    try:
        grabber = Grabber()
    except Exception:
        log.warning("Vista de pantalla desactivada: instala mss y Pillow (pip install -r requirements.txt)")

    inp = None
    if not simulate:
        try:
            inp = RealInput(winapi)
        except Exception as e:
            log.warning("No se pudo controlar ratón/teclado (%s). Arrancando en modo simulación.", e)
            simulate = True
    if simulate:
        inp = DryInput()

    app = web.Application(middlewares=[cors])
    app["live"], app["pairing"], app["ctl"] = {}, Pairing(), {}
    volume = None
    if sys.platform == "win32" and not simulate:
        try:
            volume = Volume()
            volume.get()
        except Exception as e:
            volume = None
            log.warning("Volumen exacto no disponible (instala pycaw); se usarán las teclas de volumen: %s", e)
    app["cfg"], app["inp"], app["winapi"], app["grabber"], app["volume"] = cfg, inp, winapi, grabber, volume
    app["halo"] = Halo()
    app.router.add_get("/", index)
    app.router.add_get("/config", config)
    app.router.add_get("/manifest.webmanifest", manifest)
    app.router.add_get("/icon.png", icon)
    app.router.add_get("/fonts/{name}", font)
    app.router.add_get("/appicon/{name}", appicon)
    app.router.add_get("/screen", screen)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/ping", ping)
    app.router.add_get("/peers", peers)
    app.router.add_post("/pair", pair_ask)
    app.router.add_get("/pair", pair_poll)
    app.router.add_post("/local/{cmd}", local_cmd)
    app["namer"] = None
    try:
        import zeroconf  # noqa: F401
        NAMER = app["namer"] = Namer(cfg, cfg["port"])

        async def start_namer(app):
            if not NAMER.is_alive():
                NAMER.start()
        app.on_startup.append(start_namer)
    except Exception as e:
        log.warning("Sin nombre fijo en la red (instala zeroconf): %s", e)

    ip = local_ip()
    url = f"http://{ip}:{cfg['port']}/?k={cfg['token']}"
    log.info("Couchpad %s en marcha en %s", VERSION, url.split("?")[0])
    print(T("\n  Couchpad {0} en marcha", VERSION) + (T("  (MODO SIMULACIÓN)") if simulate else ""))
    print(T("  Abre esto en el móvil (misma Wi-Fi):\n"))
    print("  " + url + "\n")
    others = other_ips(ip)
    if others:
        print(T("  Si no carga, prueba cambiando la IP por: {0}\n", ", ".join(others)))
    try:
        import qrcode
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)
    except Exception:
        pass
    # Con icono junto al reloj si se puede (pystray); si no, como siempre, en primer plano
    tray = "--sin-icono" not in sys.argv
    if tray:
        try:
            import pystray  # noqa: F401
        except Exception as e:
            log.warning("Sin icono junto al reloj (instala pystray): %s", e)
            tray = False

    if not tray:
        print(T("  Ctrl+C para cerrar.\n"))
        try:
            web.run_app(app, host="0.0.0.0", port=cfg["port"], print=None, access_log=None)
        except OSError as e:
            log.error("No se pudo abrir el puerto %s: ¿ya hay otro Couchpad en marcha? (%s)", cfg["port"], e)
            print(T("\n  El puerto {0} está ocupado por otro programa.\n", cfg["port"]))
        return

    from panel import Panel
    port = cfg["port"]
    PANEL = Panel(lambda: f"http://{local_ip()}:{port}/?k={cfg['token']}", T, RES, get_autostart=autostart_enabled,
                  set_autostart=set_autostart, windows=IS_WIN)

    state = handle_running_copy(port)
    if state == "abierto":
        return
    if state == "ocupado":
        log.error("El puerto %s lo usa otro programa", port)
        PANEL.show_error(T("Otro programa está usando el puerto {0}", port), T("Ciérralo y vuelve a abrir Couchpad."))
        PANEL.wait_closed()
        return
    first = not cfg.get("welcomed")
    if "--autoinicio" in sys.argv:                       # casilla marcada en el instalador
        set_autostart(True)
    # El permiso va antes de abrir el puerto: así Windows no saca además su propio aviso del firewall
    if IS_WIN and not cfg.get("firewall_asked") and not firewall_ok():
        PANEL.ask_firewall(lambda: request_firewall(port))
        cfg["firewall_asked"] = True
        save_config(cfg)

    PANEL.connected = lambda: bool(app["live"])
    srv = ServerThread(app, port)
    srv.start()
    srv.ready.wait(15)
    if srv.error:
        log.error("No se pudo abrir el puerto %s: %s", port, srv.error)
        return
    heal_autostart()
    if first:
        cfg["welcomed"] = True
        save_config(cfg)
    if first or "--ventana" in sys.argv:
        PANEL.show()
    try:
        tray_icon, quit_ = run_tray(srv.stop)
        app["ctl"]["quit"] = lambda: threading.Thread(target=quit_, args=(tray_icon,), daemon=True).start()
        tray_icon.run()
    except Exception as e:                              # sin escritorio disponible: seguir sin icono
        log.warning("No se pudo mostrar el icono (%s); sigue funcionando sin él", e)
        app["ctl"]["quit"] = srv.stop
        try:
            srv.join()
        except KeyboardInterrupt:
            pass
    srv.stop()
    srv.join(3)
    log.info("Couchpad cerrado")


if __name__ == "__main__":
    main()
