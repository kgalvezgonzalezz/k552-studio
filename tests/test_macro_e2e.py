"""
Prueba de punta a punta de macros en Windows (sin teclado físico):
F13 sintético -> RegisterHotKey -> Player -> SendInput -> texto en una ventana real.
Abre durante ~2 s una ventanita de prueba.
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None


@unittest.skipIf(tk is None, "tkinter no disponible")
class MacroE2E(unittest.TestCase):
    def test_hotkey_plays_macro_into_window(self):
        from k552 import winapi
        from k552.macros import Player, sanitize

        macro = sanitize({"name": "e2e", "steps": [
            {"t": "text", "s": "k552 ñandú "},
            {"t": "down", "code": "ShiftLeft"}, {"t": "tap", "code": "KeyO"}, {"t": "up", "code": "ShiftLeft"},
            {"t": "tap", "code": "KeyK"}, {"t": "delay", "ms": 20}, {"t": "tap", "code": "Digit1"}]})
        player = Player()
        fired = []

        def on_hotkey(i):
            fired.append(i)
            player.trigger(i, macro, wait_release_vk=winapi.VK_F13 + i)

        hk = winapi.HotkeyThread(on_hotkey)
        hk.start()
        hk.set_active([11])  # F24: espacio que no suele usar la app abierta
        time.sleep(0.2)
        self.assertNotIn(11, hk.failed, "F24 ya está registrada por otra aplicación")

        root = tk.Tk()
        root.title("K552 Studio - prueba de macro")
        root.geometry("420x80+200+200")
        entry = tk.Entry(root, font=("Segoe UI", 14))
        entry.pack(fill="both", expand=True, padx=10, pady=10)
        root.attributes("-topmost", True)
        root.update()
        root.lift()
        root.focus_force()
        entry.focus_set()
        for _ in range(20):
            root.update()
            time.sleep(0.02)
        self.assertTrue(winapi.foreground_exe().startswith("python"), "la ventana de prueba no obtuvo el foco")

        winapi.send_key("F24", False)   # lo mismo que enviará la tecla física reasignada
        t_hold = time.time() + 0.4      # el usuario mantiene la tecla pulsada 400 ms
        while time.time() < t_hold:
            root.update()
            time.sleep(0.02)
        self.assertEqual(entry.get(), "", "la macro escribió con la tecla todavía pulsada")
        winapi.send_key("F24", True)
        end = time.time() + 3
        while time.time() < end and entry.get() != "k552 ñandú Ok1":
            root.update()
            time.sleep(0.02)
        text = entry.get()
        root.destroy()
        hk.stop()
        self.assertEqual(fired, [11])
        self.assertEqual(text, "k552 ñandú Ok1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
