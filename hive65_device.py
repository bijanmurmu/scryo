"""Safe Windows HID transport for Kreo Hive 65 (VID 0x258A, PID 0x010C).

Uses ONLY volatile RAM-only direct LED streaming (CMD 0x08 on Feature Report 0x06,
520 bytes) via the vendor-defined HID collection (Usage Page 0xFF00, Usage 0x0001).
Never writes to onboard flash memory, keymaps, macros, or device configuration.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import time
from typing import Iterable, Sequence

VENDOR_ID = 0x258A
PRODUCT_ID = 0x010C
VENDOR_USAGE_PAGE = 0xFF00
VENDOR_USAGE = 0x0001
REPORT_ID = 0x06
REPORT_SIZE = 520
CMD_QUERY_ATTR = 0x82
CMD_DIRECT_LED = 0x08
LED_SLOT_COUNT = 0x7A  # 122 slots declared in protocol header
HIVE65_UUID = bytes([0x03, 0x00, 0x00, 0x00, 0x03, 0x09])

DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x01
FILE_SHARE_WRITE = 0x02
OPEN_EXISTING = 3


@dataclass(frozen=True)
class KeyDef:
    """Physical key descriptor mapped from Kreo's hive65 led-map.json."""

    logical_id: str
    matrix_pos: int
    row: int
    phys_col: int
    width_u: float = 1.0


# Exact 67-key Kreo Hive 65 layout (matrixPos from Kontrol hive65/meta/led-map.json).
# phys_col = matrixPos // 6 gives exact horizontal column index 0..15 across all 5 rows.
HIVE65_KEYS: tuple[KeyDef, ...] = (
    # Row 0 (top number row + Bksp + Del)
    KeyDef("ESC", 1, 0, 0),
    KeyDef("1", 7, 0, 1),
    KeyDef("2", 13, 0, 2),
    KeyDef("3", 19, 0, 3),
    KeyDef("4", 25, 0, 4),
    KeyDef("5", 31, 0, 5),
    KeyDef("6", 37, 0, 6),
    KeyDef("7", 43, 0, 7),
    KeyDef("8", 49, 0, 8),
    KeyDef("9", 55, 0, 9),
    KeyDef("0", 61, 0, 10),
    KeyDef("MINUS", 67, 0, 11),
    KeyDef("EQUAL", 73, 0, 12),
    KeyDef("BACKSPACE", 79, 0, 13, 2.0),
    KeyDef("DELETE", 92, 0, 15),
    # Row 1 (QWERTY + PgUp)
    KeyDef("TAB", 2, 1, 0, 1.5),
    KeyDef("Q", 8, 1, 1),
    KeyDef("W", 14, 1, 2),
    KeyDef("E", 20, 1, 3),
    KeyDef("R", 26, 1, 4),
    KeyDef("T", 32, 1, 5),
    KeyDef("Y", 38, 1, 6),
    KeyDef("U", 44, 1, 7),
    KeyDef("I", 50, 1, 8),
    KeyDef("O", 56, 1, 9),
    KeyDef("P", 62, 1, 10),
    KeyDef("LBRACKET", 68, 1, 11),
    KeyDef("RBRACKET", 74, 1, 12),
    KeyDef("BACKSLASH", 80, 1, 13, 1.5),
    KeyDef("PAGEUP", 93, 1, 15),
    # Row 2 (Home row + PgDn)
    KeyDef("CAPSLOCK", 3, 2, 0, 1.75),
    KeyDef("A", 9, 2, 1),
    KeyDef("S", 15, 2, 2),
    KeyDef("D", 21, 2, 3),
    KeyDef("F", 27, 2, 4),
    KeyDef("G", 33, 2, 5),
    KeyDef("H", 39, 2, 6),
    KeyDef("J", 45, 2, 7),
    KeyDef("K", 51, 2, 8),
    KeyDef("L", 57, 2, 9),
    KeyDef("SEMICOLON", 63, 2, 10),
    KeyDef("QUOTE", 69, 2, 11),
    KeyDef("ENTER", 81, 2, 13, 2.25),
    KeyDef("PAGEDOWN", 94, 2, 15),
    # Row 3 (Shift row + Up arrow)
    KeyDef("LSHIFT", 4, 3, 0, 2.25),
    KeyDef("Z", 10, 3, 1),
    KeyDef("X", 16, 3, 2),
    KeyDef("C", 22, 3, 3),
    KeyDef("V", 28, 3, 4),
    KeyDef("B", 34, 3, 5),
    KeyDef("N", 40, 3, 6),
    KeyDef("M", 46, 3, 7),
    KeyDef("COMMA", 52, 3, 8),
    KeyDef("DOT", 58, 3, 9),
    KeyDef("SLASH", 64, 3, 10),
    KeyDef("RSHIFT", 82, 3, 13, 1.75),
    KeyDef("UP", 88, 3, 14),
    # Row 4 (Bottom row + Arrow cluster)
    KeyDef("LCTRL", 5, 4, 0, 1.25),
    KeyDef("LGUI", 11, 4, 1, 1.25),
    KeyDef("LALT", 17, 4, 2, 1.25),
    KeyDef("SPACE", 35, 4, 5, 6.25),
    KeyDef("RALT", 53, 4, 8),
    KeyDef("FN", 59, 4, 9),
    KeyDef("RCTRL", 65, 4, 10),
    KeyDef("LEFT", 83, 4, 13),
    KeyDef("DOWN", 89, 4, 14),
    KeyDef("RIGHT", 95, 4, 15),
)


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(ctypes.c_ulong)),
    ]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


