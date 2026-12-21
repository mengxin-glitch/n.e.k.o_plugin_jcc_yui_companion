"""Original low-poly pieces for offline tests. No game images or capture APIs."""

import io
import math

from PIL import Image, ImageColor, ImageDraw, ImageEnhance


def piece(kind, angle=0, scale=1):
    """Project lit rings, varying the viewing angle before rasterization."""
    faces = []
    yaw = math.radians(angle)
    pitch = math.radians(21)
    primary, accent = (
        ("#c74633", "#ffdf85"), ("#4371be", "#d2ebfe"), ("#2f8558", "#bde752"),
        ("#9144bd", "#de9eff"), ("#ce8b16", "#414145"), ("#438694", "#87ffff"),
        ("#887353", "#e0c995"), ("#aa4461", "#ff9cb1"),
    )[kind]

    def project(x, y, z):
        x, z = x * math.cos(yaw) - z * math.sin(yaw), z * math.cos(yaw) + x * math.sin(yaw)
        v, d = y * math.cos(pitch) + z * math.sin(pitch), z * math.cos(pitch) - y * math.sin(pitch)
        return (128 + x * 4 * scale, 128 + v * 4 * scale, d)

    def solid(x, y, z, radius, height, paint, taper=1., sides=8, depth=1.):
        color = ImageColor.getrgb(paint)
        top, base = [], []
        for i in range(sides):
            a = i * math.tau / sides
            dx, dz = radius * math.cos(a), radius * math.sin(a) * depth
            top.append(project(x + dx * taper, y - height / 2, z + dz * taper))
            base.append(project(x + dx, y + height / 2, z + dz))
        for i in range(sides):
            factor = .74 + .26 * math.sin((i - .5) * math.tau / sides - yaw + .8)
            poly = [top[i - 1], top[i], base[i], base[i - 1]]
            faces.append((sum(p[2] for p in poly) / 4, poly, tuple(round(v * factor) for v in color)))
        faces.append((sum(p[2] for p in top) / sides + .2, top, tuple(min(255, int(v * 1.18)) for v in color)))

    for side in (-1, 1):
        solid(6 * side, 19, 0, 5, 10, "#3f3848", .7)
    if kind == 0:
        solid(0, 3, 0, 12, 25, primary, .7)
        solid(0, -13, 0, 10, 14, accent)
        solid(0, -11, 8, 8, 5, "#3d2e37", depth=.35)
        solid(-15, 0, 7, 9, 23, primary, .85, 6, .45)
        solid(-15, 0, 11, 3, 19, accent, .9, 4, .4)
        solid(17, -6, 2, 3, 35, "#f2f1eb", .2, 4)
    elif kind == 1:
        solid(0, 8, 0, 18, 28, primary, .4)
        solid(0, -6, 0, 8, 12, accent)
        solid(0, -13, 0, 17, 3, accent)
        solid(0, -21, 0, 12, 16, primary, .05)
        solid(-19, 2, 4, 2, 38, "#edaf69")
        solid(-19, -20, 4, 5, 8, "#52f4f5", .6, 5)
    elif kind == 2:
        solid(0, 9, 0, 8, 22, "#7d4731")
        for x, y, z in ((-13, -4, -2), (14, -4, -2), (0, -11, 2), (0, 1, 6)):
            solid(x, y, z, 11, 20, primary if x else accent, .26, 6)
    elif kind == 3:
        solid(0, 2, 0, 7, 30, primary, 1.2)
        solid(0, -15, 1, 7, 9, accent, .7)
        for side in (-1, 1):
            solid(side * 15, -3, -3, 4, 31, primary, 2.6, 4, .48)
            solid(side * 18, -11, -2, 3, 19, accent, 1.6, 4)
    elif kind == 4:
        solid(0, 4, 0, 17, 27, primary, 1.08, 4)
        solid(0, -17, 0, 10, 12, accent, sides=4)
        solid(0, -16, 8, 6, 4, "#ff6438")
        for side in (-1, 1):
            solid(side * 19, 4, 1, 6, 19, accent, 1.3, 4)
    elif kind == 5:
        for x, y, z in ((-13, 0, -3), (0, -10, 0), (12, 4, 1)):
            solid(x, y, z, 10, 24, accent, .04, 5)
            solid(x, y + 17, z, 3, 12, primary, 3.33, 5)
    elif kind == 6:
        solid(0, 0, 0, 17, 31, primary, .4, 6)
        solid(0, -16, 0, 14, 14, accent, .5, 6)
        solid(0, 7, 13, 11, 8, accent)
    else:
        solid(0, 6, 0, 9, 34, accent, 1.3, 5)
        solid(0, -14, 0, 23, 12, primary, .45)
        solid(0, -23, 0, 10, 8, accent, .25)
    tile = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(tile)
    draw.ellipse((40, 183, 215, 242), (10, 15, 29, 124))
    for _, poly, color in sorted(faces, key=lambda item: item[0]):
        draw.polygon([(p[0], p[1]) for p in poly], fill=color)
    return tile.resize((64, 64), Image.Resampling.LANCZOS)


def board_image(kinds, *, angle=0, scale=1, shift=0, ground="#789481", brightness=1., jpeg=0):
    image = Image.new("RGB", (1280, 720), ground)
    draw = ImageDraw.Draw(image)
    for i, kind in enumerate(kinds):
        x = 254 + i % 6 * 143 + shift
        y = 195 + i // 6 * 122
        draw.rectangle((x - 24, y - 8, x + 24, y - 1), fill="#101426")
        draw.rectangle((x - 22, y - 6, x + 22, y - 3), fill="#ed8e27")
        if kind is not None:
            tile = piece(kind, angle, scale)
            image.paste(tile, (x - 32, y + 23), tile)
    if brightness != 1:
        image = ImageEnhance.Brightness(image).enhance(brightness)
    if jpeg:
        with io.BytesIO() as stream:
            image.save(stream, "JPEG", quality=jpeg)
            stream.seek(0)
            image = Image.open(stream).convert("RGB")
    return image
