"""Tests sin hardware: protocolo, capturas del fabricante, .userd, store, servidor."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MATERIAL = os.path.dirname(ROOT)
sys.path.insert(0, ROOT)

from k552 import layout, protocol as P, userd  # noqa: E402
from k552.store import Store  # noqa: E402


class FakeDevice:
    """Simula el firmware: eco de cabecera, guarda colores, aplica checksum."""

    def __init__(self):
        self.colors = bytearray(P.COLOR_BYTES)
        self.keymap = bytearray(open(os.path.join(ROOT, "k552", "factory_keymap.bin"), "rb").read())
        self.effects = []
        self.out = []
        self.frames = []
        self.spontaneous = 1  # inyecta un reporte espontáneo para probar el filtrado

    def write(self, f):
        assert len(f) == 64 and f[0] == 4
        assert (f[1] | f[2] << 8) == P.checksum(f), "checksum incorrecto"
        self.frames.append(bytes(f))
        cmd, ln, off = f[3], f[4], f[5] | f[6] << 8
        r = bytearray(64)
        r[0:8] = f[0:8]
        if cmd == P.CMD_WRITE_COLORS:
            self.colors[off:off + ln] = f[8:8 + ln]
        elif cmd == P.CMD_READ_COLORS:
            r[8:8 + ln] = self.colors[off:off + ln]
        elif cmd == P.CMD_READ_KEYMAP:
            r[8:8 + ln] = self.keymap[off:off + ln]
        elif cmd == P.CMD_SET_PARAMETER:
            self.effects.append(bytes(f[8:8 + ln]))
        if self.spontaneous:
            self.spontaneous -= 1
            self.out.append(bytes([4, 0x2c, 0, 3, 0x2c] + [0] * 59))
        self.out.append(bytes(r))
        return 64

    def read(self, timeout_ms=0):
        return self.out.pop(0) if self.out else None

    def close(self):
        pass


class FakeInput:
    """Sustituye a SendInput: registra lo que la macro habría tecleado."""

    def __init__(self):
        self.log = []

    def send_key(self, code, up):
        self.log.append(("key", code, up))

    def send_text(self, s):
        self.log.append(("text", s))

    def send_click(self, b):
        self.log.append(("click", b))


class FakeSys:
    def __init__(self):
        self.idle, self.fg = 0.0, "explorer.exe"

    def idle_seconds(self):
        return self.idle

    def foreground_exe(self):
        return self.fg

    def visible_apps(self):
        return ["game.exe"]


class MacroPlayerTests(unittest.TestCase):
    def play(self, macro, wait=2):
        from k552.macros import Player, sanitize
        b = FakeInput()
        p = Player(b)
        p.trigger(0, sanitize(macro))
        p._thread.join(wait)
        return p, b

    def test_repeat_and_release_held_keys(self):
        _, b = self.play({"mode": "repeat", "repeat": 3, "steps": [{"t": "down", "code": "ShiftLeft"},
                                                                   {"t": "tap", "code": "KeyA"}]})
        self.assertEqual(sum(1 for x in b.log if x == ("key", "KeyA", False)), 3)
        # Shift se pulsó y nunca se soltó en la macro: el reproductor lo suelta al final
        self.assertEqual(b.log[-1], ("key", "ShiftLeft", True))

    def test_waits_for_trigger_key_release(self):
        import time
        from k552.macros import Player, sanitize
        b = FakeInput()
        released_at = time.monotonic() + 0.2
        b.is_vk_down = lambda vk: vk == 0x7C and time.monotonic() < released_at
        stamps = []
        orig = b.send_text
        b.send_text = lambda s: (stamps.append(time.monotonic()), orig(s))
        p = Player(b)
        p.trigger(0, sanitize({"steps": [{"t": "text", "s": "x"}]}), wait_release_vk=0x7C)
        p._thread.join(2)
        self.assertEqual(b.log, [("text", "x")])
        self.assertGreaterEqual(stamps[0], released_at)  # nada se escribió con la tecla pulsada

    def test_toggle_stops_on_second_press(self):
        from k552.macros import Player, sanitize
        b = FakeInput()
        p = Player(b)
        m = sanitize({"mode": "toggle", "steps": [{"t": "tap", "code": "KeyZ"}, {"t": "delay", "ms": 5}]})
        p.trigger(1, m)
        import time
        time.sleep(0.15)
        p.trigger(1, m)
        p._thread.join(2)
        self.assertFalse(p._thread.is_alive())
        self.assertGreater(len(b.log), 4)


class AutomationTests(unittest.TestCase):
    def setUp(self):
        from k552.server import App
        self.td = tempfile.TemporaryDirectory()
        self.dev = FakeDevice()
        self.sys = FakeSys()
        self.app = App(Store(os.path.join(self.td.name, "c.json")), transport=lambda: self.dev,
                       system=False, sysapi=self.sys)
        self.app.auto.stop()  # se controla con tick() manual

    def tearDown(self):
        self.app.shutdown()
        self.td.cleanup()

    def test_app_rule_and_idle(self):
        a = self.app
        a.api("/api/scenes", {"scenes": [{"name": "Juego", "effect": {"mode": 6, "color": [0, 255, 0], "brightness": 4}}]})
        a.api("/api/automation", {"rules": [{"exe": "Game.exe", "scene": 0}], "idle_minutes": 5})
        a.api("/api/effect", {"mode": 5, "brightness": 3})
        self.assertTrue(a.device.wait_idle())
        self.sys.fg = "game.exe"
        a.auto.tick()
        self.assertTrue(a.device.wait_idle())
        self.assertEqual(self.dev.effects[-1][:2], bytes([6, 4]))     # escena del juego
        self.sys.fg = "notepad.exe"
        a.auto.tick()
        self.assertTrue(a.device.wait_idle())
        self.assertEqual(self.dev.effects[-1][:2], bytes([5, 3]))     # vuelve a lo normal
        n = len(self.dev.effects)
        self.sys.idle = 301
        a.auto.tick()
        a.auto.tick()                                                  # sin escrituras repetidas
        self.assertTrue(a.device.wait_idle())
        self.assertEqual(self.dev.effects[-1][1], 0)                  # luces apagadas
        self.assertEqual(len(self.dev.effects), n + 1)
        self.sys.idle = 0.5
        a.auto.tick()
        self.assertTrue(a.device.wait_idle())
        self.assertEqual(self.dev.effects[-1][:2], bytes([5, 3]))     # restaurado


class ProtocolTests(unittest.TestCase):
    def test_checksum_matches_vendor_capture(self):
        pk = json.load(open(os.path.join(MATERIAL, "protocol_packets.json"), encoding="utf-8"))["packets"]
        writes = [p for p in pk if p["src"] == "new 2.txt"]
        self.assertEqual(len(writes), 10)
        for p in writes:
            self.assertEqual(P.checksum(bytes.fromhex(p["hex"])), p["checksum"])

    def test_vendor_read_counter_is_header_checksum(self):
        # el "contador" de new 1.txt = checksum de cabecera que devuelve el teclado
        pk = json.load(open(os.path.join(MATERIAL, "protocol_packets.json"), encoding="utf-8"))["packets"]
        for p in [p for p in pk if p["src"] == "new 1.txt"][1:]:
            f = bytes.fromhex(p["hex"])
            self.assertEqual(sum(f[3:8]) & 0xFFFF, p["checksum"])

    def test_build_frame(self):
        f = P.build(P.CMD_BEGIN)
        self.assertEqual(f[:8], bytes([4, 1, 0, 1, 0, 0, 0, 0]))
        self.assertEqual(len(f), 64)

    def test_effect_frame_layout_and_clamping(self):
        f = P.effect_frame(P.Effect(6, 9, -3, 0, True, (300, 128, -1)))
        self.assertEqual(f[3:6], bytes([0x06, 8, 0x00]))
        self.assertEqual(f[8:16], bytes([6, 4, 0, 0, 1, 255, 128, 0]))
        self.assertEqual(f[1] | f[2] << 8, P.checksum(f))

    def test_color_frames(self):
        cols = bytes(range(256)) + bytes(122)
        fr = P.color_frames(cols)
        self.assertEqual(len(fr), 7)
        self.assertEqual([f[5] | f[6] << 8 for f in fr], list(range(0, 378, 54)))
        self.assertEqual(b"".join(f[8:62] for f in fr), cols)
        with self.assertRaises(ValueError):
            P.color_frames(b"\0" * 10)

    def test_keymap_frames(self):
        fr = P.keymap_frames(bytes(480))
        self.assertEqual([f[4] for f in fr], [56] * 8 + [32])


class LayoutTests(unittest.TestCase):
    def test_unique_indices(self):
        for numpad in (False, True):
            ks = layout.keys(numpad)
            self.assertEqual(len({k["id"] for k in ks}), len(ks))
            self.assertEqual(len({k["led"] for k in ks}), len(ks))
            self.assertEqual(len({k["km"] for k in ks}), len(ks))
            self.assertTrue(all(0 <= k["led"] < P.LED_COUNT and 0 <= k["km"] < P.KEYMAP_KEYS for k in ks))
        self.assertEqual(len(layout.keys(False)), 87)
        self.assertEqual(len(layout.keys(True)), 104)

    def test_keymap_index_matches_factory_usage(self):
        fk = open(os.path.join(ROOT, "k552", "factory_keymap.bin"), "rb").read()
        expect = {"esc": 0x29, "a": 0x04, "z": 0x1D, "space": 0x2C, "enter": 0x28, "f12": 0x45,
                  "up": 0x52, "p0": 0x62, "penter": 0x58, "bksp": 0x2A, "scr": 0x47}
        by = {k["id"]: k for k in layout.keys(True)}
        for kid, usage in expect.items():
            i = by[kid]["km"]
            self.assertEqual(fk[3 * i:3 * i + 3], bytes([2, 2, usage]), kid)


class UserdTests(unittest.TestCase):
    def test_roundtrip(self):
        slots = [{"name": f"S{i}", "colors": [[i, 2, 3]] * 126} for i in range(10)]
        parsed = userd.parse(userd.dump(slots, 3))
        self.assertEqual(parsed["mode"], 3)
        self.assertEqual(parsed["slots"][4]["name"], "S4")
        self.assertEqual(parsed["slots"][4]["colors"][0], [4, 2, 3])
        self.assertEqual(parsed["slots"][0]["colors"][5], [0, 2, 3])

    def test_original_file_if_present(self):
        p = r"C:\Program Files (x86)\Redragon K552RGB-1 K552RGB-2 Mechanical Keyboard\Skins\UserDengColor_0.userd"
        if not os.path.exists(p):
            self.skipTest("programa original no instalado")
        d = userd.read_file(p)
        self.assertEqual(len(d["slots"]), 10)
        self.assertEqual(d["slots"][0]["name"], "FPS")
        self.assertEqual(d["slots"][0]["colors"][22], [255, 255, 0])

    def test_tolerant(self):
        d = userd.parse("[Mode0]\n  5\t= 1 ,2,\t3 , 0\ngarbage\n7=1,1,1,1\n")
        self.assertEqual(d["slots"][0]["colors"][5], [1, 2, 3])
        self.assertEqual(d["slots"][0]["colors"][7], [0, 0, 0])


class StoreTests(unittest.TestCase):
    def test_corrupt_config_recovers(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "config.json")
            open(path, "w").write("{no es json")
            s = Store(path)
            self.assertEqual(len(s.data["slots"]), 10)
            s.save()
            self.assertTrue(os.path.exists(path + ".corrupto"))
            self.assertEqual(Store(path).data["effect"]["mode"], s.data["effect"]["mode"])


class ServerTests(unittest.TestCase):
    def setUp(self):
        from k552.server import App, serve
        self.td = tempfile.TemporaryDirectory()
        open(os.path.join(self.td.name, "config.json"), "w").write("{}")
        self.dev = FakeDevice()
        self.app = App(Store(os.path.join(self.td.name, "config.json")), transport=lambda: self.dev,
                       system=False, macro_backend=FakeInput())
        self.httpd = serve(self.app)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self):
        self.httpd.shutdown()
        self.app.shutdown()
        self.td.cleanup()

    def call(self, path, body=None, token=True):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Token": self.app.token if token else "x",
                                              "Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=5).read())

    def test_token_required(self):
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.call("/api/state", token=False)
        self.assertEqual(cm.exception.code, 403)

    def test_effect_reaches_device(self):
        self.call("/api/effect", {"mode": 6, "color": [1, 2, 3], "brightness": 2, "random": False})
        self.assertTrue(self.app.device.wait_idle())
        self.assertEqual(self.dev.effects[-1], bytes([6, 2, 3, 0, 0, 1, 2, 3]))
        self.assertTrue(self.app.device.connected)

    def test_paint_sends_only_changed_chunk(self):
        self.call("/api/slot", {"index": 2})
        self.assertTrue(self.app.device.wait_idle())
        n = len(self.dev.frames)
        self.call("/api/colors", {"slot": 2, "set": {"0": [9, 8, 7]}})
        self.assertTrue(self.app.device.wait_idle())
        sent = [f for f in self.dev.frames[n:] if f[3] == P.CMD_WRITE_COLORS]
        self.assertEqual(len(sent), 1)
        self.assertEqual(bytes(self.dev.colors[0:3]), bytes([9, 8, 7]))

    def test_keymap_write(self):
        self.call("/api/keymap", {"keymap": {"90": [2, 2, 0x48], "999": [1, 1, 1]}})
        self.assertTrue(self.app.device.wait_idle())
        km = [f for f in self.dev.frames if f[3] == P.CMD_WRITE_KEYMAP]
        blob = b"".join(f[8:8 + f[4]] for f in km[-9:])
        self.assertEqual(blob[270:273], bytes([2, 2, 0x48]))
        self.assertEqual(self.app.store.data["keymap"], {"90": [2, 2, 0x48]})

    def test_macro_lifecycle(self):
        r = self.call("/api/macros", {"index": 2, "macro": {"name": "Hola", "steps": [
            {"t": "text", "s": "hi"}, {"t": "tap", "code": "KeyX"}, {"t": "bogus"}, {"t": "tap", "code": "Nope"}]}})
        self.assertEqual(len(r["macro"]["steps"]), 2)  # pasos inválidos descartados
        # asignar la macro a Bloq Despl = F15 (0x6A) en el mapa de teclas
        self.call("/api/keymap", {"keymap": {"90": [2, 2, 0x6A]}})
        self.app.on_macro_key(2)
        self.app.player._thread.join(2)
        self.assertEqual(self.app.player.b.log, [("text", "hi"), ("key", "KeyX", False), ("key", "KeyX", True)])
        # borrar la macro libera también la tecla asignada
        r = self.call("/api/macros", {"index": 2, "macro": None})
        self.assertEqual(r["keymap"], {})

    def test_winlock_and_reset(self):
        self.call("/api/settings", {"winlock": True})
        self.assertTrue(self.app.device.wait_idle())
        blob = self.app.keymap_blob()
        self.assertEqual(blob[33:36], bytes([2, 2, 0]))  # Win izquierda desactivada
        self.assertEqual(self.app.store.data["keymap"], {})  # no ensucia los remapeos del usuario
        self.call("/api/reset", {})
        self.assertTrue(self.app.keymap_is_factory())

    def test_scenes_and_backup_restore(self):
        self.call("/api/scenes", {"scenes": [{"name": "Juego", "effect": {"mode": 6, "color": [0, 255, 0]}, "slot": 3}]})
        self.call("/api/effect", {"mode": 5})
        self.call("/api/scene/apply", {"index": 0})
        self.assertEqual(self.app.store.data["effect"]["mode"], 6)
        backup = json.loads(urllib.request.urlopen(urllib.request.Request(
            self.base + "/api/backup", headers={"X-Token": self.app.token}), timeout=5).read())
        self.call("/api/reset", {})
        self.call("/api/restore", {"config": backup["config"]})
        self.assertEqual(self.app.store.data["scenes"][0]["name"], "Juego")
        self.assertEqual(self.app.store.data["effect"]["mode"], 6)
        # una copia de seguridad corrupta no rompe nada
        self.call("/api/restore", {"config": {"effect": "x", "macros": [1, {"steps": "no"}], "slot": 99}})
        self.assertEqual(self.app.store.data["slot"], 9)

    def test_static_files_no_traversal(self):
        html = urllib.request.urlopen(self.base + "/", timeout=5).read()
        self.assertIn(b"K552 Studio", html)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + "/../k552/server.py", timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
