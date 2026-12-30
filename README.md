<p align="center">
  <img src="icon.png" width="96" alt="">
</p>

<h1 align="center">Couchpad</h1>

<p align="center">
  <b>Turn your phone into a couch remote for your Windows PC.</b><br>
  Trackpad, window switching, media controls, your streaming sites and a live view of your screen,<br>
  designed to be used with one thumb, from the sofa or the bed.<br>
  <sub>Formerly known as <i>Mando PC</i>.</sub>
</p>

<p align="center">
  <a href="https://apps.microsoft.com/detail/9PCFPKPJDK4Q"><b>⬇ Get it from Microsoft Store</b></a> ·
  <a href="https://civercras.github.io/couchpad/">Website</a> ·
  <a href="#features">Features</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#building-from-source">Build from source</a>
</p>

<p align="center">
  <a href="docs/video/couchpad-promo.mp4"><img src="docs/screenshots/promo.gif" width="300" alt="Animated pixel-art scene: someone in bed can't reach the mouse, so they use Couchpad on their phone"></a>
</p>

<p align="center"><a href="docs/video/couchpad-promo.mp4"><b>▶ Watch the 47-second video</b></a> (with sound)</p>

<p align="center">
  <img src="docs/screenshots/hero.png" alt="Couchpad on three phones: light theme, dark theme and the PC switcher">
</p>

---

## Why

Remote desktop apps mirror your screen, but controlling a PC from the couch with them is clumsy: tiny targets, no shortcuts, no precision. **Couchpad is built like a remote, not a mirror.** You keep looking at your big screen; the phone gives you a trackpad, the right buttons for whatever app is in front, and nothing else.

- **Nothing to install on the phone.** It runs in the phone's browser and can be added to the home screen like an app.
- **Quick on the PC.** Install, scan the QR code, done.
- **One phone, all your PCs.** Switch between them from a menu.
- **Private by design.** Everything stays on your home network: no accounts, no cloud, no tracking. See the [privacy policy](PRIVACY.md).

## Getting started

