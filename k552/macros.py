"""
Macros por software.

Cada macro i (0..11) se dispara con la tecla F(13+i). En el teclado, la tecla
física elegida se reasigna a esa F13..F24 (uso HID 0x68+i) — remapeo
verificado en el hardware — y la app, que escucha solo esas teclas con
RegisterHotKey, reproduce los pasos con SendInput.

Pasos:  {"t":"down"|"up"|"tap", "code":"KeyA"}   tecla (código de navegador)
        {"t":"delay", "ms":50}                    pausa
        {"t":"text", "s":"hola"}                  texto Unicode
        {"t":"click", "b":"left"|"right"|"middle"} clic del ratón
Modos:  once | repeat (n veces) | toggle (bucle hasta volver a pulsar)
"""
from __future__ import annotations

import threading
import time

MAX_MACROS = 12
MAX_STEPS = 500
USAGE_BASE = 0x68  # HID F13
VALID_T = {"down", "up", "tap", "delay", "text", "click"}


def usage_for(index: int) -> int:
    return USAGE_BASE + index


def sanitize(macro: dict) -> dict:
    """Valida y normaliza una macro recibida de la UI."""
    from .winapi import CODE_TO_VK
    steps = []
    raw = macro.get("steps") if isinstance(macro.get("steps"), list) else []
    for s in raw[:MAX_STEPS]:
        if not isinstance(s, dict) or s.get("t") not in VALID_T:
            continue
        t = s["t"]
        if t in ("down", "up", "tap"):
            if s.get("code") in CODE_TO_VK:
                steps.append({"t": t, "code": s["code"]})
        elif t == "delay":
            steps.append({"t": "delay", "ms": max(1, min(60000, int(s.get("ms", 50))))})
        elif t == "text":
            txt = str(s.get("s", ""))[:2000]
            if txt:
                steps.append({"t": "text", "s": txt})
        elif t == "click":
            steps.append({"t": "click", "b": s.get("b") if s.get("b") in ("left", "right", "middle") else "left"})
    mode = macro.get("mode") if macro.get("mode") in ("once", "repeat", "toggle") else "once"
    return {"name": str(macro.get("name") or "Macro").strip()[:32] or "Macro",
            "steps": steps, "mode": mode, "repeat": max(1, min(999, int(macro.get("repeat", 2))))}


class Player:
    """Reproduce macros en un hilo propio; una sola macro a la vez."""

    def __init__(self, backend=None, on_event=None):
        if backend is None:
            from . import winapi
            backend = winapi
        self.b = backend
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.playing: int | None = None
        self.on_event = on_event or (lambda e: None)

    def trigger(self, index: int, macro: dict, wait_release_vk: int | None = None):
        """Pulsación de la tecla de macro.

        wait_release_vk: tecla física que disparó la macro. Se espera a que el usuario
        la suelte antes de escribir: si se escribe mientras sigue pulsada, la repetición
        automática de Windows se mezcla con la macro (caracteres perdidos o repetidos).
        """
        if self.playing == index and self._thread and self._thread.is_alive():
            if macro["mode"] == "toggle":
                self.stop()   # segunda pulsación detiene el bucle
            return            # en otros modos se ignora la repetición
        self.stop()
        self._cancel = threading.Event()
        self.playing = index
        self._thread = threading.Thread(target=self._run, args=(index, macro, self._cancel, wait_release_vk),
                                        name="k552-macro", daemon=True)
        self._thread.start()

    def _wait_release(self, vk, cancel, timeout=3.0):
        is_down = getattr(self.b, "is_vk_down", None)
        if vk is None or is_down is None:
            return
        end = time.monotonic() + timeout
        while is_down(vk) and time.monotonic() < end and not cancel.is_set():
            cancel.wait(0.005)
        cancel.wait(0.015)  # margen para que la app procese el "soltar"

    def stop(self):
        self._cancel.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def _run(self, index, macro, cancel, wait_release_vk=None):
        held = []
        self.on_event({"type": "macro", "index": index, "playing": True})
        try:
            self._wait_release(wait_release_vk, cancel)
            loops = {"once": 1, "repeat": macro["repeat"]}.get(macro["mode"], 10 ** 9)
            for _ in range(loops):
                for s in macro["steps"]:
                    if cancel.is_set():
                        return
                    t = s["t"]
                    if t == "delay":
                        cancel.wait(s["ms"] / 1000)
                    elif t == "down":
                        self.b.send_key(s["code"], False)
                        held.append(s["code"])
                    elif t == "up":
                        self.b.send_key(s["code"], True)
                        if s["code"] in held:
                            held.remove(s["code"])
                    elif t == "tap":
                        self.b.send_key(s["code"], False)
                        time.sleep(0.008)
                        self.b.send_key(s["code"], True)
                    elif t == "text":
                        try:
                            self.b.send_text(s["s"], cancel=cancel)
                        except TypeError:  # backends sin cancelación (tests)
                            self.b.send_text(s["s"])
                    elif t == "click":
                        self.b.send_click(s["b"])
                if not macro["steps"] or not any(x["t"] == "delay" for x in macro["steps"]):
                    cancel.wait(0.01)  # evita un bucle sin pausas que sature el sistema
        except Exception as ex:  # noqa: BLE001
            self.on_event({"type": "macro_error", "index": index, "error": str(ex)})
        finally:
            for code in reversed(held):  # nunca dejar una tecla "pegada"
                try:
                    self.b.send_key(code, True)
                except Exception:
                    pass
            if self.playing == index:
                self.playing = None
            self.on_event({"type": "macro", "index": index, "playing": False})
