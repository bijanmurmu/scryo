"""In-memory Windows screen capture and RGB color mapping for Kreo Hive 65.

Captures a compact downscaled frame strictly in RAM (never saves images to disk)
and maps screen colors to the 67 physical keys using zone, ambient, or edge modes.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from typing import Literal, Sequence
import numpy as np

from hive65_device import HIVE65_KEYS, KeyDef

SyncMode = Literal["zone", "ambient", "edge"]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class MonitorRect:
    """Virtual-screen coordinates of one display monitor."""

    index: int
    left: int
    top: int
    width: int
    height: int


def _enable_dpi_awareness(user32: ctypes.WinDLL) -> None:
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def list_monitors() -> list[MonitorRect]:
    """Return all active Windows monitors in virtual-screen coordinates."""
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    _enable_dpi_awareness(user32)

    monitors: list[MonitorRect] = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_RECT), wintypes.LPARAM
    )

    def _cb(_hmon, _hdc, rect_ptr, _lparam):
        r = rect_ptr.contents
        idx = len(monitors)
        monitors.append(MonitorRect(idx, r.left, r.top, r.right - r.left, r.bottom - r.top))
        return True

    user32.EnumDisplayMonitors.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM
    ]
    user32.EnumDisplayMonitors.restype = wintypes.BOOL
    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(_cb), 0)

    if not monitors:
        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
        monitors.append(MonitorRect(0, 0, 0, w, h))
    return monitors


class ScreenCapturer:
    """Fast GDI StretchBlt capturer producing a small RGB numpy array in memory."""

    def __init__(self, monitor_index: int = 0, sample_width: int = 48, sample_height: int = 18) -> None:
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        self._configure_win32()
        _enable_dpi_awareness(self._user32)

        monitors = list_monitors()
        if monitor_index < 0 or monitor_index >= len(monitors):
            monitor_index = 0
        self.monitor = monitors[monitor_index]
        self.sample_w = sample_width
        self.sample_h = sample_height
        self._hdc_screen = None
        self._hdc_mem = None
        self._hbmp = None
        self._old_obj = None

        self._bmi = _BITMAPINFOHEADER()
        self._bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        self._bmi.biWidth = self.sample_w
        self._bmi.biHeight = -self.sample_h  # Top-down DIB
        self._bmi.biPlanes = 1
        self._bmi.biBitCount = 32
        self._bmi.biCompression = 0
        self._bgra_buf = np.empty((self.sample_h, self.sample_w, 4), dtype=np.uint8)
        self._init_gdi_objects()

    def _init_gdi_objects(self) -> None:
        self.close()
        self._hdc_screen = self._user32.GetDC(None)
        self._hdc_mem = self._gdi32.CreateCompatibleDC(self._hdc_screen)
        self._hbmp = self._gdi32.CreateCompatibleBitmap(
            self._hdc_screen, self.sample_w, self.sample_h
        )
        self._old_obj = self._gdi32.SelectObject(self._hdc_mem, self._hbmp)
        self._gdi32.SetStretchBltMode(self._hdc_mem, 4)  # HALFTONE

    def _configure_win32(self) -> None:
        self._user32.GetDC.restype = ctypes.c_void_p
        self._user32.GetDC.argtypes = [ctypes.c_void_p]
        self._user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
        self._gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        self._gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
        self._gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
        self._gdi32.SelectObject.restype = ctypes.c_void_p
        self._gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self._gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
        self._gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
        self._gdi32.SetStretchBltMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._gdi32.StretchBlt.restype = wintypes.BOOL
        self._gdi32.StretchBlt.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD,
        ]
        self._gdi32.GetDIBits.restype = ctypes.c_int
        self._gdi32.GetDIBits.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT, wintypes.UINT,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
        ]

    def grab_rgb(self) -> np.ndarray:
        """Capture current monitor frame as float32 (H, W, 3) RGB in [0, 255]."""
        if not self._hdc_screen or not self._hdc_mem or not self._hbmp:
            self._init_gdi_objects()
        m = self.monitor
        ok = self._gdi32.StretchBlt(
            self._hdc_mem, 0, 0, self.sample_w, self.sample_h,
            self._hdc_screen, m.left, m.top, m.width, m.height, 0x00CC0020
        )
        if not ok:
            err = ctypes.get_last_error()
            # Reinitialize GDI handles once in case a display mode change invalidated the DC.
            self._init_gdi_objects()
            ok = self._gdi32.StretchBlt(
                self._hdc_mem, 0, 0, self.sample_w, self.sample_h,
                self._hdc_screen, m.left, m.top, m.width, m.height, 0x00CC0020
            )
            if not ok:
                raise OSError(f"StretchBlt failed (WinError {err or ctypes.get_last_error()})")
        rows = self._gdi32.GetDIBits(
            self._hdc_mem, self._hbmp, 0, self.sample_h,
            self._bgra_buf.ctypes.data, ctypes.byref(self._bmi), 0
        )
        if rows == 0:
            raise OSError(f"GetDIBits failed (WinError {ctypes.get_last_error()})")
        return self._bgra_buf[:, :, 2::-1].astype(np.float32)

    def close(self) -> None:
        if self._hdc_mem:
            if self._old_obj:
                self._gdi32.SelectObject(self._hdc_mem, self._old_obj)
                self._old_obj = None
            if self._hbmp:
                self._gdi32.DeleteObject(self._hbmp)
                self._hbmp = None
            self._gdi32.DeleteDC(self._hdc_mem)
            self._hdc_mem = None
        if self._hdc_screen:
            self._user32.ReleaseDC(None, self._hdc_screen)
            self._hdc_screen = None

    def __enter__(self) -> "ScreenCapturer":
        return self

    def __exit__(self, *_args) -> None:
        self.close()


def crop_black_bars(frame: np.ndarray, threshold: float = 8.0) -> np.ndarray:
    """Trim pure-black letterbox/pillarbox borders while preserving >=40% of each axis."""
    h, w, _ = frame.shape
    if h < 5 or w < 5:
        return frame
    luma = frame.mean(axis=2)
    row_max = luma.max(axis=1)
    col_max = luma.max(axis=0)

    y0, y1 = 0, h
    while y0 < h // 4 and row_max[y0] < threshold:
        y0 += 1
    while y1 > h - h // 4 and row_max[y1 - 1] < threshold:
        y1 -= 1

    x0, x1 = 0, w
    while x0 < w // 4 and col_max[x0] < threshold:
        x0 += 1
    while x1 > w - w // 4 and col_max[x1 - 1] < threshold:
        x1 -= 1

    if (y1 - y0) >= int(h * 0.4) and (x1 - x0) >= int(w * 0.4):
        return frame[y0:y1, x0:x1]
    return frame


def _boost_saturation(rgb: np.ndarray, saturation: float) -> np.ndarray:
    if saturation == 1.0:
        return rgb
    luma = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    out = luma[..., None] + (rgb - luma[..., None]) * saturation
    return np.clip(out, 0.0, 255.0)


def compute_zone_colors(frame: np.ndarray, keys: Sequence[KeyDef] = HIVE65_KEYS) -> np.ndarray:
    """Sample a blurred screen patch around each key's normalized (row, phys_col) grid."""
    h, w, _ = frame.shape
    # Precompute 3x3 box-smoothed grid for clean spatial blending across adjacent keys.
    padded = np.pad(frame, ((1, 1), (1, 1), (0, 0)), mode="edge")
    smooth = (
        padded[:-2, :-2] + padded[:-2, 1:-1] + padded[:-2, 2:]
        + padded[1:-1, :-2] + padded[1:-1, 1:-1] + padded[1:-1, 2:]
        + padded[2:, :-2] + padded[2:, 1:-1] + padded[2:, 2:]
    ) / 9.0

    colors = np.empty((len(keys), 3), dtype=np.float32)
    for i, key in enumerate(keys):
        ny = key.row / 4.0
        nx = key.phys_col / 15.0
        cy = min(h - 1, max(0, int(round(ny * (h - 1)))))
        cx = min(w - 1, max(0, int(round(nx * (w - 1)))))
        y0, y1 = max(0, cy - 1), min(h, cy + 2)
        x0, x1 = max(0, cx - 2), min(w, cx + 3)
        colors[i] = smooth[y0:y1, x0:x1].mean(axis=(0, 1))
    return colors


