## Download

- **[Microsoft Store](https://apps.microsoft.com/detail/9PCFPKPJDK4Q)** (easiest): no warnings, and it updates itself. New versions can take a few days to appear there. If you already use the `.exe` version, uninstall it first.
- **`Couchpad-Setup.exe`**: installs Couchpad and opens it with a QR code. Scan it with your phone and you're done.
- **`Couchpad.exe`**: portable version, a single file with no install.

Nothing to install on the phone. If you already use Couchpad, your settings and paired phone carry over.

> **"Windows protected your PC"?** The app isn't signed with a paid certificate yet. Click **More info → Run anyway**. The full source is in this repository.

## What's new in 1.6

- **Cursor magnifier.** A round lens follows the mouse and shows what's under it at double size, so you can read it from the couch. It fades away when the mouse stops. It replaces the yellow ring: turn it on in Settings on the phone.
- **Snappier trackpad.** Phones put their Wi-Fi to sleep between touches, so the first move could arrive late and jump. The phone now wakes the connection the moment you touch it.

## What's new in 1.5.2

- **No more getting stuck behind Task Manager.** Windows blocks the mouse and keyboard of normal apps while an administrator window is in front. Minimizing a window no longer leaves you behind one, and if you end up there anyway, the phone tells you and offers a way out.
- **Minimize again to reopen.** After minimizing a window, the same button brings it back until you start using something else.
- Ready for the Microsoft Store.

## What's new in 1.5

- **Several PCs.** Tap the PC's name at the top of the phone to switch between the PCs running Couchpad on your network. New ones are added by checking that a number matches, without another QR code.
- **Reconnects in a moment.** Opening and closing the app several times, or letting the phone sleep, could leave it stuck on a dead connection. The connection has been rewritten: it notices and recovers on its own.
- **A proper Windows app.** New installer, and a single Couchpad-styled window instead of the old message boxes. Windows asks for permission once. The tray menu is down to three options.
- **Simpler screen view.** Only back and show desktop stay on top. Playback and slide controls appear when they apply; copy, paste, undo and save are in the keyboard panel.
- **Status and settings stay at the top**, whatever the size of the trackpad.
- **See screen** label on the app card, so it's clear that tapping it opens the screen view.
- Fonts are now served by the PC instead of Google Fonts, so the phone loads faster. Only the site icons in the TV section still come from the internet.

## What's new in 1.4.1

- **Steadier connection.** The phone could end up with several connections to the PC at once after waking up or reconnecting, which made it drop and reconnect on its own. Now it keeps exactly one.
- **Start with Windows fixes itself** if the `.exe` was moved or replaced: on launch, Couchpad points the startup entry at the copy you're running.

## What's new in 1.4

- **Double tap and drag** on the trackpad now drags like a laptop touchpad: move files, windows or sliders, or select text. A plain double tap is a clean double-click.
- **Screen view**: double tap to double-click, double tap and drag to drag, right where your finger is.
- **Show desktop** button in the screen view's top bar (it replaces the rotate button; just turn the phone for landscape).
- A single tap now waits a split second before clicking, so it can tell a single tap from a double one.

## What's new in 1.3

- **Your phone shortcut no longer breaks when the PC's IP changes.** On home (private) networks the PC now announces a fixed name, `couchpad-<pc-name>.local`. Scan the QR once more; the phone moves to that address on its own and your settings come along. Phones that can't use the name keep working by IP as before.
- Windows asks for firewall permission once more, to let the phone find the name.
- The name is never announced on public networks, and there's a **Fixed network name** switch in the tray menu.

## What's new in 1.2

- **Mando PC is now Couchpad.** New name, same app.
- Updating is seamless: your settings, TV list and paired phone carry over, "Start with Windows" moves to the new name, and the existing firewall permission keeps working. If the old `MandoPC.exe` is still running, Couchpad offers to close it and take over.
- You can delete the old `MandoPC.exe` after the first run.

## What's new in 1.1.1

- If an older copy of the app is already running in the background (for example one started by the old `.bat` files, which has no tray icon), the app now offers to close it and take over, and moves "Start with Windows" to the new copy. Before, the `.exe` just quit and no icon appeared.

## What's new in 1.1

- **English interface.** The phone UI is now in English and Spanish: it picks your phone's language automatically, and there's a new **Language** option in Settings.
- The tray menu, QR window and first-run messages on the PC follow the Windows language.
- For non-Spanish systems, the default TV list swaps Movistar Plus+ for Max.

## What's in 1.0

- **Trackpad** with natural gestures, inertia and an adjustable size (left or right side in landscape).
- **Window dial**: tap for Alt+Tab, hold and slide to flip through your open windows, with their icons sliding by.
- **Active app card**: real app icon, window controls and smart shortcuts for browsers, web video, Stremio, Spotify, PowerPoint, File Explorer and more.
- **Screen view**: see your PC on the phone, tap to click, hold for a magnifier.
- **Quick menu**: TV, volume slider with mute, show desktop, keyboard and power options.
- **TV section** with your streaming sites, editable with a long press.
- **Type from your phone** whenever a text field is active on the PC.
- **Cursor halo** to spot the mouse from across the room.
- **Interactive tutorial**, per-action haptics, dark and light (Frutiger Aero) themes, and a hidden one.
- **Tray icon** with QR code, start with Windows and automatic firewall setup.
