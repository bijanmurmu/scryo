"""Automated unit and integration tests for scryo."""

import os
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from hive65_device import (
    CMD_DIRECT_LED,
    HIVE65_KEYS,
    HIVE65_UUID,
    Hive65Device,
    LED_SLOT_COUNT,
    REPORT_ID,
    REPORT_SIZE,
    build_direct_rgb_packet,
)
from screen_sampler import ColorPipeline, ColorSettings, crop_black_bars, list_monitors
from screen_sync import SyncConfig, SyncRunner, parse_args


class TestHive65Protocol(unittest.TestCase):
    def test_key_map_completeness_and_uniqueness(self) -> None:
        self.assertEqual(len(HIVE65_KEYS), 67)
        matrix_positions = [k.matrix_pos for k in HIVE65_KEYS]
        self.assertEqual(len(set(matrix_positions)), 67)
        self.assertEqual(len({k.logical_id for k in HIVE65_KEYS}), 67)
        self.assertTrue(all(1 <= p <= 95 for p in matrix_positions))
        self.assertTrue(all(0 <= k.row <= 4 for k in HIVE65_KEYS))
        self.assertTrue(all(0 <= k.phys_col <= 15 for k in HIVE65_KEYS))

    def test_direct_rgb_packet_structure_and_clamping(self) -> None:
        colors = [(300, -10, 128)] + [(10, 20, 30)] * (len(HIVE65_KEYS) - 1)
        pkt = build_direct_rgb_packet(colors)
        self.assertEqual(len(pkt), REPORT_SIZE)
        self.assertEqual(pkt[0], REPORT_ID)
        self.assertEqual(pkt[1], CMD_DIRECT_LED)
        self.assertEqual(pkt[4], 0x01)
        self.assertEqual(pkt[6], LED_SLOT_COUNT)
        self.assertEqual(pkt[7], 0x01)

        # ESC has matrix_pos=1 -> bytes 11, 12, 13
        esc_off = 8 + HIVE65_KEYS[0].matrix_pos * 3
        self.assertEqual(list(pkt[esc_off : esc_off + 3]), [255, 0, 128])
        # Unmapped slot 0 remains zero
        self.assertEqual(list(pkt[8:11]), [0, 0, 0])

    def test_strict_identity_rejects_mismatched_uuid(self) -> None:
        dev = Hive65Device(strict_identity=True)
        with (
            patch.object(dev, "find_lighting_path", return_value=r"\\?\hid#vid_258a&pid_010c#fake"),
            patch.object(dev._kernel32, "CreateFileW", return_value=123),
            patch.object(dev._kernel32, "CloseHandle", return_value=True),
            patch.object(dev, "read_device_uuid", return_value=bytes([0x03, 0, 0, 0, 1, 190])),
        ):
            with self.assertRaises(RuntimeError):
                dev.open()
            self.assertFalse(dev.is_open)

        dev_relaxed = Hive65Device(strict_identity=False)
        with (
            patch.object(dev_relaxed, "find_lighting_path", return_value=r"\\?\hid#vid_258a&pid_010c#fake"),
            patch.object(dev_relaxed._kernel32, "CreateFileW", return_value=123),
            patch.object(dev_relaxed._kernel32, "CloseHandle", return_value=True),
            patch.object(dev_relaxed, "read_device_uuid", return_value=HIVE65_UUID),
        ):
            dev_relaxed.open()
            self.assertTrue(dev_relaxed.is_open)
            dev_relaxed.close()