def compute_edge_colors(frame: np.ndarray, keys: Sequence[KeyDef] = HIVE65_KEYS) -> np.ndarray:
    """Map outer screen borders onto the corresponding sides of the keyboard."""
    h, w, _ = frame.shape
    border_y = max(1, h // 5)
    border_x = max(1, w // 6)
    colors = np.empty((len(keys), 3), dtype=np.float32)

    for i, key in enumerate(keys):
        ny = key.row / 4.0
        nx = key.phys_col / 15.0
        # Push sample points outward toward the nearest edge of the monitor.
        dx, dy = nx - 0.5, ny - 0.5
        if abs(dx) > abs(dy):
            sx = 0.0 if dx < 0 else 1.0
            sy = ny
        else:
            sx = nx
            sy = 0.0 if dy < 0 else 1.0
        cy = min(h - 1, max(0, int(round(sy * (h - 1)))))
        cx = min(w - 1, max(0, int(round(sx * (w - 1)))))
        y0, y1 = max(0, cy - border_y // 2), min(h, cy + border_y // 2 + 1)
        x0, x1 = max(0, cx - border_x // 2), min(w, cx + border_x // 2 + 1)
        colors[i] = frame[y0:y1, x0:x1].mean(axis=(0, 1))
    return colors


def compute_ambient_color(frame: np.ndarray, num_keys: int = len(HIVE65_KEYS)) -> np.ndarray:
    """Compute a vibrant dominant screen color weighted toward colorful highlights."""
    flat = frame.reshape(-1, 3)
    cmax = flat.max(axis=1)
    cmin = flat.min(axis=1)
    chroma = cmax - cmin
    # Favor vivid pixels slightly over flat gray/black regions while tracking overall mood.
    weights = 0.15 + (chroma / 255.0) * 1.5 + (cmax / 255.0) * 0.35
    avg = (flat * weights[:, None]).sum(axis=0) / max(1e-5, float(weights.sum()))
    return np.tile(avg.astype(np.float32), (num_keys, 1))


@dataclass
class ColorSettings:
    """Tuning parameters for screen-to-LED color conversion."""

    mode: SyncMode = "zone"
    brightness: float = 0.85
    min_brightness: float = 0.03
    saturation: float = 1.35
    gamma: float = 1.55
    smoothing: float = 0.30
    trim_black_bars: bool = True


class ColorPipeline:
    """Stateful color processor with EMA temporal smoothing and LED gamma correction."""

    def __init__(self, settings: ColorSettings | None = None, keys: Sequence[KeyDef] = HIVE65_KEYS) -> None:
        self.settings = settings or ColorSettings()
        self.keys = keys
        self._prev: np.ndarray | None = None

    def reset(self) -> None:
        self._prev = None

    def process_frame(self, raw_frame: np.ndarray) -> list[tuple[int, int, int]]:
        """Convert a captured RGB float32 frame into 67 smoothed (R, G, B) tuples."""
        s = self.settings
        frame = crop_black_bars(raw_frame) if s.trim_black_bars else raw_frame

        if s.mode == "ambient":
            target = compute_ambient_color(frame, len(self.keys))
        elif s.mode == "edge":
            target = compute_edge_colors(frame, self.keys)
        else:
            target = compute_zone_colors(frame, self.keys)

        target = _boost_saturation(target, max(0.0, s.saturation))

        # Apply LED gamma curve before brightness scaling so colors stay rich.
        norm = np.clip(target / 255.0, 0.0, 1.0)
        if s.gamma != 1.0:
            norm = np.power(norm, max(0.2, s.gamma))

        bright = max(0.05, min(1.0, s.brightness))
        floor = max(0.0, min(0.5, s.min_brightness)) * 255.0 * bright
        scaled = np.maximum(norm * 255.0 * bright, np.where(norm > 0.02, floor, 0.0))

        # Temporal smoothing: smoothing=0 means instant, smoothing=0.85 means heavy inertia.
        alpha = 1.0 - max(0.0, min(0.95, s.smoothing))
        if self._prev is None or len(self._prev) != len(scaled):
            smoothed = scaled
        else:
            smoothed = self._prev * (1.0 - alpha) + scaled * alpha
        self._prev = smoothed

        out = np.clip(np.rint(smoothed), 0, 255).astype(np.uint8)
        return [(int(r), int(g), int(b)) for r, g, b in out]
