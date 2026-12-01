"""
Lector/escritor de UserDengColor_N.userd (perfiles de iluminación del original).

Formato INI ANSI, CRLF: [PRESENTMODE], [MODENAME] y [Mode0..9], cada modo con
tool/jcolor/color y 133 entradas `i = R,G,B,flag` (flag 1 = LED sin usar).
El índice i es el índice de LED del firmware (verificado contra el teclado).
Parser tolerante: espacios/tabs irregulares, claves con espacios ("color ="),
líneas corruptas ignoradas.
"""
from __future__ import annotations

import re

ENTRIES = 133
_ENTRY = re.compile(r"^\s*(\d+)\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(\d+))?")
_KV = re.compile(r"^\s*([A-Za-z]+)\s*=\s*(.*?)\s*$")


def _clamp(v):
    return max(0, min(255, int(v)))


def parse(text: str) -> dict:
    """Devuelve {'mode': int, 'slots': [{'name', 'colors': [[r,g,b] x ENTRIES]}]}"""
    section = None
    names: dict[int, str] = {}
    slots: dict[int, list] = {}
    current_mode = 0
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        if not line:
            continue
        if line.startswith("[") and "]" in line:
            section = line[1:line.index("]")].strip().lower()
            if section.startswith("mode") and section[4:].isdigit():
                slots.setdefault(int(section[4:]), [[0, 0, 0] for _ in range(ENTRIES)])
            continue
        if section == "presentmode":
            m = _KV.match(line)
            if m and m.group(1).lower() == "mode" and m.group(2).isdigit():
                current_mode = int(m.group(2))
        elif section == "modename":
            k, _, v = line.partition("=")
            if k.strip().isdigit():
                names[int(k.strip())] = v.strip()
        elif section and section.startswith("mode") and section[4:].isdigit():
            m = _ENTRY.match(line)
            if m:
                i = int(m.group(1))
                if 0 <= i < ENTRIES:
                    r, g, b = (_clamp(m.group(n)) for n in (2, 3, 4))
                    flag = int(m.group(5) or 0)
                    slots[int(section[4:])][i] = [0, 0, 0] if flag == 1 else [r, g, b]
    count = max(list(slots) + list(names) + [-1]) + 1
    out = []
    for n in range(count):
        out.append({"name": names.get(n, f"CUSTOMIZE{n - 3}" if n > 3 else f"Modo {n}"),
                    "colors": slots.get(n, [[0, 0, 0] for _ in range(ENTRIES)])})
    return {"mode": current_mode, "slots": out}


def dump(slots: list[dict], current: int = 0) -> str:
    """Serializa al formato del original (compatible para cargarlo en él)."""
    lines = ["[PRESENTMODE]", f"mode={current}", "", "[MODENAME]"]
    lines += [f"{i}={s['name']}" for i, s in enumerate(slots)]
    lines.append("")
    for i, s in enumerate(slots):
        lines += [f"[Mode{i}]", "tool=0", "jcolor=0,0,0", "color =255,0,0", ""]
        cols = list(s["colors"]) + [[0, 0, 0]] * (ENTRIES - len(s["colors"]))
        for j, (r, g, b) in enumerate(cols[:ENTRIES]):
            flag = 1 if (r, g, b) == (0, 0, 0) else 0
            lines.append(f"{j}\t=\t{r},\t{g},\t{b},\t{flag}")
        lines.append("")
    return "\r\n".join(lines) + "\r\n"


def read_file(path: str) -> dict:
    with open(path, "rb") as fh:
        data = fh.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return parse(data.decode(enc))
        except UnicodeDecodeError:
            continue
    return parse(data.decode("latin-1", "replace"))
