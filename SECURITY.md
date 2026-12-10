# Security & Hardware Safety Policy

## Hardware Safety Guarantees

**scryo** communicates with USB HID keyboards exclusively via Windows user-mode `HidD_SetFeature` / `HidD_GetFeature` calls on vendor-defined collections (`Usage Page 0xFF00`):

* **Volatile RAM only:** Live sync sends only `CMD 0x08` streaming frames. It does **not** issue flash-write, keymap-write, macro-write, firmware-update, or factory-reset commands.
* **Identity gating:** By default, `Hive65Device.open()` reads the `CMD 0x82` device UUID and aborts unless it matches the verified Kreo Hive 65 identifier (`03 00 00 00 03 09`).

## Privacy & OS Security Guarantees

* **100% offline:** Makes zero network requests and sends no telemetry.
* **In-memory screen sampling:** Captures a compact `48x18` downscaled frame strictly in RAM to compute RGB colors and discards it immediately—no screenshots are ever written to disk.
* **Least privilege:** Opens only the vendor lighting collection (`Usage Page 0xFF00`), never hooks keystrokes, and requires no Administrator privileges or kernel drivers.

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.1.x` / `main` | Yes |

## Reporting a Vulnerability or Hardware-Safety Bug

If you discover a security issue, a flash-write hazard, or a packet bug that can lock up hardware firmware:

1. **Do not** open a public issue with exploit payloads or firmware-corrupting byte sequences.
2. Report it privately via GitHub Security Advisories (`Security` tab -> `Report a vulnerability` on [bijanmurmu/scryo](https://github.com/bijanmurmu/scryo/security)) or contact the maintainer directly with reproduction steps, device VID/PID, and OS details.
