"""Desenha um QR code no terminal: python -m app.qr http://192.168.0.10:8100

Usa cores explícitas (preto sobre branco), então funciona em terminal claro ou escuro.
"""
import sys

import segno

BORDER = 3
CHARS = {(1, 1): "█", (1, 0): "▀", (0, 1): "▄", (0, 0): " "}  # (cima, baixo): 1 = módulo escuro


def render(url: str) -> str:
    rows = [list(r) for r in segno.make(url, error="m").matrix]
    width = len(rows[0]) + 2 * BORDER
    blank = [0] * width
    grid = [blank] * BORDER + [[0] * BORDER + r + [0] * BORDER for r in rows] + [blank] * BORDER
    if len(grid) % 2:
        grid.append(blank)
    lines = []
    for top, bottom in zip(grid[0::2], grid[1::2]):
        lines.append("\x1b[30;47m" + "".join(CHARS[(t, b)] for t, b in zip(top, bottom)) + "\x1b[0m")
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("uso: python -m app.qr URL")
    print(render(sys.argv[1]))
