#!/usr/bin/env python3
"""Собирает иконки Android из фирменной иконки DeepSeek Harness.

Источник — icon-maskable-512.png из пакета @deepseek-ai/dsh-web-frontend.
Тёмный знак вырезается из белого фона по яркости, дальше пересобирается
в adaptive-icon (foreground 108dp), legacy-растр и монохром для themed icons.
"""
import os
from PIL import Image

SRC = ("/usr/lib/node_modules/@deepseek-ai/dsh/node_modules/"
       "@deepseek-ai/dsh-web-frontend/dist/icon-maskable-512.png")
BG = (251, 251, 251, 255)          # #FBFBFB, фон иконки DSH
INK = (47, 51, 59)                 # #2F333B, цвет знака
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "res")
DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}


def logo_rgba():
    """Возвращает знак с прозрачным фоном, обрезанный по чернилам."""
    im = Image.open(SRC).convert("RGB")
    px = im.load()
    w, h = im.size
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if 0.2126 * r + 0.7152 * g + 0.0722 * b < 200:
                xs.append(x)
                ys.append(y)
    if not xs:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    pad = 2
    box = (max(0, min(xs) - pad), max(0, min(ys) - pad),
           min(w, max(xs) + 1 + pad), min(h, max(ys) + 1 + pad))
    out = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
    op = out.load()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b = px[x, y]
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            if lum >= 248:      # чистый фон — не трогаем
                continue
            # фон 248 -> alpha 0, знак (lum ~47) -> alpha 255
            a = int(max(0.0, min(1.0, (248.0 - lum) / (248.0 - 47.0))) * 255)
            if a:
                op[x - box[0], y - box[1]] = (INK[0], INK[1], INK[2], a)
    return out


def fit(logo, canvas, ratio):
    """Вписывает знак в квадрат canvas так, чтобы большая сторона = ratio*canvas."""
    size = int(canvas * ratio)
    lw, lh = logo.size
    scale = min(size / lw, size / lh)
    new = (max(1, int(lw * scale)), max(1, int(lh * scale)))
    scaled = logo.resize(new, Image.LANCZOS)
    tile = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    tile.paste(scaled, ((canvas - new[0]) // 2, (canvas - new[1]) // 2), scaled)
    return tile


def main():
    logo = logo_rgba()
    print("logo bbox:", logo.size)
    for dens, factor in DENSITIES.items():
        d = os.path.join(OUT, f"mipmap-{dens}")
        os.makedirs(d, exist_ok=True)

        # legacy-иконка: плотный фон + знак
        n = int(48 * factor)
        legacy = Image.new("RGBA", (n, n), BG)
        legacy.alpha_composite(fit(logo, n, 0.56))
        legacy.save(os.path.join(d, "ic_launcher.png"))

        # adaptive foreground: 108dp, знак в безопасной зоне
        f = int(108 * factor)
        fg = fit(logo, f, 0.52)
        fg.save(os.path.join(d, "ic_launcher_foreground.png"))
        fg.save(os.path.join(d, "ic_launcher_monochrome.png"))

    preview = Image.new("RGBA", (512, 512), BG)
    preview.alpha_composite(fit(logo, 512, 0.62))
    os.makedirs(os.path.join(OUT, "..", "dist"), exist_ok=True)
    preview.save(os.path.join(OUT, "..", "dist", "icon-512.png"))
    print("ok")


if __name__ == "__main__":
    main()
