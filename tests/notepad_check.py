"""
Prueba de escritura de macros en el Bloc de notas real de Windows 11 (app WinUI, entrada asíncrona).

Abre un ARCHIVO DE PRUEBA propio (en %TEMP%), comprueba antes de cada envío que la ventana activa
es exactamente ese archivo (nunca escribe en otros documentos), escribe con el mismo código que
usan las macros, lee el resultado por el portapapeles, deja el archivo vacío y lo cierra.

Uso: python tests/notepad_check.py
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from k552 import winapi  # noqa: E402

TEXT = "¡Hola desde mi K552! ñandú 123 ÁÉÍÓÚ @#\"'"
TAG = "k552_macro_test"
user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32")
user32.GetClipboardData.restype = ctypes.c_void_p
user32.GetForegroundWindow.restype = wt.HWND
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]


class NotOurWindow(Exception):
    pass


def fg_title():
    h = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(h, buf, 512)
    return buf.value


def guard():
    if TAG not in fg_title() or winapi.foreground_exe() != "notepad.exe":
        raise NotOurWindow(f"ventana activa inesperada: {fg_title()!r}")


def find_window():
    found = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(h, buf, 512)
        if TAG in buf.value and user32.IsWindowVisible(h):
            found.append(h)
        return True

    user32.EnumWindows(proto(cb), 0)
    return found[0] if found else None


def focus(hwnd):
    # truco estándar: un Alt sintético permite a este proceso cambiar la ventana activa
    winapi.send_key("AltLeft", False)
    winapi.send_key("AltLeft", True)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.4)


def clipboard_text():
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    try:
        h = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        p = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def chord(*codes):
    guard()
    for c in codes:
        winapi.send_key(c, False)
    for c in reversed(codes):
        winapi.send_key(c, True)
    time.sleep(0.2)


def run(sender, text=TEXT):
    path = os.path.join(tempfile.gettempdir(), TAG + ".txt")
    open(path, "w", encoding="utf-8").close()
    subprocess.Popen(["notepad.exe", path])
    hwnd = None
    for _ in range(50):
        time.sleep(0.1)
        hwnd = find_window()
        if hwnd:
            break
    if not hwnd:
        return None, "no apareció la ventana del archivo de prueba"
    focus(hwnd)
    guard()
    time.sleep(0.5)
    guard()
    sender(text)
    time.sleep(1.5)
    chord("ControlLeft", "KeyA")
    chord("ControlLeft", "KeyC")
    got = clipboard_text()
    chord("Delete")
    chord("ControlLeft", "KeyS")   # guarda el archivo de prueba vacío
    time.sleep(0.4)
    chord("ControlLeft", "KeyW")   # cierra solo esa pestaña
    return got, ""


if __name__ == "__main__":
    try:
        got, err = run(winapi.send_text)
    except NotOurWindow as ex:
        print("ABORTADO por seguridad:", ex)
        sys.exit(3)
    if err:
        print("ERROR:", err)
        sys.exit(2)
    print("esperado:", repr(TEXT))
    print("obtenido:", repr(got))
    print("RESULTADO:", "OK" if got == TEXT else "FALLO")
    sys.exit(0 if got == TEXT else 1)
