"""
Automatización (hilo que se despierta cada segundo, coste despreciable):

  * Perfiles por aplicación: si la app en primer plano coincide con una regla,
    se aplica su escena; al salir, vuelve la configuración normal.
  * Apagado por inactividad: sin entrada durante N minutos -> brillo 0;
    al volver a usar el PC se restaura. Solo escribe en el teclado en las
    transiciones (nunca en bucle), para no desgastar su memoria.
"""
from __future__ import annotations

import threading


class Automation(threading.Thread):
    def __init__(self, app, sysapi=None, interval=1.0):
        super().__init__(name="k552-auto", daemon=True)
        if sysapi is None:
            from . import winapi as sysapi
        self.app, self.sys, self.interval = app, sysapi, interval
        self._stop = threading.Event()
        self.active_rule: str | None = None   # exe de la regla aplicada
        self.idle_off = False
        self.foreground = ""

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.wait(self.interval):
            try:
                self.tick()
            except Exception:
                pass

    def tick(self):
        d = self.app.store.data
        auto = d["automation"]
        # --- inactividad
        idle_min = auto.get("idle_minutes", 0)
        idle = self.sys.idle_seconds()
        if idle_min and idle >= idle_min * 60 and not self.idle_off:
            self.idle_off = True
            self.app.apply_runtime(lights_off=True)
        elif self.idle_off and (not idle_min or idle < 2):
            self.idle_off = False
            self.app.apply_runtime()
        # --- reglas por aplicación
        exe = self.sys.foreground_exe()
        if not exe or exe in ("python.exe", "pythonw.exe", "k552studio.exe"):
            return  # sin cambio (p. ej. foco en el escritorio o en la propia app)
        self.foreground = exe
        rules = {r["exe"].lower(): r for r in auto.get("rules", []) if r.get("enabled", True)}
        want = exe if exe in rules else None
        if want != self.active_rule:
            self.active_rule = want
            self.app.apply_runtime()
