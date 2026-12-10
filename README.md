# scryo

*Pronounced **SKRY-oh** (`/ˈskraɪ.oʊ/`).*

Local, offline Python utility that syncs your **Kreo Hive 65** (and compatible wired `258A:010C` keyboards) per-key RGB lighting to what is playing on your Windows screen.

## Supported Keyboards

This tool uses the wired **BY Tech / SinoWealth (`VID 0x258A / PID 0x010C`)** 520-byte HID Feature Report (`CMD 0x08`) RAM-streaming protocol over USB.

### Verified & Fully Mapped (Works Out of the Box)
* **Kreo Hive 65 (Wired)** — `VID 0x258A / PID 0x010C`, UUID `03 00 00 00 03 09`, all 67 keys mapped via Kreo's `hive65` physical layout.

### Potentially Compatible (Experimental — Requires `--allow-unknown-id`)
These wired keyboards share the same `VID 0x258A / PID 0x010C` BY Tech / SinoWealth protocol family, so they may respond to `CMD 0x08` if run with `--allow-unknown-id`. They are **untested** here, and keyboards larger than 65% will only light keys whose `matrixPos` (1–95) overlaps with the Hive 65 map unless their layout is added:
* **Kreo Swarm 75 (Wired)** (`0x258A:0x010C`)
* **Kreo Hive 75 V2 (Wired)** (`0x258A:0x010C`)
* **Kreo Hive 98 V2 (Wired)** (`0x258A:0x010C`)
* **AULA F75 / AULA F87 Pro (Wired)** (`0x258A:0x010C`)
* **Portronics Hydra 10 (Wired)** (`0x258A:0x010C`)

### Not Supported
* **Wireless 2.4 GHz / Bluetooth modes** (including `Kreo Swarm 75 Wireless` `0x3554:0xFA09` and wireless modes on `258A:010C` boards).
* **Kreo Swarm 65** (`0x3151:0x5002` / `0x3151:0x5006`, `rongyuan` protocol).
* **EVision / Sonix revisions** (`VID 0x320F` / `0x0C45`).
* **Other brands & laptop keyboards** (Razer, Logitech, Corsair, Keychron/QMK/VIA, Royal Kludge, Cosmic Byte, built-in ASUS/laptop keyboards, etc.).

## Hardware Safety & Security

- **Zero flash wear:** Uses **only** volatile RAM-only direct LED frames (`CMD 0x08` on HID Feature Report `0x06`). Never writes to onboard flash, keymaps, macros, or configuration profiles (`0x04`, `0x06`, `0x0A`, `0x03`, `0x05`, `0x11`).
- **Auto-revert on exit:** When you stop the program or unplug, the keyboard automatically reverts to your saved onboard lighting after ~1 second.
- **Device verification:** Reads hardware attributes (`CMD 0x82`) and verifies the Kreo Hive 65 UUID (`03 00 00 00 03 09`) before sending any lighting packet.
- **Private & offline:** Captures a tiny `48x18` frame strictly in RAM (never saved to disk, zero network requests, no background driver/service, no admin privileges required).

## Quick Start

### Desktop Control Panel (GUI)
Double-click `scryo.bat` or run:
```powershell
python gui.py
```

### Command Line (CLI)
```powershell
# Per-key screen mapping (default, 20 FPS)
python screen_sync.py

# Screen edge Ambilight mode
python screen_sync.py --mode edge --brightness 0.85 --smoothing 0.30

# Whole-screen dominant ambient color
python screen_sync.py --mode ambient

# List monitors
python screen_sync.py --list-monitors
```

Press `Ctrl+C` to stop cleanly.
