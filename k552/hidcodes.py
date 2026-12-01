"""Tablas de códigos HID (Keyboard page 0x07, Consumer page 0x0C) con nombres legibles."""

KEYBOARD = {0x00: "Ninguna"}
KEYBOARD.update({0x04 + i: chr(65 + i) for i in range(26)})
KEYBOARD.update({0x1E + i: str((i + 1) % 10) for i in range(10)})
KEYBOARD.update({
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Espacio",
    0x2D: "-", 0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\", 0x32: "# (ISO)",
    0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/",
    0x39: "Bloq Mayús", 0x46: "Impr Pant", 0x47: "Bloq Despl", 0x48: "Pausa",
    0x49: "Insert", 0x4A: "Inicio", 0x4B: "Re Pág", 0x4C: "Supr", 0x4D: "Fin",
    0x4E: "Av Pág", 0x4F: "→", 0x50: "←", 0x51: "↓", 0x52: "↑",
    0x53: "Bloq Num", 0x54: "Num /", 0x55: "Num *", 0x56: "Num -", 0x57: "Num +",
    0x58: "Num Enter", 0x62: "Num 0", 0x63: "Num .", 0x64: "\\ (ISO)", 0x65: "Menú",
})
KEYBOARD.update({0x3A + i: f"F{i + 1}" for i in range(12)})
KEYBOARD.update({0x68 + i: f"F{i + 13}" for i in range(12)})
KEYBOARD.update({0x59 + i: f"Num {i + 1}" for i in range(9)})

MODIFIERS = {0x01: "Ctrl Izq", 0x02: "Shift Izq", 0x04: "Alt Izq", 0x08: "Win Izq",
             0x10: "Ctrl Der", 0x20: "Shift Der", 0x40: "Alt Der", 0x80: "Win Der"}

CONSUMER = {
    0x00B5: "Pista siguiente", 0x00B6: "Pista anterior", 0x00B7: "Detener",
    0x00CD: "Play/Pausa", 0x00E2: "Silencio", 0x00E9: "Volumen +", 0x00EA: "Volumen -",
    0x0183: "Reproductor", 0x018A: "Correo", 0x0192: "Calculadora", 0x0194: "Mi PC",
    0x0221: "Buscar", 0x0223: "Navegador", 0x0224: "Atrás", 0x0225: "Adelante",
    0x022A: "Favoritos",
}


def record_name(rec: bytes) -> str:
    """Nombre legible de un registro de 3 bytes del mapa de teclas."""
    a, f, v = rec
    if a == 0x02 and f == 0x02:
        return KEYBOARD.get(v, f"Tecla 0x{v:02X}")
    if a == 0x02 and f == 0x01:
        names = [n for bit, n in MODIFIERS.items() if v & bit]
        return " + ".join(names) or "Modificador"
    if a == 0x03:
        code = f | (v << 8)
        return CONSUMER.get(code, f"Multimedia 0x{code:04X}")
    if a == 0x05 and f == 0x28:
        return f"Macro M{v + 1}"
    return f"Especial {a:02X} {f:02X} {v:02X}"
