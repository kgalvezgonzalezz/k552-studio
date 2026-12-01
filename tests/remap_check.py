"""Prueba manual del remapeo: aplica Bloq Despl -> Pausa durante 25 s; pulsa Bloq Despl.
Si se detecta PAUSE, el remapeo funciona. El mapa se restaura al terminar.
Uso: python tests/remap_check.py  [enable]"""
import sys, time, ctypes
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
from k552 import hid_win as h, protocol as P

user32 = ctypes.WinDLL("user32")


def x(d, f, t=800):
    d.write(f)
    for _ in range(8):
        r = d.read(t)
        if r and r[3:7] == f[3:7]:
            return r
    raise SystemExit("sin respuesta")


def read_keymap(d):
    return b"".join(x(d, f)[8:8 + f[4]] for f in P.keymap_read_frames())


ENABLE = P.build(0x0A, bytes.fromhex("aa55100000000100") + bytes(8))
variant = sys.argv[1] if len(sys.argv) > 1 else "plain"  # "plain" o "enable"
with h.HidDevice(h.find_control_interface()) as d:
    while d.read(30):
        pass
    km = read_keymap(d)
    mod = bytearray(km)
    mod[90 * 3:90 * 3 + 3] = bytes([2, 2, 0x48])  # Bloq Despl -> Pausa
    if variant == "enable":
        x(d, ENABLE)
    for f in P.keymap_frames(bytes(mod)):
        x(d, f)
    print("REMAP APLICADO - pulsa Bloq Despl", flush=True)
    seen = set()
    t0 = time.time()
    while time.time() - t0 < 25:
        for vk, name in ((0x91, "SCROLL"), (0x13, "PAUSE")):
            if user32.GetAsyncKeyState(vk) & 0x8000:
                if name not in seen:
                    print("detectada:", name, flush=True)
                seen.add(name)
        time.sleep(0.01)
    if variant == "enable":
        x(d, ENABLE)
    for f in P.keymap_frames(km):
        x(d, f)
    print("RESULTADO:", sorted(seen) or "ninguna tecla", "| mapa restaurado", flush=True)