def _load_win32_apis():
    setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
    hid = ctypes.WinDLL("hid", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID),
        wintypes.DWORD, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA)
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p
    ]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p
    ]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    hid.HidD_GetAttributes.restype = wintypes.BOOLEAN
    hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDD_ATTRIBUTES)]
    hid.HidD_GetPreparsedData.restype = wintypes.BOOLEAN
    hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidD_FreePreparsedData.restype = wintypes.BOOLEAN
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidP_GetCaps.restype = ctypes.c_long
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
    hid.HidD_SetFeature.restype = wintypes.BOOLEAN
    hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetFeature.restype = wintypes.BOOLEAN
    hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
    return setupapi, hid, kernel32


def build_direct_rgb_packet(key_colors: Sequence[tuple[int, int, int]], keys: Iterable[KeyDef] = HIVE65_KEYS) -> bytes:
    """Build a 520-byte RAM-only CMD 0x08 HID Feature Report packet.

    Each RGB value is clamped to 0..255 and placed at offset 8 + matrix_pos * 3.
    """
    buf = bytearray(REPORT_SIZE)
    buf[0] = REPORT_ID
    buf[1] = CMD_DIRECT_LED
    buf[4] = 0x01
    buf[6] = LED_SLOT_COUNT
    buf[7] = 0x01

    for key, rgb in zip(keys, key_colors):
        off = 8 + key.matrix_pos * 3
        if off + 2 >= REPORT_SIZE:
            continue
        r, g, b = rgb
        buf[off] = max(0, min(255, int(r)))
        buf[off + 1] = max(0, min(255, int(g)))
        buf[off + 2] = max(0, min(255, int(b)))

    return bytes(buf)


