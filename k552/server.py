"""
Servidor local (solo 127.0.0.1) que une la interfaz web con el teclado.

Seguridad: toda llamada /api exige la cabecera X-Token con un token aleatorio
generado al arrancar. Una web externa no puede leerlo ni enviar esa cabecera
sin preflight CORS (que este servidor nunca concede), así que no puede
controlar el teclado ni disparar macros desde el navegador.
"""
from __future__ import annotations

import json
import mimetypes
import os
import queue
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import hidcodes, layout, macros as M, protocol as P, userd
from .device import DeviceService
from .store import DEFAULTS, Store

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.normpath(os.path.join(HERE, "..", "web"))
FACTORY_KEYMAP = open(os.path.join(HERE, "factory_keymap.bin"), "rb").read()

CUSTOM_MODE = 0x14
SURMOUNT_MODE = 0x11
WIN_KEYS = (11, 47)  # Win izquierda / derecha en el mapa de teclas
DISABLED = bytes([2, 2, 0])


def _catalog():
    """Acciones asignables a una tecla en el editor de teclas (F13..F24 quedan para macros)."""
    items = []
    groups = [
        ("Letras", list(range(0x04, 0x1E))),
        ("Números", list(range(0x1E, 0x28))),
        ("Funciones", list(range(0x3A, 0x46))),
        ("Edición y navegación", [0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x39, 0x46, 0x47, 0x48, 0x49, 0x4A,
                                  0x4B, 0x4C, 0x4D, 0x4E, 0x4F, 0x50, 0x51, 0x52, 0x65]),
        ("Símbolos", [0x2D, 0x2E, 0x2F, 0x30, 0x31, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x64]),
        ("Teclado numérico", list(range(0x53, 0x64))),
    ]
    for g, codes in groups:
        for u in codes:
            items.append({"group": g, "name": hidcodes.KEYBOARD.get(u, hex(u)), "rec": [2, 2, u]})
    for bit, name in hidcodes.MODIFIERS.items():
        items.append({"group": "Modificadores", "name": name, "rec": [2, 1, bit]})
    for code, name in hidcodes.CONSUMER.items():
        items.append({"group": "Multimedia", "name": name, "rec": [3, code & 0xFF, code >> 8]})
    items.append({"group": "Especial", "name": "Desactivar tecla", "rec": [2, 2, 0]})
    return items


def autostart_command() -> str:
    exe = sys.executable
    if getattr(sys, "frozen", False):  # versión instalada (K552Studio.exe)
        return f'"{exe}" --tray'
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    main = os.path.normpath(os.path.join(HERE, "..", "main.py"))
    return f'"{w if os.path.isfile(w) else exe}" "{main}" --tray'