class TestColorPipeline(unittest.TestCase):
    def test_crop_black_bars_trims_letterbox(self) -> None:
        frame = np.zeros((20, 40, 3), dtype=np.float32)
        frame[4:16, 5:35] = [100.0, 150.0, 200.0]
        cropped = crop_black_bars(frame)
        self.assertEqual(cropped.shape, (12, 30, 3))

    def test_crop_black_bars_preserves_all_black_frame(self) -> None:
        frame = np.zeros((20, 40, 3), dtype=np.float32)
        cropped = crop_black_bars(frame)
        self.assertGreaterEqual(cropped.shape[0], 8)
        self.assertGreaterEqual(cropped.shape[1], 16)

    def test_zone_mapping_left_red_right_blue(self) -> None:
        frame = np.zeros((18, 48, 3), dtype=np.float32)
        frame[:, :24] = [255.0, 0.0, 0.0]
        frame[:, 24:] = [0.0, 0.0, 255.0]
        pipe = ColorPipeline(ColorSettings(mode="zone", brightness=1.0, smoothing=0.0, gamma=1.0, saturation=1.0))
        colors = pipe.process_frame(frame)
        esc_idx = next(i for i, k in enumerate(HIVE65_KEYS) if k.logical_id == "ESC")
        del_idx = next(i for i, k in enumerate(HIVE65_KEYS) if k.logical_id == "DELETE")
        self.assertGreater(colors[esc_idx][0], 200)
        self.assertLess(colors[esc_idx][2], 50)
        self.assertGreater(colors[del_idx][2], 200)
        self.assertLess(colors[del_idx][0], 50)

    def test_ambient_and_edge_modes_respect_brightness_cap(self) -> None:
        frame = np.full((18, 48, 3), 255.0, dtype=np.float32)
        for mode in ("ambient", "edge"):
            pipe = ColorPipeline(ColorSettings(mode=mode, brightness=0.5, smoothing=0.0, gamma=1.0, saturation=1.0))
            colors = pipe.process_frame(frame)
            self.assertEqual(len(colors), 67)
            self.assertTrue(all(max(rgb) <= 128 for rgb in colors))

    def test_temporal_smoothing_gradually_interpolates(self) -> None:
        pipe = ColorPipeline(ColorSettings(mode="ambient", brightness=1.0, smoothing=0.5, gamma=1.0, saturation=1.0))
        c1 = pipe.process_frame(np.zeros((18, 48, 3), dtype=np.float32))
        c2 = pipe.process_frame(np.full((18, 48, 3), 200.0, dtype=np.float32))
        self.assertEqual(c1[0], (0, 0, 0))
        self.assertTrue(80 <= c2[0][0] <= 120)


class TestRunnerDryRun(unittest.TestCase):
    def test_monitors_and_dry_run_loop(self) -> None:
        monitors = list_monitors()
        self.assertGreaterEqual(len(monitors), 1)

        class StubCapturer:
            def __init__(self, **_kwargs) -> None:
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                return None

            def grab_rgb(self) -> np.ndarray:
                return np.full((18, 48, 3), 90.0, dtype=np.float32)

        frames = []
        with patch("screen_sync.ScreenCapturer", StubCapturer):
            runner = SyncRunner(
                sync_cfg=SyncConfig(fps=15.0, dry_run=True, duration=0.35),
                color_cfg=ColorSettings(mode="zone"),
                on_frame=frames.append,
            )
            rc = runner.run()
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(frames), 2)
        self.assertEqual(len(frames[0]), 67)

    def test_parse_args_and_update_settings(self) -> None:
        args = parse_args(["--mode", "edge", "--fps", "25", "--brightness", "0.7", "--allow-unknown-id"])
        self.assertEqual(args.mode, "edge")
        self.assertEqual(args.fps, 25.0)
        self.assertEqual(args.brightness, 0.7)
        self.assertTrue(args.allow_unknown_id)

        runner = SyncRunner()
        runner.update_settings(mode="ambient", fps=12.0, brightness=0.6, smoothing=0.45, saturation=1.5, trim_black_bars=False)
        self.assertEqual(runner.color_cfg.mode, "ambient")
        self.assertEqual(runner.sync_cfg.fps, 12.0)
        self.assertEqual(runner.color_cfg.brightness, 0.6)
        self.assertEqual(runner.color_cfg.smoothing, 0.45)
        self.assertEqual(runner.color_cfg.saturation, 1.5)
        self.assertFalse(runner.color_cfg.trim_black_bars)

    def test_runner_survives_transient_capture_error(self) -> None:

        class FlakyCapturer:
            def __init__(self, **_kwargs) -> None:
                self.calls = 0

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                return None

            def grab_rgb(self) -> np.ndarray:
                self.calls += 1
                if self.calls == 1:
                    raise OSError("StretchBlt failed (WinError 5)")
                return np.full((18, 48, 3), 120.0, dtype=np.float32)

        frames = []
        statuses = []
        with patch("screen_sync.ScreenCapturer", FlakyCapturer):
            runner = SyncRunner(
                sync_cfg=SyncConfig(fps=20.0, dry_run=True, duration=0.8),
                color_cfg=ColorSettings(mode="zone"),
                on_frame=frames.append,
                on_status=statuses.append,
            )
            rc = runner.run()
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(len(frames), 1)
        self.assertTrue(any("Screen capture paused" in s for s in statuses))


if __name__ == "__main__":
    unittest.main()