1. Install Couchpad from the **[Microsoft Store](https://apps.microsoft.com/detail/9PCFPKPJDK4Q)**, or download **`Couchpad-Setup.exe`** from [Releases](../../releases/latest). If you already have the `.exe` version, uninstall it before moving to the Store one. Windows asks for permission **once**, so your phone can connect.
2. Couchpad opens with a **QR code**. Scan it with your phone's camera. The phone must be on the same Wi-Fi as the PC.
3. Optional: in Chrome, tap **⋮ → Add to Home screen** to get an app icon.

A short interactive tutorial walks you through everything the first time. Couchpad then lives in the system tray, next to the clock: click it to show the QR code again, toggle **Start with Windows** or quit.

**Prefer not to install?** `Couchpad.exe`, on the same page, is the portable version: a single file you can run from anywhere.

> **"Windows protected your PC"?** Couchpad isn't signed with a paid code-signing certificate, so SmartScreen may warn you the first time. Click **More info → Run anyway**. You can read every line of the source here, or build it yourself.

## Features

### A trackpad that feels right

<img src="docs/screenshots/home-dark.png" width="260" align="right" alt="Home screen in the dark theme">

- **One finger** moves the cursor, with acceleration: slow for precision, fast to cross the screen.
- **Tap** to click, **double tap** to double-click, **two-finger tap** for right click, **double tap and drag** to drag things around or select, just like a laptop touchpad.
- **Two fingers** to scroll (with inertia), **pinch** to zoom, the **right edge** works as a scroll bar.
- **Three fingers**: up for Task View, down for the desktop, sideways to switch virtual desktops.
- **Adjustable size**: hold the little bar on top of the trackpad and drag it to bring everything within reach of your thumb.
- **Landscape mode**: card on one side, trackpad on the other. Pick which side in Settings.

<br clear="right">

### The window dial

<img src="docs/screenshots/dial.gif" width="390" align="right" alt="Holding the dial: open windows slide by with their icons">

The capsule under the card is Alt+Tab, reimagined for a touch screen.

- **Tap** it to jump back to the previous window.
- **Hold and slide** to flip through your open windows. Each notch is one window, with a light vibration, and their icons slide past on the phone so you know where you are. Let go to switch.

<br clear="right">

### Several PCs, one remote

<img src="docs/screenshots/pcs.png" width="260" align="right" alt="The PC switcher, open under the connection status">

Tap the PC's name at the top to see every PC running Couchpad on your network, and tap one to switch.

- **The first time**, the phone and the PC show the same number. Check that they match and accept on the PC. No second QR code.
- **It remembers** the last PC you used.
- The phone shortcut opens through the PC you added it from, so that PC has to be on. From there you can control the others.

<br clear="right">

### Smart buttons for the app in front

The card at the top always shows the app you're using on the PC, with its real icon, minimize / maximize / close buttons (close asks for a second tap), and **four shortcuts that change with the app**:

| App in front | Buttons |
|---|---|
| Browser | Back · Reload · New tab · Find |
| YouTube, Netflix, Twitch and other video sites | Rewind · Play/Pause · Forward · Fullscreen |
| Stremio | Rewind · Play/Pause · Forward · Fullscreen |
| Spotify and music players | Previous · Play/Pause · Next · Mute |
| PowerPoint | Previous slide · Start show · Next slide · End show |
| File Explorer | Back · Up · New folder · Rename |
| Documents and editors | Copy · Paste · Undo · Save |
| Desktop | File Explorer · Search · Task View · Windows settings |

### See your screen

<img src="docs/screenshots/screen.png" width="260" align="right" alt="Screen view with smart buttons and the dial">

Tap the card to see your PC on the phone.

- **Tap** anywhere to click exactly there, **double tap** to double-click, **double tap and drag** to drag.
- **Hold** for a magnifier, so you can aim precisely; let go to click.
- **Pinch** to zoom in, drag to move around.
- The **dial** and the **keyboard** sit under your thumb, a **scroll line** runs along the side, and the top bar only has back and **show desktop**.
- Playback and slide controls appear when a video, music or a presentation is in front, and stay out of the way otherwise.
- Rotate the phone for a bigger picture: controls move to the edges.

<br clear="right">

### Quick menu

<img src="docs/screenshots/volume.png" width="260" align="right" alt="Quick menu with the volume slider">

The round button opens a radial menu. Hold and slide to an option, or tap and choose.

- **TV**: your streaming sites, one tap away.
- **Volume**: a vertical slider like the one on your phone. Drag from anywhere to change it from its current level; tap again to mute.
- **Desktop** and **Keyboard**.
- **Power**: lock, sleep, restart or shut down. Hold to confirm, with 10 seconds to cancel.

<br clear="right">

### TV

<img src="docs/screenshots/tv.png" width="260" align="right" alt="TV section">

YouTube, Netflix, Prime Video, Disney+, Twitch, Spotify and your default browser, opened on the PC with one tap.

- **Long press** to edit: icons wiggle and can be removed.
- **+** adds sites from a catalog (Max, Filmin, RTVE Play, DAZN, Crunchyroll…) or any address you type.

<br clear="right">

### And also

- **Type from your phone**: when a text box is active on the PC, a **Write** button appears. Use your phone's keyboard, or dictate.
- **Cursor magnifier**: a round lens follows the mouse and enlarges what's under it, so you can read it from across the room. It fades away when the mouse stops.
- **Haptics**: every action has its own vibration pattern, so you can use the app without looking at it.
- **Copy, paste, undo, select all and save** in the keyboard panel, along with a full set of special keys.

## Themes

<p align="center">
  <img src="docs/screenshots/home-dark.png" width="230" alt="Dark theme">
  &nbsp;
  <img src="docs/screenshots/home-aero.png" width="230" alt="Light theme, Frutiger Aero">
  &nbsp;
  <img src="docs/screenshots/luna.png" width="230" alt="Secret theme">
</p>

**Dark** (default), **Light** in a Frutiger Aero style, with glossy buttons, drifting clouds and bubbles, and a **secret theme** for those who find the easter egg.

<p align="center">
  <img src="docs/screenshots/landscape.png" width="720" alt="Landscape layout">
</p>

## How it works

```
 Phone (browser)                     Windows PC
┌──────────────────┐   Wi-Fi    ┌──────────────────────────────┐
│ index.html       │ ─────────▶ │ server.py                    │
│ touch + gestures │ WebSocket  │ mouse · keyboard · windows   │
│                  │ ◀───────── │ volume · screen capture      │
└──────────────────┘            └──────────────────────────────┘
```

- **`server.py`** (Python, aiohttp) serves the interface to the phone and turns its messages into mouse moves, clicks, key presses and window actions. It also reports the active window, lists open windows for the dial, extracts app icons, captures the screen and reads the system volume.
- **`panel.py`** draws the window you see on the PC, in the same style as the phone.
- **`index.html`** is the entire phone interface in a single file: plain HTML, CSS and JavaScript, no frameworks.
- The link in the QR code carries a **random access key**. Without it, nobody else on your network can control the PC.
- **A link that survives IP changes.** On private networks the PC announces itself as `couchpad-<pc-name>.local` (mDNS, like a printer or a Chromecast). After you scan the QR, the phone switches to that address when it can, so the home-screen shortcut keeps working even if the router gives the PC a new IP. It's never announced on public networks.
- **Pairing a second PC** needs someone to accept it on that PC, after checking that both screens show the same number.
- Settings are stored in `%APPDATA%\Couchpad`.

## Building from source

Requires Windows and Python 3.10+.

```bash
pip install -r requirements.txt
python server.py              # with the tray icon
python server.py --sin-icono  # in the console, no tray icon
python server.py --simular    # dry run: logs actions instead of moving the mouse
```

To build the executable yourself, run `compilar.bat`. It creates `dist\Couchpad.exe` with PyInstaller. The installer is built from `installer/couchpad.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php).

On every push to `main`, a GitHub Actions workflow builds both files on Windows, installs Couchpad and tests it by connecting the way a phone would. When `VERSION` in `server.py` changes, it also publishes the matching release (for example `v1.5`).

## Notes

- The interface is in **English** and **Spanish**. It follows your phone's language, and you can switch it in Settings. The PC side (window and tray menu) follows the Windows language.
- Couchpad controls a **Windows** PC. The phone side works in any modern mobile browser; it's designed and tested for Android with Chrome.
- Windows doesn't let normal apps control windows that run as administrator, such as Task Manager. When one is in front, the phone says so and offers to leave it.
- Some things depend on Windows and the app you're using: a few browsers don't report text fields (so the **Write** button may not appear there), and the cursor magnifier can't draw over exclusive-fullscreen games or enlarge copy-protected video.

## License

[MIT](LICENSE) © 2026 Pablo Grasa