class App:
    def __init__(self, store: Store | None = None, transport=None, system: bool = True,
                 macro_backend=None, sysapi=None):
        self.token = secrets.token_urlsafe(24)
        self.store = store or Store()
        self._subs: list[queue.Queue] = []
        self._subs_lock = threading.Lock()
        self._save_timer: threading.Timer | None = None
        self.last_ping = time.time()
        self.system = system
        self.sysapi = sysapi
        self.on_open_window = None   # lo asigna main.py
        self.device = DeviceService(self._broadcast, transport=transport).start()
        self.player = M.Player(macro_backend, self._broadcast) if (system or macro_backend) else None
        self.hotkeys = None
        self.auto = None
        if system:
            from .winapi import HotkeyThread
            self.hotkeys = HotkeyThread(self.on_macro_key)
            self.hotkeys.start()
        if system or sysapi:
            from .automation import Automation
            self.auto = Automation(self, sysapi)
            self.auto.start()
        self._sync_hotkeys()
        self.push_all()

    # -- eventos (SSE) ------------------------------------------------------
    def _broadcast(self, ev: dict):
        with self._subs_lock:
            for q in list(self._subs):
                try:
                    q.put_nowait(ev)
                except queue.Full:
                    pass
        if ev.get("type") == "device" and ev.get("connected"):
            self.push_all()  # al (re)conectar, reaplicar el estado guardado

    def subscribe(self):
        q = queue.Queue(maxsize=256)
        with self._subs_lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q):
        with self._subs_lock:
            if q in self._subs:
                self._subs.remove(q)

    # -- estado efectivo ----------------------------------------------------
    def save_soon(self):
        if self._save_timer:
            self._save_timer.cancel()
        self._save_timer = threading.Timer(0.4, self.store.save)
        self._save_timer.daemon = True
        self._save_timer.start()

    def runtime(self) -> dict:
        """Efecto y perfil que deben estar en el teclado ahora mismo."""
        d = self.store.data
        effect, slot, source = d["effect"], d["slot"], None
        if self.auto and self.auto.active_rule:
            rule = next((r for r in d["automation"]["rules"] if r["exe"].lower() == self.auto.active_rule), None)
            scene = d["scenes"][rule["scene"]] if rule and 0 <= rule.get("scene", -1) < len(d["scenes"]) else None
            if scene:
                effect, slot, source = scene["effect"], scene.get("slot", slot), rule["exe"]
        if self.auto and self.auto.idle_off:
            effect = dict(effect, brightness=0)
            source = "idle"
        return {"effect": effect, "slot": slot, "source": source}

    def apply_runtime(self, lights_off: bool = False):
        rt = self.runtime()
        e = rt["effect"]
        if e["mode"] == CUSTOM_MODE:
            self.device.set_colors(self.slot_bytes(rt["slot"]))
        self.device.set_effect(P.Effect(e["mode"], e["brightness"], e["speed"], e["direction"],
                                        e["random"], tuple(e["color"])),
                               e.get("surmount") if e["mode"] == SURMOUNT_MODE else None)
        self._broadcast({"type": "runtime", "source": rt["source"]})

    def slot_bytes(self, idx: int | None = None) -> bytes:
        idx = self.store.data["slot"] if idx is None else idx
        cols = self.store.data["slots"][idx]["colors"]
        return bytes(c for rgb in cols for c in rgb)

    def keymap_blob(self) -> bytes:
        d = self.store.data
        blob = bytearray(FACTORY_KEYMAP)
        for k, rec in d["keymap"].items():
            i = int(k)
            if 0 <= i < P.KEYMAP_KEYS:
                blob[3 * i:3 * i + 3] = bytes(rec)
        if d["winlock"]:
            for i in WIN_KEYS:
                blob[3 * i:3 * i + 3] = DISABLED
        return bytes(blob)

    def keymap_is_factory(self) -> bool:
        return self.keymap_blob() == FACTORY_KEYMAP

    def push_all(self):
        self.apply_runtime()
        if not self.keymap_is_factory():
            self.device.set_keymap(self.keymap_blob())

    # -- macros ---------------------------------------------------------------
    def _sync_hotkeys(self):
        if self.hotkeys:
            self.hotkeys.set_active([i for i, m in enumerate(self.store.data["macros"]) if m])

    def on_macro_key(self, index: int):
        m = self.store.data["macros"][index] if 0 <= index < M.MAX_MACROS else None
        if m and self.player:
            self.player.trigger(index, m, wait_release_vk=0x7C + index)  # VK_F13 + i

    def state(self):
        d = self.store.data
        return {
            "device": {"connected": self.device.connected, "info": self.device.info,
                       "error": self.device.last_error},
            "effect": d["effect"], "slot": d["slot"], "slots": d["slots"],
            "keymap": d["keymap"], "numpad": d["numpad"], "swatches": d["swatches"],
            "macros": d["macros"], "scenes": d["scenes"], "winlock": d["winlock"],
            "automation": d["automation"], "runtime": self.runtime()["source"],
            "autostart": self._autostart_get(),
            "hotkeysFailed": sorted(self.hotkeys.failed) if self.hotkeys else [],
            "layout": {"tkl": layout.keys(False), "full": layout.keys(True)},
            "factoryKeymap": list(FACTORY_KEYMAP[:P.KEYMAP_KEYS * 3]),
            "catalog": _catalog(),
        }

    def _autostart_get(self):
        if not self.system:
            return False
        from .winapi import autostart_get
        return autostart_get()

    # -- acciones -------------------------------------------------------------
    def api(self, path: str, body: dict):
        d = self.store.data
        if path == "/api/effect":
            e = d["effect"]
            patch = {k: body[k] for k in ("mode", "brightness", "speed", "direction", "surmount", "random", "color")
                     if k in body}
            d["effect"] = Store.clean_effect({**e, **patch})
            self.apply_runtime()
        elif path == "/api/slot":
            d["slot"] = max(0, min(9, int(body["index"])))
            d["effect"]["mode"] = CUSTOM_MODE
            self.apply_runtime()
        elif path == "/api/colors":
            idx = max(0, min(9, int(body.get("slot", d["slot"]))))
            cols = d["slots"][idx]["colors"]
            if "colors" in body:
                for i, rgb in enumerate(body["colors"][:P.LED_COUNT]):
                    cols[i] = [max(0, min(255, int(c))) for c in rgb][:3]
            for led, rgb in (body.get("set") or {}).items():
                i = int(led)
                if 0 <= i < P.LED_COUNT:
                    cols[i] = [max(0, min(255, int(c))) for c in rgb][:3]
            rt = self.runtime()
            if idx == rt["slot"] and rt["effect"]["mode"] == CUSTOM_MODE:
                self.device.set_colors(self.slot_bytes(idx))
        elif path == "/api/slot/rename":
            idx = max(0, min(9, int(body["index"])))
            d["slots"][idx]["name"] = str(body["name"]).strip()[:24] or d["slots"][idx]["name"]
        elif path == "/api/keymap":
            km = {}
            for k, rec in (body.get("keymap") or {}).items():
                i = int(k)
                if 0 <= i < P.KEYMAP_KEYS and isinstance(rec, list) and len(rec) == 3:
                    r = [int(x) & 0xFF for x in rec]
                    if bytes(r) != FACTORY_KEYMAP[3 * i:3 * i + 3]:
                        km[str(i)] = r
            d["keymap"] = km
            self.device.set_keymap(self.keymap_blob())
        elif path == "/api/macros":
            i = int(body["index"])
            if not 0 <= i < M.MAX_MACROS:
                raise ValueError("índice de macro inválido")
            if body.get("macro"):
                d["macros"][i] = M.sanitize(body["macro"])
            else:
                d["macros"][i] = None
                usage = [2, 2, M.usage_for(i)]  # quitar las teclas que la disparaban
                d["keymap"] = {k: v for k, v in d["keymap"].items() if v != usage}
                self.device.set_keymap(self.keymap_blob())
            self._sync_hotkeys()
            self.save_soon()
            return {"ok": True, "macro": d["macros"][i], "keymap": d["keymap"],
                    "hotkeysFailed": sorted(self.hotkeys.failed) if self.hotkeys else []}
        elif path == "/api/macro/test":
            i = int(body["index"])
            m = d["macros"][i] if 0 <= i < M.MAX_MACROS else None
            if not m or not self.player:
                raise ValueError("macro vacía")
            delay = max(0, min(5000, int(body.get("delay_ms", 600))))
            threading.Timer(delay / 1000, self.player.trigger, (i, m)).start()
            return {"ok": True}
        elif path == "/api/macro/stop":
            if self.player:
                self.player.stop()
            return {"ok": True}
        elif path == "/api/scenes":
            scenes = []
            for s in (body.get("scenes") or [])[:24]:
                scenes.append({"name": str(s.get("name") or "Escena")[:32],
                               "effect": Store.clean_effect(s.get("effect")),
                               "slot": max(0, min(9, int(s.get("slot", 0))))})
            # las reglas que apuntaban a escenas borradas se desactivan
            for r in d["automation"]["rules"]:
                if r.get("scene", -1) >= len(scenes):
                    r["scene"] = -1
            d["scenes"] = scenes
            self.apply_runtime()
        elif path == "/api/scene/apply":
            s = d["scenes"][int(body["index"])]
            d["effect"] = Store.clean_effect(s["effect"])
            d["slot"] = s.get("slot", d["slot"])
            self.apply_runtime()
        elif path == "/api/automation":
            a = d["automation"]
            if "rules" in body:
                a["rules"] = [{"exe": str(r["exe"]).strip().lower()[:64], "scene": int(r.get("scene", -1)),
                               "enabled": bool(r.get("enabled", True))}
                              for r in body["rules"][:50] if str(r.get("exe", "")).strip()]
            if "idle_minutes" in body:
                a["idle_minutes"] = max(0, min(240, int(body["idle_minutes"])))
            if "background" in body:
                a["background"] = bool(body["background"])
            if self.auto:
                self.auto.active_rule = None  # reevaluar en el próximo segundo
            self.apply_runtime()
        elif path == "/api/settings":
            if "numpad" in body:
                d["numpad"] = bool(body["numpad"])
            if "swatches" in body:
                d["swatches"] = [str(s)[:9] for s in body["swatches"]][:12]
            if "winlock" in body:
                d["winlock"] = bool(body["winlock"])
                self.device.set_keymap(self.keymap_blob())
            if "autostart" in body and self.system:
                from .winapi import autostart_set
                autostart_set(bool(body["autostart"]), autostart_command())
        elif path == "/api/import":
            n = self.store.import_original()
            if body.get("text"):
                parsed = userd.parse(body["text"])
                n = 0
                for i, s in enumerate(parsed["slots"][:10]):
                    d["slots"][i]["colors"] = [c[:] for c in s["colors"][:P.LED_COUNT]]
                    n += 1
            self.apply_runtime()
            self.save_soon()
            return {"imported": n, "state": self.state()}
        elif path == "/api/restore":
            self.store.replace_all(body.get("config") or {})
            self._sync_hotkeys()
            self.device.set_keymap(self.keymap_blob())
            self.apply_runtime()
            self.save_soon()
            return {"ok": True, "state": self.state()}
        elif path == "/api/reset":
            d["effect"] = dict(DEFAULTS["effect"])
            d["keymap"] = {}
            d["winlock"] = False
            self.apply_runtime()
            self.device.set_keymap(FACTORY_KEYMAP)
        elif path == "/api/ping":
            self.last_ping = time.time()
            return {"ok": True, "device": self.device.connected, "ms": self.device.stats["last_ms"],
                    "runtime": self.runtime()["source"],
                    "foreground": self.auto.foreground if self.auto else ""}
        else:
            raise KeyError(path)
        self.save_soon()
        return {"ok": True}

    def apps(self):
        if not (self.system or self.sysapi):
            return []
        api = self.sysapi
        if api is None:
            from . import winapi as api
        return api.visible_apps()

    def export_userd(self) -> str:
        return userd.dump(self.store.data["slots"], self.store.data["slot"])

    def shutdown(self):
        if self._save_timer:
            self._save_timer.cancel()
        self.store.save()
        if self.auto:
            self.auto.stop()
        if self.player:
            self.player.stop()
        if self.hotkeys:
            self.hotkeys.stop()
        self.device.stop()


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json", extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj).encode())

        def _authorized(self):
            tok = self.headers.get("X-Token") or parse_qs(urlparse(self.path).query).get("t", [""])[0]
            return secrets.compare_digest(tok, app.token)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path.startswith("/api/"):
                if not self._authorized():
                    return self._json(403, {"error": "token"})
                if url.path == "/api/state":
                    return self._json(200, app.state())
                if url.path == "/api/apps":
                    return self._json(200, {"apps": app.apps()})
                if url.path == "/api/backup":
                    body = json.dumps({"k552studio": 1, "config": app.store.data}, indent=1).encode()
                    return self._send(200, body, "application/json",
                                      {"Content-Disposition": 'attachment; filename="k552studio-backup.json"'})
                if url.path == "/api/export":
                    return self._send(200, app.export_userd().encode("cp1252", "replace"), "text/plain",
                                      {"Content-Disposition": 'attachment; filename="UserDengColor_0.userd"'})
                if url.path == "/api/events":
                    return self._sse()
                return self._json(404, {"error": "no encontrado"})
            rel = "index.html" if url.path in ("/", "") else url.path.lstrip("/")
            full = os.path.normpath(os.path.join(WEB, rel))
            if not full.startswith(WEB) or not os.path.isfile(full):
                return self._send(404, b"no encontrado", "text/plain")
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            with open(full, "rb") as fh:
                self._send(200, fh.read(), ctype)

        def do_POST(self):
            url = urlparse(self.path)
            if not self._authorized():
                return self._json(403, {"error": "token"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 4_000_000:
                    return self._json(413, {"error": "demasiado grande"})
                body = json.loads(self.rfile.read(n) or b"{}")
                return self._json(200, app.api(url.path, body))
            except KeyError:
                return self._json(404, {"error": "no encontrado"})
            except (ValueError, TypeError, IndexError, AttributeError, OSError) as ex:
                return self._json(400, {"error": str(ex)})
            except Exception as ex:  # noqa: BLE001 - nunca cortar la conexión sin respuesta
                return self._json(500, {"error": f"error interno: {ex}"})

        def _sse(self):
            q = app.subscribe()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                self.wfile.write(f"data: {json.dumps({'type': 'hello', 'connected': app.device.connected})}\n\n".encode())
                self.wfile.flush()
                while True:
                    try:
                        ev = q.get(timeout=15)
                        msg = f"data: {json.dumps(ev)}\n\n"
                    except queue.Empty:
                        msg = ": keepalive\n\n"
                    self.wfile.write(msg.encode())
                    self.wfile.flush()
            except (OSError, ValueError):
                pass
            finally:
                app.unsubscribe(q)

    return Handler


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Cerrar la ventana corta la conexión de eventos en vivo: es normal, no un error.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def serve(app: App, port: int = 0) -> ThreadingHTTPServer:
    return _Server(("127.0.0.1", port), make_handler(app))
