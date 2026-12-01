"""
Transporte HID nativo de Windows (ctypes, sin dependencias).

Abre la colección vendor-defined del teclado (UsagePage 0xFF1C / Usage 0x92) y
expone tres primitivas: write (interrupt OUT), read (interrupt IN con timeout),
set_feature / get_feature.

Diferencias con el original:
  * No usa driver de kernel ni HidServ.dll, ni necesita privilegios de admin.
  * Filtra por VID **y** PID **y** UsagePage: la webcam del equipo también es
    Sonix (VID 0x0C45) y el original podía confundirse.
  * Las lecturas tienen timeout (overlapped I/O): nunca bloquean la UI.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass

VENDOR_ID = 0x0C45
PRODUCT_IDS = (0x5004, 0x5104, 0x5204, 0x652F, 0x7672, 0x7698, 0x8520)
USAGE_PAGE = 0xFF1C

_hid = ctypes.WinDLL("hid.dll")
_setupapi = ctypes.WinDLL("setupapi.dll", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 1
FILE_SHARE_WRITE = 2
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
INVALID_HANDLE = wt.HANDLE(-1).value
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 0x102


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID),
                ("Flags", wt.DWORD), ("Reserved", ctypes.c_size_t)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wt.ULONG), ("VendorID", wt.USHORT),
                ("ProductID", wt.USHORT), ("VersionNumber", wt.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT),
                ("InputReportByteLength", wt.USHORT),
                ("OutputReportByteLength", wt.USHORT),
                ("FeatureReportByteLength", wt.USHORT),
                ("Reserved", wt.USHORT * 17),
                ("NumberLinkCollectionNodes", wt.USHORT),
                ("NumberInputButtonCaps", wt.USHORT),
                ("NumberInputValueCaps", wt.USHORT),
                ("NumberInputDataIndices", wt.USHORT),
                ("NumberOutputButtonCaps", wt.USHORT),
                ("NumberOutputValueCaps", wt.USHORT),
                ("NumberOutputDataIndices", wt.USHORT),
                ("NumberFeatureButtonCaps", wt.USHORT),
                ("NumberFeatureValueCaps", wt.USHORT),
                ("NumberFeatureDataIndices", wt.USHORT)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD),
                ("hEvent", wt.HANDLE)]


_setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
_setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                  wt.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [wt.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                       ctypes.c_void_p, wt.DWORD,
                                                       ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]
_k32.CreateFileW.restype = wt.HANDLE
_k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_k32.CreateEventW.restype = wt.HANDLE
_k32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_k32.WriteFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.ReadFile.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(OVERLAPPED)]
_k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_k32.WaitForSingleObject.restype = wt.DWORD
_k32.GetOverlappedResult.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
_k32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.POINTER(OVERLAPPED)]
_k32.ResetEvent.argtypes = [wt.HANDLE]
_hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
_hid.HidD_SetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
_hid.HidD_GetFeature.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
_hid.HidD_GetProductString.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]


class HidError(OSError):
    pass


@dataclass
class HidInfo:
    path: str
    vid: int
    pid: int
    version: int
    usage_page: int
    usage: int
    input_len: int
    output_len: int
    feature_len: int
    product: str = ""


def _open(path: str, overlapped: bool) -> int:
    flags = FILE_FLAG_OVERLAPPED if overlapped else 0
    h = _k32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                         None, OPEN_EXISTING, flags, None)
    if h in (None, INVALID_HANDLE):
        # algunas colecciones solo admiten apertura sin acceso (consulta de atributos)
        h = _k32.CreateFileW(path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
        if h in (None, INVALID_HANDLE):
            return 0
    return h


def _interface_paths():
    guid = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = _setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None,
                                          DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if info in (None, INVALID_HANDLE):
        return
    try:
        idx = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not _setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), idx, ctypes.byref(ifd)):
                break
            idx += 1
            need = wt.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            # cbSize del struct SP_DEVICE_INTERFACE_DETAIL_DATA_W: 8 en x64, 6 en x86
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if _setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), buf, need, None, None):
                yield ctypes.wstring_at(ctypes.addressof(buf) + 4)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(info)


def enumerate_devices(vid: int | None = VENDOR_ID, pids=PRODUCT_IDS):
    out = []
    for path in _interface_paths():
        if vid is not None and f"vid_{vid:04x}" not in path.lower():
            continue
        h = _open(path, overlapped=False)
        if not h:
            continue
        try:
            attr = HIDD_ATTRIBUTES()
            attr.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
            if not _hid.HidD_GetAttributes(h, ctypes.byref(attr)):
                continue
            if pids and attr.ProductID not in pids:
                continue
            pp = ctypes.c_void_p()
            caps = HIDP_CAPS()
            if _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                _hid.HidP_GetCaps(pp, ctypes.byref(caps))
                _hid.HidD_FreePreparsedData(pp)
            name = ctypes.create_unicode_buffer(128)
            _hid.HidD_GetProductString(h, name, ctypes.sizeof(name))
            out.append(HidInfo(path, attr.VendorID, attr.ProductID, attr.VersionNumber,
                               caps.UsagePage, caps.Usage, caps.InputReportByteLength,
                               caps.OutputReportByteLength, caps.FeatureReportByteLength, name.value))
        finally:
            _k32.CloseHandle(h)
    return out


def find_control_interface():
    """Devuelve el HidInfo de la colección de control (UP 0xFF1C) o None."""
    for d in enumerate_devices():
        if d.usage_page == USAGE_PAGE:
            return d
    return None


class HidDevice:
    """Handle abierto sobre una colección HID, con I/O con timeout."""

    def __init__(self, info: HidInfo):
        self.info = info
        self.handle = _k32.CreateFileW(info.path, GENERIC_READ | GENERIC_WRITE,
                                       FILE_SHARE_READ | FILE_SHARE_WRITE, None,
                                       OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if self.handle in (None, INVALID_HANDLE):
            raise HidError(ctypes.get_last_error(), "No se pudo abrir el teclado (¿lo usa otra app?)")
        self._ev_r = _k32.CreateEventW(None, True, False, None)
        self._ev_w = _k32.CreateEventW(None, True, False, None)

    # -- interrupt OUT / IN -------------------------------------------------
    def write(self, data: bytes, timeout_ms: int = 1000) -> int:
        n = self.info.output_len or len(data)
        buf = ctypes.create_string_buffer(bytes(data).ljust(n, b"\0")[:n], n)
        return self._io(_k32.WriteFile, buf, n, self._ev_w, timeout_ms, "escritura")

    def read(self, timeout_ms: int = 300) -> bytes | None:
        n = self.info.input_len or 64
        buf = ctypes.create_string_buffer(n)
        got = self._io(_k32.ReadFile, buf, n, self._ev_r, timeout_ms, "lectura", allow_timeout=True)
        return None if got is None else buf.raw[:got]

    def _io(self, fn, buf, n, ev, timeout_ms, what, allow_timeout=False):
        ov = OVERLAPPED()
        ov.hEvent = ev
        _k32.ResetEvent(ev)
        done = wt.DWORD(0)
        if not fn(self.handle, buf, n, ctypes.byref(done), ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != ERROR_IO_PENDING:
                raise HidError(err, f"Fallo de {what} HID (error {err})")
            r = _k32.WaitForSingleObject(ev, timeout_ms)
            if r == WAIT_TIMEOUT:
                _k32.CancelIoEx(self.handle, ctypes.byref(ov))
                _k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(done), True)
                if allow_timeout:
                    return None
                raise HidError(WAIT_TIMEOUT, f"Timeout de {what} HID")
            if not _k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(done), False):
                err = ctypes.get_last_error()
                raise HidError(err, f"Fallo de {what} HID (error {err})")
        return done.value

    # -- feature reports ----------------------------------------------------
    def set_feature(self, data: bytes) -> None:
        n = self.info.feature_len or len(data)
        buf = ctypes.create_string_buffer(bytes(data).ljust(n, b"\0")[:n], n)
        if not _hid.HidD_SetFeature(self.handle, buf, n):
            raise HidError(ctypes.get_last_error(), "HidD_SetFeature falló")

    def get_feature(self, report_id: int) -> bytes:
        n = self.info.feature_len or 64
        buf = ctypes.create_string_buffer(n)
        buf[0] = report_id
        if not _hid.HidD_GetFeature(self.handle, buf, n):
            raise HidError(ctypes.get_last_error(), "HidD_GetFeature falló")
        return buf.raw

    def close(self):
        for h in (self._ev_r, self._ev_w, self.handle):
            if h:
                _k32.CloseHandle(h)
        self.handle = self._ev_r = self._ev_w = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
