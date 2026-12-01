"""
Utilidades de Windows por ctypes (sin dependencias):

  * HotkeyThread  – escucha F13..F24 con RegisterHotKey (NO es un hook: Windows
                    solo avisa de esas teclas; el resto del tecleo nunca pasa por aquí).
  * send_*        – reproducción de macros con SendInput (teclas, texto Unicode, clics).
  * foreground_exe / idle_seconds / visible_apps – para la automatización.
  * autostart     – inicio con Windows (HKCU\\...\\Run, sin admin).
  * Tray          – icono en la bandeja del sistema con menú.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import struct
import threading
import winreg

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t

# ---------------------------------------------------------------- SendInput
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_SCANCODE = 0x1, 0x2, 0x4, 0x8
MOUSEEVENTF = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]

# Marca para reconocer la entrada sintética propia
MACRO_TAG = 0x4B353532  # "K552"

# event.code (navegador) -> virtual key
CODE_TO_VK = {
    "Escape": 0x1B, "Backquote": 0xC0, "Minus": 0xBD, "Equal": 0xBB, "Backspace": 0x08, "Tab": 0x09,
    "BracketLeft": 0xDB, "BracketRight": 0xDD, "Backslash": 0xDC, "CapsLock": 0x14, "Semicolon": 0xBA,
    "Quote": 0xDE, "Enter": 0x0D, "ShiftLeft": 0xA0, "ShiftRight": 0xA1, "Comma": 0xBC, "Period": 0xBE,
    "Slash": 0xBF, "ControlLeft": 0xA2, "ControlRight": 0xA3, "MetaLeft": 0x5B, "MetaRight": 0x5C,
    "AltLeft": 0xA4, "AltRight": 0xA5, "Space": 0x20, "ContextMenu": 0x5D, "PrintScreen": 0x2C,
    "ScrollLock": 0x91, "Pause": 0x13, "Insert": 0x2D, "Home": 0x24, "PageUp": 0x21, "Delete": 0x2E,
    "End": 0x23, "PageDown": 0x22, "ArrowUp": 0x26, "ArrowLeft": 0x25, "ArrowDown": 0x28, "ArrowRight": 0x27,
    "NumLock": 0x90, "NumpadDivide": 0x6F, "NumpadMultiply": 0x6A, "NumpadSubtract": 0x6D,
    "NumpadAdd": 0x6B, "NumpadEnter": 0x0D, "NumpadDecimal": 0x6E, "IntlBackslash": 0xE2,
    "AudioVolumeMute": 0xAD, "AudioVolumeDown": 0xAE, "AudioVolumeUp": 0xAF,
    "MediaTrackNext": 0xB0, "MediaTrackPrevious": 0xB1, "MediaStop": 0xB2, "MediaPlayPause": 0xB3,
}
CODE_TO_VK.update({f"Key{chr(c)}": c for c in range(ord("A"), ord("Z") + 1)})
CODE_TO_VK.update({f"Digit{d}": 0x30 + d for d in range(10)})
CODE_TO_VK.update({f"Numpad{d}": 0x60 + d for d in range(10)})
CODE_TO_VK.update({f"F{i}": 0x6F + i for i in range(1, 25)})

EXTENDED_VK = {0xA3, 0xA5, 0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28,
               0x6F, 0x90, 0x5B, 0x5C, 0x5D, 0x2C}
EXTENDED_CODES = {"NumpadEnter"}


def _send(inputs):
    arr = (INPUT * len(inputs))(*inputs)
    n = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if n != len(inputs):
        raise OSError(ctypes.get_last_error(), "SendInput bloqueado (¿ventana de administrador en primer plano?)")


def _key_input(vk, up, extended):
    scan = user32.MapVirtualKeyW(vk, 0)
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if extended else 0)
    return INPUT(INPUT_KEYBOARD, _INPUTUNION(ki=KEYBDINPUT(vk, scan, flags, 0, MACRO_TAG)))


def send_key(code: str, up: bool):
    vk = CODE_TO_VK.get(code)
    if vk is None:
        raise ValueError(f"tecla desconocida: {code}")
    _send([_key_input(vk, up, vk in EXTENDED_VK or code in EXTENDED_CODES)])


def send_text(text: str, pace_ms: float = 6, cancel=None):
    """Escribe texto Unicode carácter a carácter.

    Ir de uno en uno con una pausa mínima evita que las apps con entrada asíncrona
    (Bloc de notas de Windows 11, apps WinUI) pierdan o dupliquen caracteres, cosa
    que sí ocurre si se envía todo en una sola ráfaga.
    """
    import time
    for ch in text.replace("\r\n", "\n"):
        if cancel is not None and cancel.is_set():
            return
        if ch == "\n":
            ins = [_key_input(0x0D, False, False), _key_input(0x0D, True, False)]
        else:
            ins = []
            units = struct.unpack(f"<{len(ch.encode('utf-16-le')) // 2}H", ch.encode("utf-16-le"))
            for up in (False, True):  # pares sustitutos (emoji) juntos: abajo, abajo, arriba, arriba
                for unit in units:
                    ins.append(INPUT(INPUT_KEYBOARD, _INPUTUNION(
                        ki=KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, MACRO_TAG))))
        _send(ins)
        time.sleep(pace_ms / 1000)


user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def is_vk_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def send_click(button: str = "left"):
    down, up = MOUSEEVENTF[button]
    _send([INPUT(INPUT_MOUSE, _INPUTUNION(mi=MOUSEINPUT(0, 0, 0, f, 0, MACRO_TAG))) for f in (down, up)])


# ---------------------------------------------------------------- hotkeys F13..F24
WM_HOTKEY, WM_USER, WM_QUIT = 0x0312, 0x0400, 0x0012
MOD_NOREPEAT = 0x4000
VK_F13 = 0x7C
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]


class HotkeyThread(threading.Thread):
    """Registra F13+i para los índices activos y llama on_hotkey(i)."""

    # combinaciones registradas: la macro funciona aunque haya un modificador pulsado
    MODS = (0, 0x1, 0x2, 0x4, 0x8)  # nada, Alt, Ctrl, Shift, Win

    def __init__(self, on_hotkey):
        super().__init__(name="k552-hotkeys", daemon=True)
        self.on_hotkey = on_hotkey
        self.tid = None
        self.active: set[int] = set()
        self.failed: set[int] = set()
        self._want: set[int] = set()
        self._ready = threading.Event()

    def set_active(self, indices):
        self._want = {i for i in indices if 0 <= i < 12}
        self._ready.wait(2)
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_USER + 1, 0, 0)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)

    def _sync(self):
        for i in self.active - self._want:
            for j, _ in enumerate(self.MODS):
                user32.UnregisterHotKey(None, i * 8 + j + 1)
        self.failed = set()
        for i in self._want - self.active:
            ok = False
            for j, mod in enumerate(self.MODS):
                ok |= bool(user32.RegisterHotKey(None, i * 8 + j + 1, mod | MOD_NOREPEAT, VK_F13 + i))
            if not ok:
                self.failed.add(i)
        self.active = set(self._want) - self.failed

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        msg = wt.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # crea la cola de mensajes
        self._ready.set()
        self._sync()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                try:
                    self.on_hotkey((msg.wParam - 1) // 8)
                except Exception:
                    pass
            elif msg.message == WM_USER + 1:
                self._sync()
        self._want = set()
        self._sync()


# ---------------------------------------------------------------- sistema
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


kernel32.GetTickCount.restype = wt.DWORD
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]


def idle_seconds() -> float:
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def _exe_of_hwnd(hwnd) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        n = wt.DWORD(520)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def foreground_exe() -> str:
    hwnd = user32.GetForegroundWindow()
    return _exe_of_hwnd(hwnd) if hwnd else ""


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def visible_apps() -> list[str]:
    """Ejecutables con ventana visible (para sugerir reglas)."""
    seen = set()

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            exe = _exe_of_hwnd(hwnd)
            if exe:
                seen.add(exe)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    skip = {"explorer.exe", "textinputhost.exe", "applicationframehost.exe", "shellexperiencehost.exe",
            "searchhost.exe", "startmenuexperiencehost.exe", "systemsettings.exe"}
    return sorted(seen - skip)


# ---------------------------------------------------------------- inicio con Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "K552Studio"


def autostart_get() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def autostart_set(enabled: bool, command: str):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- bandeja del sistema
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wt.HICON)]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.LoadImageW.restype = wt.HANDLE
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.HWND, wt.LPVOID]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
kernel32.GetModuleHandleW.restype = wt.HMODULE

WM_TRAY = WM_USER + 20
WM_CLOSE, WM_DESTROY, WM_COMMAND = 0x0010, 0x0002, 0x0111
WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0202, 0x0203, 0x0205
NIM_ADD, NIM_DELETE = 0, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4


class Tray(threading.Thread):
    """Icono de bandeja. on_open() al hacer clic; on_quit() desde el menú."""

    def __init__(self, icon_path, tip, on_open, on_quit):
        super().__init__(name="k552-tray", daemon=True)
        self.icon_path, self.tip, self.on_open, self.on_quit = icon_path, tip, on_open, on_quit
        self.hwnd = None
        self._proc = WNDPROC(self._wndproc)  # mantener referencia viva

    def _wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_TRAY:
            if lp in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                threading.Thread(target=self.on_open, daemon=True).start()
            elif lp == WM_RBUTTONUP:
                self._menu(hwnd)
            return 0
        if msg == WM_COMMAND:
            cmd = wp & 0xFFFF
            if cmd == 1:
                threading.Thread(target=self.on_open, daemon=True).start()
            elif cmd == 2:
                threading.Thread(target=self.on_quit, daemon=True).start()
            return 0
        if msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def _menu(self, hwnd):
        m = user32.CreatePopupMenu()
        user32.AppendMenuW(m, 0, 1, "Abrir K552 Studio")
        user32.AppendMenuW(m, 0x800, 0, None)  # separador
        user32.AppendMenuW(m, 0, 2, "Salir")
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        user32.SetForegroundWindow(hwnd)
        user32.TrackPopupMenu(m, 0, pt.x, pt.y, 0, hwnd, None)
        user32.DestroyMenu(m)

    def run(self):
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW(0, self._proc, 0, 0, hinst, None, None, None, None, "K552StudioTray")
        user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = user32.CreateWindowExW(0, "K552StudioTray", "K552 Studio", 0, 0, 0, 0, 0,
                                           None, None, hinst, None)
        icon = user32.LoadImageW(None, self.icon_path, 1, 0, 0, 0x10 | 0x40)  # IMAGE_ICON, LOADFROMFILE|DEFAULTSIZE
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd, nid.uID = self.hwnd, 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = icon
        nid.szTip = self.tip[:127]
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))

    def stop(self):
        if self.hwnd:
            user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
