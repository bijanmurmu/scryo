## Summary

<!-- Describe what this PR changes and why. -->

## Hardware Safety Check

- [ ] No flash-write, keymap-write, macro-write, firmware, or reset HID commands were added to live loops.
- [ ] Tested locally with `python -m unittest discover -s tests -v`.
- [ ] If adding a keyboard, verified read-only identity (`VID:PID` / `0x82` UUID) and auto-revert behavior.
