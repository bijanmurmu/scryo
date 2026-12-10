# scryo

*Pronounced **SKRY-oh** (`/ˈskraɪ.oʊ/`).*

[![CI](https://github.com/bijanmurmu/scryo/actions/workflows/ci.yml/badge.svg)](https://github.com/bijanmurmu/scryo/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D6.svg)](#requirements)

Local, offline Python utility that syncs your **Kreo Hive 65** (and compatible wired `258A:010C` keyboards) per-key RGB lighting to what is playing on your Windows screen.

---

## Features

* **Three lighting modes:**
  * `zone` *(default)* — Per-key screen mapping across all 67 keys using exact physical `(row, column)` layout coordinates.
  * `edge` — Samples the outer borders of your display onto the perimeter of the keyboard.
  * `ambient` — Extracts a vibrancy-weighted dominant screen color across the whole board.
* **Watch-friendly color engine:** Automatic black letterbox/pillarbox bar cropping, LED gamma correction, saturation boost, brightness cap, and smooth temporal transitions.
* **Lightweight & zero bloat:** Pure Win32 `ctypes` (`setupapi`, `hid.dll`, `gdi32`) + `numpy` + standard-library `tkinter` GUI. No background services, no kernel drivers, no telemetry.

---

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
* **Other brands & laptop keyboards** (Razer, Logitech, Corsair, Keychron/QMK/VIA, Royal Kludge, Cosmic Byte, built-in laptop keyboards, etc.).

---

## Hardware Safety & Security

* **Zero flash wear:** Sends **only** volatile RAM-only direct LED frames (`CMD 0x08` on HID Feature Report `0x06`). Never writes to onboard flash, keymaps, macros, or configuration profiles (`0x04`, `0x06`, `0x0A`, `0x03`, `0x05`, `0x11`).
* **Auto-revert on exit:** When you stop `scryo` or unplug the USB cable, the keyboard automatically reverts to your saved onboard lighting after ~1 second.
* **Strict device check:** Reads hardware attributes (`CMD 0x82`) and verifies the Kreo Hive 65 UUID (`03 00 00 00 03 09`) before sending any color frame.
* **Private & offline:** Captures a `48x18` sample strictly in RAM (never saved to disk, zero network calls, no keystroke hooks, no admin rights required).

---

## Requirements

* **OS:** Windows 10 or Windows 11
* **Python:** Python 3.10+ (standard `tkinter` included for the GUI)
* **Dependency:** `numpy>=1.24`
* **Connection:** Wired USB cable

---

## Installation

### Option 1: Install from source (recommended)
```powershell
git clone https://github.com/bijanmurmu/scryo.git
cd scryo
pip install -e .
```
After installing, you can launch `scryo` or `scryo-gui` from any terminal.

### Option 2: Run directly without installing
```powershell
git clone https://github.com/bijanmurmu/scryo.git
cd scryo
pip install -r requirements.txt
```

---

## Usage

### Desktop Control Panel (GUI)
Double-click [scryo.bat](scryo.bat), run `scryo-gui` (if installed), or run:
```powershell
python gui.py
```

### Command Line (CLI)
```powershell
# Per-key screen mapping (default, 20 FPS)
python screen_sync.py

# Screen edge ambilight mode
python screen_sync.py --mode edge --brightness 0.85 --smoothing 0.30

# Whole-screen dominant ambient color
python screen_sync.py --mode ambient

# List available monitors
python screen_sync.py --list-monitors
```

Press `Ctrl+C` to stop cleanly.

### CLI Options

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--mode` | `zone` | Mapping mode: `zone`, `edge`, or `ambient` |
| `--fps` | `20` | Target update rate (`1`–`30` FPS) |
| `--brightness` | `0.85` | Max LED brightness (`0.05`–`1.0`) |
| `--min-brightness` | `0.03` | Dark floor for non-black pixels (`0.0`–`0.5`) |
| `--saturation` | `1.35` | Saturation multiplier |
| `--gamma` | `1.55` | LED gamma curve |
| `--smoothing` | `0.30` | Temporal smoothing (`0.0`–`0.95`) |
| `--monitor` | `0` | Display index from `--list-monitors` |
| `--no-crop-bars` | `false` | Disable automatic black-bar cropping |
| `--duration` | `0` | Auto-stop after `N` seconds (`0` = run until stopped) |
| `--dry-run` | `false` | Sample screen without sending USB HID packets |
| `--list-monitors` | `false` | Print monitor geometries and exit |
| `--allow-unknown-id` | `false` | Bypass strict Kreo Hive 65 UUID check (experimental) |

---

## Troubleshooting

* **"Waiting for keyboard..." / device not found:** Make sure the keyboard is connected over wired USB and close other configuration apps (such as Kreo Kontrol / browser WebHID tabs) if the HID endpoint is busy.
* **"Screen capture paused (WinError 5)":** Normal during Windows lock screens or UAC elevation prompts; `scryo` pauses safely and resumes automatically once your desktop returns.
* **Black keyboard during Netflix / Prime Video:** DRM-protected (HDCP) video layers block software GDI capture and return black frames on Windows.
* **Full-screen games:** Borderless windowed mode works most reliably for screen capture.

---

## Development & Tests

```powershell
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before modifying HID protocol logic.

## License

[MIT](LICENSE)
