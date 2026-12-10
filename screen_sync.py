"""CLI runner and background sync engine for scryo."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import signal
import sys
import threading
import time
from typing import Callable

from hive65_device import HIVE65_KEYS, Hive65Device
from screen_sampler import ColorPipeline, ColorSettings, ScreenCapturer, list_monitors


@dataclass
class SyncConfig:
    """Runtime configuration for the screen-sync loop."""

    fps: float = 20.0
    monitor: int = 0
    dry_run: bool = False
    strict_identity: bool = True
    duration: float = 0.0  # 0 = run until stopped


class SyncRunner:
    """Thread-safe screen-to-Hive65 RGB streaming loop."""

    def __init__(
        self,
        sync_cfg: SyncConfig | None = None,
        color_cfg: ColorSettings | None = None,
        on_frame: Callable[[list[tuple[int, int, int]]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        self.sync_cfg = sync_cfg or SyncConfig()
        self.color_cfg = color_cfg or ColorSettings()
        self.pipeline = ColorPipeline(self.color_cfg, HIVE65_KEYS)
        self.on_frame = on_frame
        self.on_status = on_status
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._last_error: str | None = None

    def stop(self) -> None:
        self._stop_event.set()

    @property
    def is_stopped(self) -> bool:
        return self._stop_event.is_set()

    def update_settings(
        self,
        *,
        mode: str | None = None,
        brightness: float | None = None,
        smoothing: float | None = None,
        saturation: float | None = None,
        trim_black_bars: bool | None = None,
        fps: float | None = None,
    ) -> None:
        """Thread-safely update active color and frame-rate settings."""
        with self._lock:
            if mode is not None:
                self.color_cfg.mode = mode  # type: ignore[assignment]
            if brightness is not None:
                self.color_cfg.brightness = brightness
            if smoothing is not None:
                self.color_cfg.smoothing = smoothing
            if saturation is not None:
                self.color_cfg.saturation = saturation
            if trim_black_bars is not None:
                self.color_cfg.trim_black_bars = trim_black_bars
            if fps is not None:
                self.sync_cfg.fps = fps

    def _emit_status(self, msg: str) -> None:
        if msg != self._last_error:
            self._last_error = msg
            if self.on_status:
                self.on_status(msg)

    def run(self) -> int:
        """Execute the streaming loop until stopped or duration expires."""
        self._stop_event.clear()
        start_time = time.perf_counter()

        dev = None if self.sync_cfg.dry_run else Hive65Device(strict_identity=self.sync_cfg.strict_identity)
        try:
            with ScreenCapturer(monitor_index=self.sync_cfg.monitor) as cap:
                if self.sync_cfg.dry_run:
                    self._emit_status("Dry-run active (no USB packets sent)")
                else:
                    self._connect_with_retry(dev)

                while not self._stop_event.is_set():
                    t0 = time.perf_counter()
                    if self.sync_cfg.duration > 0 and (t0 - start_time) >= self.sync_cfg.duration:
                        break

                    try:
                        raw = cap.grab_rgb()
                    except OSError as exc:
                        self._emit_status(f"Screen capture paused ({exc}); waiting...")
                        self._stop_event.wait(0.5)
                        continue

                    with self._lock:
                        colors = self.pipeline.process_frame(raw)
                        fps = max(1.0, min(30.0, self.sync_cfg.fps))
                        mode = self.color_cfg.mode
                        bright_pct = int(self.color_cfg.brightness * 100)
                    frame_period = 1.0 / fps

                    if self.on_frame:
                        self.on_frame(colors)

                    if dev is not None:
                        if not dev.is_open:
                            self._connect_with_retry(dev)
                        if dev.is_open:
                            try:
                                dev.send_frame(colors)
                                self._emit_status(f"Syncing ({mode}, {fps:.0f} FPS, {bright_pct}%)")
                            except OSError as exc:
                                self._emit_status(f"USB link interrupted ({exc}); reconnecting...")
                                dev.close()

                    elapsed = time.perf_counter() - t0
                    remaining = frame_period - elapsed
                    if remaining > 0:
                        self._stop_event.wait(remaining)
            return 0
        finally:
            if dev is not None:
                dev.close()

    def _connect_with_retry(self, dev: Hive65Device) -> None:
        while not self._stop_event.is_set() and not dev.is_open:
            try:
                dev.open()
                uuid_hex = dev.device_uuid.hex(" ") if dev.device_uuid else "unknown"
                self._emit_status(f"Connected to Kreo Hive 65 (UUID {uuid_hex})")
                return
            except Exception as exc:
                self._emit_status(f"Waiting for keyboard: {exc}")
                self._stop_event.wait(1.0)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="scryo",
        description="Sync wired keyboard RGB lighting to your Windows screen (volatile RAM-only CMD 0x08).",
    )
    parser.add_argument("--mode", choices=("zone", "ambient", "edge"), default="zone", help="Color mapping mode")
    parser.add_argument("--fps", type=float, default=20.0, help="Target update rate 1-30 FPS (default: 20)")
    parser.add_argument("--brightness", type=float, default=0.85, help="Max LED brightness 0.05-1.0 (default: 0.85)")
    parser.add_argument("--min-brightness", type=float, default=0.03, help="Dark floor 0.0-0.5 (default: 0.03)")
    parser.add_argument("--saturation", type=float, default=1.35, help="Color saturation boost (default: 1.35)")
    parser.add_argument("--gamma", type=float, default=1.55, help="LED gamma correction (default: 1.55)")
    parser.add_argument("--smoothing", type=float, default=0.30, help="Temporal smoothing 0.0-0.95 (default: 0.30)")
    parser.add_argument("--monitor", type=int, default=0, help="Monitor index (default: 0)")
    parser.add_argument("--no-crop-bars", action="store_true", help="Disable automatic black-bar cropping")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop automatically after N seconds (0=forever)")
    parser.add_argument("--dry-run", action="store_true", help="Sample screen without sending USB packets")
    parser.add_argument("--list-monitors", action="store_true", help="List detected monitors and exit")
    parser.add_argument("--allow-unknown-id", action="store_true", help="Skip strict Hive 65 UUID check")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_monitors:
        for m in list_monitors():
            print(f"[{m.index}] {m.width}x{m.height} at ({m.left}, {m.top})")
        return 0

    sync_cfg = SyncConfig(
        fps=args.fps,
        monitor=args.monitor,
        dry_run=args.dry_run,
        strict_identity=not args.allow_unknown_id,
        duration=args.duration,
    )
    color_cfg = ColorSettings(
        mode=args.mode,
        brightness=args.brightness,
        min_brightness=args.min_brightness,
        saturation=args.saturation,
        gamma=args.gamma,
        smoothing=args.smoothing,
        trim_black_bars=not args.no_crop_bars,
    )
    runner = SyncRunner(
        sync_cfg=sync_cfg,
        color_cfg=color_cfg,
        on_status=lambda msg: print(f"[scryo] {msg}", flush=True),
    )

    def _handle_sig(_signum, _frame):
        print("\n[scryo] Stopping (keyboard will revert to saved lighting in ~1s)...", flush=True)
        runner.stop()

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
