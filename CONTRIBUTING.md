# Contributing to scryo

Thank you for helping improve **scryo**! Because this project talks directly to keyboard USB HID endpoints, **hardware safety comes first**.

## Hardware Safety Rules (Mandatory)

1. **Never commit flash-write commands for live sync:** Screen sync loops must use volatile RAM-only commands (such as `CMD 0x08`). Do **not** add high-frequency loops that write to onboard flash (`0x04`, `0x06`, `0x0A`, `0x03`, `0x05`, `0x0C`) or reset/bootloader commands (`0x11`).
2. **Verify identity before writing:** Every supported keyboard profile must match an explicit `VID:PID`, HID `UsagePage`/`Usage`/report length, and read-only device identity (such as `CMD 0x82` UUID) before sending color packets.
3. **Never ship guessed packets:** Any new keyboard support PR must link or describe captured/documented protocol verification and include unit tests for packet layout and clamping.

## Adding Support for a New Keyboard

If you want to add another `258A:010C` wired board (e.g., Kreo Swarm 75, Hive 75 V2, AULA F75, Portronics Hydra 10):

1. Verify its `VID:PID`, HID `UsagePage`/`Usage`, `FeatureReportByteLength`, and read-only `0x82` 6-byte UUID.
2. Confirm that `CMD 0x08` (`[0x06, 0x08, 0x00, 0x00, 0x01, 0x00, 0x7A, 0x01, ...]`) updates LEDs in RAM and automatically reverts after ~1 second when stopped—without altering the `0x84` flash profile bytes.
3. Add a key layout tuple (`KeyDef(logical_id, matrix_pos, row, phys_col, width_u)`) matching the board's physical keys and add unit tests verifying uniqueness, bounds, and packet offsets.

## Local Setup & Tests

```powershell
git clone https://github.com/bijanmurmu/scryo.git
cd scryo
pip install -e .
python -m unittest discover -s tests -v
```

### Pull Request Checklist

* [ ] Code stays offline, user-mode, and requires no admin rights or kernel drivers.
* [ ] All existing and new unit tests pass (`python -m unittest discover -s tests -v`).
* [ ] Documentation ([README.md](README.md)) is updated if flags or supported keyboards changed.
