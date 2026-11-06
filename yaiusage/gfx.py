"""Anti-aliased drawing to PNG and ICO with the standard library: the logo, tray ring and rounded cards."""

import math
import struct
import zlib


def png_bytes(width, height, rgba):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    stride = width * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def ico_bytes(images):
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries = body = b""
    for size, data in images:
        side = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    return header + entries + body


def rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def rounded_rect_png(width, height, radius, fill, background):
    """Only the corners cost per-pixel work, so full-width cards stay instant."""
    fill_rgb, back_rgb = rgb(fill), rgb(background)
    radius = min(radius, min(width, height) / 2)
    corner = int(radius + 0.999)
    samples = 4
    rows = []
    for y in range(corner):
        row = []
        for x in range(corner):
            hits = sum((radius - (x + (sx + .5) / samples)) ** 2 + (radius - (y + (sy + .5) / samples)) ** 2 <= radius ** 2
                       for sy in range(samples) for sx in range(samples))
            row.append(bytes(_mix(back_rgb, fill_rgb, hits / samples ** 2)) + b"\xff")
        rows.append(b"".join(row) + (bytes(fill_rgb) + b"\xff") * (width - 2 * corner) + b"".join(reversed(row)))
    plain = (bytes(fill_rgb) + b"\xff") * width
    return png_bytes(width, height, b"".join(rows) + plain * (height - 2 * corner) + b"".join(reversed(rows)))


def _segment(px, py, ax, ay, bx, by):
    abx, aby = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / (abx * abx + aby * aby)))
    return math.hypot(px - ax - abx * t, py - ay - aby * t)


def gauge_png(size, fraction, ring, track="#3A3F4D", mark="#F4F5F7", tile="#14171E"):
    """The mark: a dark tile, a ring that empties clockwise as a limit is used, and a small y."""
    ring_c, track_c, mark_c, tile_c = rgb(ring), rgb(track), rgb(mark), rgb(tile)
    small = size <= 24
    width = 0.15 if small else 0.11
    radius = 0.5 - width / 2 - (0.0 if small else 0.045)
    stroke = 0.075 if small else 0.052
    samples = 6 if size <= 64 else 3
    out = bytearray()
    for iy in range(size):
        for ix in range(size):
            r = g = b = a = 0.0
            for sy in range(samples):
                for sx in range(samples):
                    x = (ix + (sx + .5) / samples) / size
                    y = (iy + (sy + .5) / samples) / size
                    color = None
                    dx, dy = x - .5, y - .5
                    distance = math.hypot(dx, dy)
                    if abs(distance - radius) <= width / 2:
                        angle = (math.atan2(dx, -dy) / (2 * math.pi)) % 1.0
                        color = ring_c if angle <= fraction else track_c
                    elif not small and abs(dx) ** 4.6 + abs(dy) ** 4.6 <= 0.5 ** 4.6:
                        color = tile_c
                    elif small and distance < radius:
                        color = tile_c
                    if distance < radius - width / 2:
                        if min(_segment(x, y, .385, .36, .5, .53), _segment(x, y, .615, .36, .5, .53),
                               _segment(x, y, .5, .53, .5, .665)) <= stroke:
                            color = mark_c
                    if color:
                        r += color[0]
                        g += color[1]
                        b += color[2]
                        a += 1
            total = samples * samples
            if a:
                out += bytes((round(r / a), round(g / a), round(b / a), round(255 * a / total)))
            else:
                out += b"\0\0\0\0"
    return png_bytes(size, size, bytes(out))
