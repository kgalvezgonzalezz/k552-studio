"""
Protocolo EVision/Sonix del Redragon K552 RGB (VID 0C45, PID 5004).

Verificado contra el teclado real (ver tests/test_device.py):

  Trama: 64 bytes por interrupt OUT, respuesta de 64 bytes por interrupt IN.
    [0]    report id 0x04
    [1:3]  checksum u16 LE = sum(trama[3:64]) & 0xFFFF   (bytes sin signo)
    [3]    comando
    [4]    longitud de payload
    [5:7]  offset u16 LE (byte [7] = 0; en la respuesta, estado)
    [8:]   payload

  La respuesta repite cabecera y su checksum cubre solo [3:8].

Correcciones respecto al análisis previo / al programa original:
  * La colección 0xFF1C NO tiene feature reports (FeatureReportByteLength = 0):
    HidD_SetFeature falla; hay que usar WriteFile/ReadFile.
  * El "contador" de new 1.txt es el checksum de cabecera que devuelve el teclado.
  * El relleno no necesita "arrastrarse": el firmware valida el checksum de la
    trama que recibe. Se usa relleno a cero, determinista.
  * El mapa de teclas de este firmware va por columnas de 6 filas (idx = 6*col+fila).
"""
from __future__ import annotations

from dataclasses import dataclass

REPORT_ID = 0x04
FRAME = 64
MAX_PAYLOAD = 56

CMD_BEGIN = 0x01
CMD_END = 0x02
CMD_SET_PARAMETER = 0x06
CMD_WRITE_KEYMAP = 0x08
CMD_READ_KEYMAP = 0x0F
CMD_READ_COLORS = 0x10
CMD_WRITE_COLORS = 0x11

PARAM_MODE = 0x00            # bloque de 8 bytes: modo, brillo, vel, dir, aleatorio, R, G, B
PARAM_SURMOUNT_COLOR = 0x11

LED_COUNT = 126
COLOR_BYTES = LED_COUNT * 3   # 378
COLOR_CHUNK = 54              # 7 tramas x 54 B (múltiplo de 3: un LED nunca se parte)
KEYMAP_BYTES = 480            # 160 registros x 3 B
KEYMAP_CHUNK = 56
KEYMAP_KEYS = 126             # 21 columnas x 6 filas; el resto del blob se preserva tal cual

BRIGHTNESS_MAX = 4
SPEED_MAX = 5                 # 0 = más rápido, 5 = más lento (en el cable)


class ProtocolError(Exception):
    pass


def checksum(frame: bytes) -> int:
    return sum(frame[3:FRAME]) & 0xFFFF


def build(cmd: int, payload: bytes = b"", offset: int = 0, length: int | None = None,
          param: int | None = None) -> bytes:
    """Construye una trama de 64 B. `param` ocupa el byte de offset bajo (SET_PARAMETER)."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload > 56 bytes")
    if not 0 <= offset <= 0xFFFF:
        raise ValueError("offset fuera de rango")
    f = bytearray(FRAME)
    f[0] = REPORT_ID
    f[3] = cmd
    f[4] = len(payload) if length is None else length
    if param is not None:
        f[5] = param
    else:
        f[5] = offset & 0xFF
        f[6] = offset >> 8
    f[8:8 + len(payload)] = payload
    ck = checksum(f)
    f[1] = ck & 0xFF
    f[2] = ck >> 8
    return bytes(f)


def check_reply(sent: bytes, reply: bytes | None) -> bytes:
    """Valida que la respuesta corresponde a la trama enviada."""
    if reply is None:
        raise ProtocolError("El teclado no respondió")
    if len(reply) < FRAME or reply[0] != REPORT_ID:
        raise ProtocolError(f"Respuesta inválida: {reply[:8].hex(' ')}")
    if reply[3:7] != sent[3:7]:
        raise ProtocolError(f"Respuesta no coincide: enviado {sent[3:8].hex(' ')} "
                            f"recibido {reply[3:8].hex(' ')}")
    return reply


# --- tramas de alto nivel -----------------------------------------------------

@dataclass
class Effect:
    mode: int
    brightness: int = 4
    speed: int = 3
    direction: int = 0
    random: bool = False
    color: tuple = (255, 0, 0)

    def payload(self) -> bytes:
        r, g, b = (max(0, min(255, int(c))) for c in self.color)
        return bytes([
            self.mode & 0xFF,
            max(0, min(BRIGHTNESS_MAX, int(self.brightness))),
            max(0, min(SPEED_MAX, int(self.speed))),
            int(self.direction) & 0xFF,
            1 if self.random else 0,
            r, g, b,
        ])


def effect_frame(effect: Effect) -> bytes:
    return build(CMD_SET_PARAMETER, effect.payload(), param=PARAM_MODE)


def surmount_frame(color_index: int) -> bytes:
    return build(CMD_SET_PARAMETER, bytes([color_index & 0xFF]), param=PARAM_SURMOUNT_COLOR)


def color_frames(colors: bytes) -> list[bytes]:
    """`colors` = 378 B (R,G,B por LED, índice de LED del firmware)."""
    if len(colors) != COLOR_BYTES:
        raise ValueError(f"se esperaban {COLOR_BYTES} bytes de color, hay {len(colors)}")
    return [build(CMD_WRITE_COLORS, colors[o:o + COLOR_CHUNK], offset=o)
            for o in range(0, COLOR_BYTES, COLOR_CHUNK)]


def color_read_frames() -> list[bytes]:
    return [build(CMD_READ_COLORS, offset=o, length=COLOR_CHUNK)
            for o in range(0, COLOR_BYTES, COLOR_CHUNK)]


def keymap_frames(blob: bytes) -> list[bytes]:
    if len(blob) != KEYMAP_BYTES:
        raise ValueError(f"el mapa de teclas debe tener {KEYMAP_BYTES} bytes")
    return [build(CMD_WRITE_KEYMAP, blob[o:o + KEYMAP_CHUNK], offset=o)
            for o in range(0, KEYMAP_BYTES, KEYMAP_CHUNK)]


def keymap_read_frames() -> list[bytes]:
    return [build(CMD_READ_KEYMAP, offset=o, length=min(KEYMAP_CHUNK, KEYMAP_BYTES - o))
            for o in range(0, KEYMAP_BYTES, KEYMAP_CHUNK)]