class Hive65Device:
    """Manages a wired USB HID handle to the Kreo Hive 65 vendor lighting endpoint."""

    def __init__(self, strict_identity: bool = True) -> None:
        self._setupapi, self._hid, self._kernel32 = _load_win32_apis()
        self._handle: int | None = None
        self._strict_identity = strict_identity
        self.device_path: str | None = None
        self.device_uuid: bytes | None = None
        self._tx_buf = (ctypes.c_ubyte * REPORT_SIZE)()

    @property
    def is_open(self) -> bool:
        return self._handle is not None

    def find_lighting_path(self) -> str | None:
        """Locate the wired 258A:010C vendor-defined 520-byte Feature Report path."""
        guid = _GUID()
        self._hid.HidD_GetHidGuid(ctypes.byref(guid))
        h_info = self._setupapi.SetupDiGetClassDevsW(
            ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
        )
        if h_info == INVALID_HANDLE_VALUE:
            return None

        if_data = _SP_DEVICE_INTERFACE_DATA()
        if_data.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
        cb_size = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        idx = 0
        try:
            while self._setupapi.SetupDiEnumDeviceInterfaces(
                h_info, None, ctypes.byref(guid), idx, ctypes.byref(if_data)
            ):
                req = wintypes.DWORD(0)
                self._setupapi.SetupDiGetDeviceInterfaceDetailW(
                    h_info, ctypes.byref(if_data), None, 0, ctypes.byref(req), None
                )
                buf = ctypes.create_string_buffer(req.value)
                ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = cb_size
                if self._setupapi.SetupDiGetDeviceInterfaceDetailW(
                    h_info, ctypes.byref(if_data), buf, req, None, None
                ):
                    path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                    if "vid_258a&pid_010c" in path.lower() and self._matches_endpoint(path):
                        return path
                idx += 1
        finally:
            self._setupapi.SetupDiDestroyDeviceInfoList(h_info)
        return None

    def _matches_endpoint(self, path: str) -> bool:
        h = self._kernel32.CreateFileW(
            path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
            None, OPEN_EXISTING, 0, None
        )
        if h == INVALID_HANDLE_VALUE:
            return False
        try:
            attr = _HIDD_ATTRIBUTES()
            attr.Size = ctypes.sizeof(_HIDD_ATTRIBUTES)
            if not self._hid.HidD_GetAttributes(h, ctypes.byref(attr)):
                return False
            if attr.VendorID != VENDOR_ID or attr.ProductID != PRODUCT_ID:
                return False
            pp = ctypes.c_void_p()
            caps = _HIDP_CAPS()
            if not self._hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                return False
            try:
                if self._hid.HidP_GetCaps(pp, ctypes.byref(caps)) != 0x00110000:
                    return False
                return (
                    caps.UsagePage == VENDOR_USAGE_PAGE
                    and caps.Usage == VENDOR_USAGE
                    and caps.FeatureReportByteLength == REPORT_SIZE
                )
            finally:
                self._hid.HidD_FreePreparsedData(pp)
        finally:
            self._kernel32.CloseHandle(h)

    def read_device_uuid(self) -> bytes:
        """Issue read-only CMD 0x82 identity query and return 6-byte hardware UUID."""
        if not self._handle:
            raise RuntimeError("Device is not open")
        q = (ctypes.c_ubyte * REPORT_SIZE)()
        q[0], q[1], q[2], q[4], q[6] = REPORT_ID, CMD_QUERY_ATTR, 0x01, 0x01, 0x06
        if not self._hid.HidD_SetFeature(self._handle, q, REPORT_SIZE):
            raise OSError(f"HidD_SetFeature(0x82) failed (WinError {ctypes.get_last_error()})")
        time.sleep(0.025)
        r = (ctypes.c_ubyte * REPORT_SIZE)()
        r[0] = REPORT_ID
        if not self._hid.HidD_GetFeature(self._handle, r, REPORT_SIZE):
            raise OSError(f"HidD_GetFeature(0x82) failed (WinError {ctypes.get_last_error()})")
        if bytes(r[:8]) != bytes([REPORT_ID, CMD_QUERY_ATTR, 0x01, 0x00, 0x01, 0x00, 0x06, 0x00]):
            raise RuntimeError(f"Unexpected 0x82 reply header: {bytes(r[:8]).hex(' ')}")
        return bytes(r[8:14])

    def open(self) -> None:
        """Open the Hive 65 lighting interface and verify its hardware UUID."""
        self.close()
        path = self.find_lighting_path()
        if not path:
            raise FileNotFoundError(
                "Kreo Hive 65 (VID 0x258A, PID 0x010C, 520B Feature endpoint) not found. "
                "Make sure it is plugged in via wired USB."
            )
        h = self._kernel32.CreateFileW(
            path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
            None, OPEN_EXISTING, 0, None
        )
        if h == INVALID_HANDLE_VALUE:
            raise PermissionError(f"Failed to open HID device (WinError {ctypes.get_last_error()})")
        self._handle = h
        self.device_path = path
        try:
            uuid = self.read_device_uuid()
            self.device_uuid = uuid
            if self._strict_identity and uuid != HIVE65_UUID:
                raise RuntimeError(
                    f"Unexpected device UUID {uuid.hex(' ')} (expected Kreo Hive 65 {HIVE65_UUID.hex(' ')}). "
                    "Aborting to avoid sending incompatible HID packets."
                )
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Close the HID handle; the keyboard reverts to saved lighting after ~1s."""
        if self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None

    def send_frame(self, key_colors: Sequence[tuple[int, int, int]]) -> None:
        """Transmit one volatile RAM-only CMD 0x08 RGB frame for all 67 keys."""
        if not self._handle:
            raise RuntimeError("Device is not open")
        pkt = build_direct_rgb_packet(key_colors)
        ctypes.memmove(self._tx_buf, pkt, REPORT_SIZE)
        if not self._hid.HidD_SetFeature(self._handle, self._tx_buf, REPORT_SIZE):
            raise OSError(f"HidD_SetFeature(0x08) failed (WinError {ctypes.get_last_error()})")

    def __enter__(self) -> "Hive65Device":
        self.open()
        return self

    def __exit__(self, *_args) -> None:
        self.close()
