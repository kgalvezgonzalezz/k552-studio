"""
Pruebas con el teclado real conectado (se saltan si no está).
Todas son reversibles: restauran lo que leen.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from k552 import hid_win, protocol as P  # noqa: E402

INFO = hid_win.find_control_interface()


def xfer(d, f):
    d.write(f)
    for _ in range(8):
        r = d.read(800)
        if r and r[3:7] == f[3:7]:
            return r
    raise AssertionError("sin respuesta a " + f[3:8].hex(" "))


@unittest.skipIf(INFO is None, "teclado K552 no conectado")
class DeviceTests(unittest.TestCase):
    def setUp(self):
        self.d = hid_win.HidDevice(INFO)
        while self.d.read(20):
            pass

    def tearDown(self):
        self.d.close()

    def test_caps(self):
        # la colección de control usa reportes IN/OUT de 64 B, NO feature reports
        self.assertEqual((INFO.input_len, INFO.output_len, INFO.feature_len), (64, 64, 0))

    def test_handshake(self):
        r = xfer(self.d, P.build(P.CMD_BEGIN))
        self.assertEqual(r[:8], bytes([4, 1, 0, 1, 0, 0, 0, 0]))
        xfer(self.d, P.build(P.CMD_END))

    def test_colors_roundtrip(self):
        rd = lambda: b"".join(xfer(self.d, f)[8:8 + P.COLOR_CHUNK] for f in P.color_read_frames())
        orig = rd()
        mod = bytearray(orig)
        mod[3:6] = bytes([0x21, 0x43, 0x65])
        try:
            for f in P.color_frames(bytes(mod)):
                xfer(self.d, f)
            self.assertEqual(rd(), bytes(mod))
        finally:
            for f in P.color_frames(orig):
                xfer(self.d, f)
        self.assertEqual(rd(), orig)

    def test_keymap_read_is_factory_layout(self):
        km = b"".join(xfer(self.d, f)[8:8 + f[4]] for f in P.keymap_read_frames())
        self.assertEqual(len(km), P.KEYMAP_BYTES)
        self.assertEqual(km[0:3], bytes([2, 2, 0x29]))      # Esc
        self.assertEqual(km[23 * 3:24 * 3], bytes([2, 2, 0x2C]))  # Espacio

    def test_effect_accepted(self):
        f = P.effect_frame(P.Effect(6, 4, 3, 0, False, (255, 0, 0)))
        r = xfer(self.d, f)
        self.assertEqual(r[8:16], f[8:16])


if __name__ == "__main__":
    unittest.main(verbosity=2)
