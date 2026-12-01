"""
K552 Studio — lanzador.

  python main.py              abre la app en su propia ventana
  python main.py --tray       arranca solo en la bandeja (lo usa "Iniciar con Windows")
  python main.py --headless   solo servidor (imprime la URL), útil para depurar
  python main.py --port 8552  puerto fijo

No requiere administrador ni driver. Una sola instancia: si ya está abierta,
solo trae otra ventana. Al cerrar la ventana sigue en la bandeja (si está
activado) para que macros, perfiles automáticos y apagado por inactividad
sigan funcionando.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from k552.server import App, serve  # noqa: E402
from k552.store import APP_DIR  # noqa: E402

if sys.stdout is None or sys.stderr is None:  # .exe sin consola: errores a un archivo de registro
    os.makedirs(APP_DIR, exist_ok=True)
    _log = open(os.path.join(APP_DIR, "k552studio.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

HERE = os.path.dirname(os.path.abspath(__file__))
LOCK = os.path.join(APP_DIR, "instance.json")
ICON = os.path.join(HERE, "web", "icon.ico")
BROWSERS = [
    os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
]


def find_browser():
    for p in BROWSERS:
        if os.path.isfile(p):
            return p
    return shutil.which("msedge") or shutil.which("chrome")


def open_window(url: str):
    """Abre una ventana de app dedicada. Devuelve el proceso (o None)."""
    exe = find_browser()
    if not exe:
        import webbrowser
        webbrowser.open(url)
        return None
    profile = os.path.join(APP_DIR, "webview")
    return subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}",
                             "--window-size=1280,880", "--no-first-run",
                             "--no-default-browser-check", "--disable-features=Translate"])


def existing_instance():
    try:
        with open(LOCK, encoding="utf-8") as fh:
            info = json.load(fh)
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/ping", data=b"{}",
                                     headers={"X-Token": info["token"], "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=1).read()
        return info
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--tray", action="store_true")
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()

    other = existing_instance()
    if other:
        if not args.tray:
            open_window(f"http://127.0.0.1:{other['port']}/?t={other['token']}")
        return

    app = App()
    if getattr(sys, "frozen", False):  # si "Iniciar con Windows" apuntaba a otra copia, usar esta
        try:
            from k552 import winapi
            from k552.server import autostart_command
            if winapi.autostart_get():
                winapi.autostart_set(True, autostart_command())
        except OSError:
            pass
    httpd = serve(app, args.port)
    port = httpd.server_address[1]
    url = f"http://127.0.0.1:{port}/?t={app.token}"
    os.makedirs(APP_DIR, exist_ok=True)
    with open(LOCK, "w", encoding="utf-8") as fh:
        json.dump({"port": port, "token": app.token, "pid": os.getpid()}, fh)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    quit_evt = threading.Event()
    windows: list = []

    def show():
        p = open_window(url)
        if p:
            windows.append(p)
        app.last_ping = time.time()

    tray = None
    if not args.headless:
        from k552.winapi import Tray
        tray = Tray(ICON, "K552 Studio", show, quit_evt.set)
        tray.start()

    try:
        if args.headless:
            print(url, flush=True)
            quit_evt.wait()
        if not args.tray:
            show()
        while not quit_evt.wait(1):
            alive = any(p.poll() is None for p in windows)
            ui_open = alive or time.time() - app.last_ping < 8
            if not ui_open and not app.store.data["automation"].get("background", True):
                break
    except KeyboardInterrupt:
        pass
    finally:
        for p in windows:
            if p.poll() is None:
                p.terminate()
        if tray:
            tray.stop()
        httpd.shutdown()
        app.shutdown()
        try:
            os.remove(LOCK)
        except OSError:
            pass


if __name__ == "__main__":
    main()
