"""
Persistencia en %LOCALAPPDATA%\\K552Studio\\config.json (sin admin, sin registro).

Escritura atómica (archivo temporal + os.replace): un cierre a mitad de guardado
no corrompe la configuración. Si el JSON está dañado se respalda y se regenera.
"""
from __future__ import annotations

import copy
import json
import os
import threading

from . import userd
from .protocol import LED_COUNT

APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "K552Studio")
ORIGINAL_DIRS = [
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "K552RGB-2_K552RGB-1_ET-8180"),
    r"C:\Program Files (x86)\Redragon K552RGB-1 K552RGB-2 Mechanical Keyboard\Skins",
]

SLOT_NAMES = ["FPS", "MMO", "MOBA", "RTS", "Personal 1", "Personal 2", "Personal 3",
              "Personal 4", "Personal 5", "Personal 6"]


def _blank():
    return [[0, 0, 0] for _ in range(LED_COUNT)]


DEFAULTS = {
    "version": 1,
    "effect": {"mode": 2, "brightness": 4, "speed": 3, "direction": 0,
               "random": True, "color": [255, 32, 64], "surmount": 1},
    "slot": 0,
    "slots": [{"name": n, "colors": _blank()} for n in SLOT_NAMES],
    "keymap": {},            # keymap_idx (str) -> [a, b, c]
    "numpad": False,
    "swatches": ["#ff2d55", "#ff9f0a", "#ffd60a", "#30d158", "#64d2ff", "#0a84ff", "#bf5af2", "#ffffff"],
    "macros": [None] * 12,   # índice i <-> tecla F(13+i)
    "scenes": [],            # [{name, effect, slot}]
    "winlock": False,        # modo juego: tecla Windows desactivada
    "automation": {"rules": [], "idle_minutes": 0, "background": True},
}


class Store:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(APP_DIR, "config.json")
        self._lock = threading.Lock()
        self.data = self._load()

    def _load(self):
        data = copy.deepcopy(DEFAULTS)
        first_run = not os.path.exists(self.path)
        if not first_run:
            try:
                with open(self.path, encoding="utf-8") as fh:
                    saved = json.load(fh)
                data.update({k: v for k, v in saved.items() if k in DEFAULTS})
            except (OSError, ValueError):
                try:
                    os.replace(self.path, self.path + ".corrupto")
                except OSError:
                    pass
        data["slots"] = self._normalize_slots(data.get("slots"))
        self._normalize_extras(data)
        if first_run:
            self.import_original(data)
        return data

    @staticmethod
    def _normalize_extras(data):
        from .macros import sanitize
        m = data.get("macros") if isinstance(data.get("macros"), list) else []
        data["macros"] = [(sanitize(x) if isinstance(x, dict) else None) for x in (m + [None] * 12)[:12]]
        data["scenes"] = [s for s in data.get("scenes") or [] if isinstance(s, dict) and "effect" in s][:24]
        auto = dict(DEFAULTS["automation"])
        if isinstance(data.get("automation"), dict):
            auto.update(data["automation"])
        auto["rules"] = [r for r in auto.get("rules") or [] if isinstance(r, dict) and r.get("exe")][:50]
        auto["idle_minutes"] = max(0, min(240, int(auto.get("idle_minutes") or 0)))
        data["automation"] = auto
        data["winlock"] = bool(data.get("winlock"))
        data["effect"] = Store.clean_effect(data.get("effect"))
        data["slot"] = max(0, min(9, int(data.get("slot") or 0)))
        if not isinstance(data.get("keymap"), dict):
            data["keymap"] = {}

    @staticmethod
    def clean_effect(e) -> dict:
        out = dict(DEFAULTS["effect"])
        if isinstance(e, dict):
            for k in ("mode", "brightness", "speed", "direction", "surmount"):
                try:
                    out[k] = int(e.get(k, out[k]))
                except (TypeError, ValueError):
                    pass
            out["random"] = bool(e.get("random", out["random"]))
            c = e.get("color")
            if isinstance(c, list) and len(c) >= 3:
                out["color"] = [max(0, min(255, int(x))) for x in c[:3]]
        out["brightness"] = max(0, min(4, out["brightness"]))
        out["speed"] = max(0, min(5, out["speed"]))
        return out

    def replace_all(self, new: dict):
        """Restaura una copia de seguridad completa (validando todo)."""
        data = copy.deepcopy(DEFAULTS)
        data.update({k: v for k, v in new.items() if k in DEFAULTS})
        data["slots"] = self._normalize_slots(data.get("slots"))
        self._normalize_extras(data)
        self.data = data

    @staticmethod
    def _normalize_slots(slots):
        out = []
        for i in range(10):
            s = slots[i] if isinstance(slots, list) and i < len(slots) and isinstance(slots[i], dict) else {}
            cols = s.get("colors") if isinstance(s.get("colors"), list) else []
            cols = [[max(0, min(255, int(c))) for c in (rgb + [0, 0, 0])[:3]]
                    for rgb in cols[:LED_COUNT] if isinstance(rgb, list)]
            cols += _blank()[len(cols):]
            out.append({"name": str(s.get("name") or SLOT_NAMES[i])[:24], "colors": cols})
        return out

    def import_original(self, data=None) -> int:
        """Importa los perfiles de iluminación del programa original si existen."""
        data = data if data is not None else self.data
        for d in ORIGINAL_DIRS:
            path = os.path.join(d, "UserDengColor_0.userd")
            if os.path.isfile(path):
                try:
                    parsed = userd.read_file(path)
                except OSError:
                    continue
                n = 0
                for i, s in enumerate(parsed["slots"][:10]):
                    if any(any(c) for c in s["colors"]):
                        data["slots"][i]["colors"] = [c[:] for c in s["colors"][:LED_COUNT]]
                        n += 1
                return n
        return 0

    def save(self):
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, separators=(",", ":"))
            os.replace(tmp, self.path)
