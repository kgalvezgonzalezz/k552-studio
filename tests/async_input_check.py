"""
Prueba de escritura de macros en una app con entrada asíncrona (ventana propia de Edge/Chromium).

Abre una ventana aislada con un cuadro de texto que copia lo escrito a su título, escribe con el
código de las macros y lee el resultado del título. Antes de enviar nada comprueba que la ventana
activa es la de la prueba: nunca escribe en otras aplicaciones.

Uso: python tests/async_input_check.py [repeticiones]
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from k552 import winapi  # noqa: E402

TAG = "K552TEST"
TEXT = "¡Hola desde mi K552! ñandú 123 ÁÉÍÓÚ @#\"'"
user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = wt.HWND
PAGE = ("<title>K552TEST|</title><textarea autofocus style='width:95vw;height:80vh' "
        "oninput=\"document.title='K552TEST|'+this.value\"></textarea>")


def title_of(h):
    buf = ctypes.create_unicode_buffer(1024)
    user32.GetWindowTextW(h, buf, 1024)
    return buf.value


def find():
    out = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(h, _):
        if user32.IsWindowVisible(h) and title_of(h).startswith(TAG):
            out.append(h)
        return True

    user32.EnumWindows(proto(cb), 0)
    return out[0] if out else None


def main(runs=3):
    edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    prof = os.path.join(tempfile.gettempdir(), "k552_input_test_profile")
    url = "data:text/html;charset=utf-8," + urllib.parse.quote(PAGE)
    proc = subprocess.Popen([edge, f"--app={url}", f"--user-data-dir={prof}", "--no-first-run",
                             "--window-size=700,300", "--window-position=200,200"])
    ok_runs = 0
    try:
        h = None
        for _ in range(80):
            time.sleep(0.1)
            h = find()
            if h:
                break
        if not h:
            print("ERROR: no apareció la ventana de prueba")
            return 2
        time.sleep(1.0)
        for r in range(runs):
            winapi.send_key("AltLeft", False)
            winapi.send_key("AltLeft", True)
            user32.SetForegroundWindow(h)
            time.sleep(0.4)
            if user32.GetForegroundWindow() != h:
                print("ABORTADO: la ventana de prueba no está activa")
                return 3
            # limpiar el cuadro (solo en nuestra ventana)
            for code in ("ControlLeft", "KeyA"):
                winapi.send_key(code, False)
            for code in ("KeyA", "ControlLeft"):
                winapi.send_key(code, True)
            winapi.send_key("Delete", False)
            winapi.send_key("Delete", True)
            time.sleep(0.3)
            if user32.GetForegroundWindow() != h:
                print("ABORTADO: la ventana de prueba perdió el foco")
                return 3
            t0 = time.perf_counter()
            winapi.send_text(TEXT)
            dt = time.perf_counter() - t0
            time.sleep(1.0)
            got = title_of(h)[len(TAG) + 1:]
            good = got == TEXT
            ok_runs += good
            print(f"intento {r + 1}: {'OK   ' if good else 'FALLO'} ({dt * 1000:.0f} ms) -> {got!r}")
        print(f"RESULTADO: {ok_runs}/{runs} correctos")
        return 0 if ok_runs == runs else 1
    finally:
        proc.terminate()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3))
