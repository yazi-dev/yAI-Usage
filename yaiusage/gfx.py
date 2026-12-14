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


def rounded_rect_png(width, height, radius, fill, background=None, border=None, border_width=1, top_only=False):
    """A rounded rectangle, optionally with a border. With no background the corners are transparent.

    `top_only` rounds just the top corners: a bar anchored to a chart baseline. Only the corner
    blocks cost per-pixel work, so full-width cards stay instant.
    """
    width, height = max(1, int(width)), max(1, int(height))
    fill_c = rgb(fill)
    back_c = rgb(background) if background else None
    edge_c = rgb(border) if border else fill_c
    bw = int(border_width) if border else 0
    radius = max(0, min(radius, min(width, height) // 2))
    inner = max(0.0, radius - bw)
    corner = min(max(int(radius + 0.999), bw), width // 2, height // 2)
    n = 4

    def cover(x, y, inset, r):
        """Share of pixel (x, y) inside the rectangle inset by `inset` with corner radius `r`."""
        hits = 0
        for sy in range(n):
            py = y + (sy + .5) / n
            for sx in range(n):
                px = x + (sx + .5) / n
                if px < inset or py < inset:
                    continue
                dx, dy = radius - px, radius - py
                if dx > 0 and dy > 0 and dx * dx + dy * dy > r * r:
                    continue
                hits += 1
        return hits / (n * n)

    def pixel(x, y):
        outer, inside = cover(x, y, 0, radius), cover(x, y, bw, inner)
        if back_c is not None:
            return bytes(_mix(_mix(back_c, edge_c, outer), fill_c, inside)) + b"\xff"
        if outer <= 0:
            return b"\0\0\0\0"
        return bytes(_mix(edge_c, fill_c, min(1.0, inside / outer))) + bytes((round(255 * outer),))

    middle = width - 2 * corner
    top_rows = []
    for y in range(corner):
        left = [pixel(x, y) for x in range(corner)]
        top_rows.append(b"".join(left) + pixel(corner, y) * middle + b"".join(reversed(left)))
    side = [pixel(x, corner) for x in range(corner)]
    plain = b"".join(side) + pixel(corner, corner) * middle + b"".join(reversed(side))
    if top_only:
        bottom_rows = [plain] * corner
    else:
        bottom_rows = list(reversed(top_rows))
    return png_bytes(width, height, b"".join(top_rows) + plain * (height - 2 * corner) + b"".join(bottom_rows))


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
