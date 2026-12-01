"""
Servicio de dispositivo: un único hilo que posee el handle HID.

* Reconexión automática (cada 1,5 s si el teclado no está).
* Coalescencia: la UI puede mandar 60 cambios/s; el hilo solo envía el último
  estado pendiente de cada tipo (efecto, colores, mapa de teclas).
* Colores diferenciales: solo se reenvían los bloques de 54 B que cambiaron
  (pintar una tecla = 1 trama ≈ 12 ms en vez de 7).
* Cada trama espera su respuesta y se valida; los reportes espontáneos del
  teclado se descartan en lugar de desincronizar el diálogo (fallo del original).
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from . import hid_win, protocol as P

RETRY_S = 1.5


class DeviceService:
    def __init__(self, on_event: Callable[[dict], None] | None = None, transport=None):
        self._lock = threading.Condition()
        self._effect: P.Effect | None = None
        self._surmount: int | None = None
        self._colors: bytes | None = None
        self._keymap: bytes | None = None
        self._read_keymap = False
        self._sent_colors: bytes | None = None
        self._dev = None
        self._transport = transport          # inyectable para tests
        self._stop = False
        self._on_event = on_event or (lambda e: None)
        self.connected = False
        self.info: dict = {}
        self.last_error = ""
        self.keymap_cache: bytes | None = None
        self.stats = {"frames": 0, "last_ms": 0.0}
        self._thread = threading.Thread(target=self._run, name="k552-device", daemon=True)

    # -- API pública (no bloqueante) ----------------------------------------
    def start(self):
        self._thread.start()
        return self

    def stop(self):
        with self._lock:
            self._stop = True
            self._lock.notify_all()
        self._thread.join(timeout=3)

    def set_effect(self, effect: P.Effect, surmount: int | None = None):
        with self._lock:
            self._effect = effect
            self._surmount = surmount
            self._lock.notify_all()

    def set_colors(self, colors: bytes):
        if len(colors) != P.COLOR_BYTES:
            raise ValueError("tamaño de colores inválido")
        with self._lock:
            self._colors = bytes(colors)
            self._lock.notify_all()

    def set_keymap(self, blob: bytes):
        if len(blob) != P.KEYMAP_BYTES:
            raise ValueError("tamaño de mapa inválido")
        with self._lock:
            self._keymap = bytes(blob)
            self._lock.notify_all()

    def request_keymap_read(self):
        with self._lock:
            self._read_keymap = True
            self._lock.notify_all()

    def wait_idle(self, timeout=5.0) -> bool:
        end = time.time() + timeout
        with self._lock:
            while self._pending() and time.time() < end:
                self._lock.wait(0.05)
            return not self._pending()

    # -- hilo -----------------------------------------------------------------
    def _pending(self):
        return any(x is not None for x in (self._effect, self._colors, self._keymap)) or self._read_keymap

    def _emit(self, **e):
        try:
            self._on_event(e)
        except Exception:
            pass

    def _connect(self) -> bool:
        try:
            if self._transport is not None:
                self._dev = self._transport()
            else:
                info = hid_win.find_control_interface()
                if info is None:
                    return False
                self._dev = hid_win.HidDevice(info)
                self.info = {"vid": f"{info.vid:04X}", "pid": f"{info.pid:04X}",
                             "fw": f"{info.version >> 8}.{info.version & 0xFF:02X}",
                             "name": "Redragon K552 RGB"}
            while self._dev.read(20):
                pass
            self._xfer(P.build(P.CMD_BEGIN))
            self._xfer(P.build(P.CMD_END))
            self.connected = True
            self._sent_colors = None
            self.last_error = ""
            self._emit(type="device", connected=True, info=self.info)
            return True
        except Exception as ex:  # noqa: BLE001
            self._drop(str(ex))
            return False

    def _drop(self, err: str = ""):
        if self._dev is not None:
            try:
                self._dev.close()
            except Exception:
                pass
        self._dev = None
        was = self.connected
        self.connected = False
        if err:
            self.last_error = err
        if was:
            self._emit(type="device", connected=False, error=err)

    def _xfer(self, frame: bytes) -> bytes:
        self._dev.write(frame)
        for _ in range(8):
            r = self._dev.read(600)
            if r is None:
                break
            if len(r) >= 8 and r[0] == P.REPORT_ID and r[3:7] == frame[3:7]:
                self.stats["frames"] += 1
                return r
            # reporte espontáneo del teclado: se ignora
        raise P.ProtocolError(f"Sin respuesta a la trama {frame[3:8].hex(' ')}")

    def _run(self):
        while True:
            with self._lock:
                if self._stop:
                    break
            if not self.connected and not self._connect():
                with self._lock:
                    self._lock.wait(RETRY_S)
                continue
            with self._lock:
                while not self._stop and not self._pending():
                    self._lock.wait(1.0)
                    if not self._pending():
                        break  # latido: comprobar que sigue conectado
                if self._stop:
                    break
                eff, sur, cols, km, rd = (self._effect, self._surmount, self._colors,
                                          self._keymap, self._read_keymap)
                self._effect = self._surmount = self._colors = self._keymap = None
                self._read_keymap = False
            try:
                t0 = time.perf_counter()
                if not any((eff, cols, km, rd)):
                    self._heartbeat()
                    continue
                if cols is not None:
                    self._send_colors(cols)
                if eff is not None:
                    self._xfer(P.effect_frame(eff))
                    if sur is not None:
                        self._xfer(P.surmount_frame(sur))
                if km is not None:
                    for f in P.keymap_frames(km):
                        self._xfer(f)
                    self.keymap_cache = None
                if rd or km is not None:
                    self.keymap_cache = b"".join(self._xfer(f)[8:8 + f[4]] for f in P.keymap_read_frames())
                    self._emit(type="keymap")
                self.stats["last_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                self._emit(type="synced", ms=self.stats["last_ms"])
            except Exception as ex:  # noqa: BLE001
                # reencola lo no enviado para reintentarlo tras reconectar
                with self._lock:
                    self._effect = self._effect or eff
                    self._surmount = self._surmount if self._surmount is not None else sur
                    self._colors = self._colors or cols
                    self._keymap = self._keymap or km
                self._drop(str(ex))

    def _heartbeat(self):
        if self._transport is None and hid_win.find_control_interface() is None:
            raise hid_win.HidError(0, "Teclado desconectado")

    def _send_colors(self, cols: bytes):
        prev = self._sent_colors
        for f, off in zip(P.color_frames(cols), range(0, P.COLOR_BYTES, P.COLOR_CHUNK)):
            if prev is not None and prev[off:off + P.COLOR_CHUNK] == cols[off:off + P.COLOR_CHUNK]:
                continue
            self._xfer(f)
        self._sent_colors = cols
