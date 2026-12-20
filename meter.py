"""Build Meter, a texture-free PMD character for testing MMDAgent-EX lip sync.

Each part is an ellipsoid. Only the mouth changes shape during speech, so the
four vowel morphs can share a small set of vertices on a single center bone.
"""

import math
from pathlib import Path
from struct import pack

_SLICES = 32
_ROWS = 16
_MOUTH_RADII = (0.68, 0.064, 0.13)
# Horizontal and vertical radii of the mouth for each vowel.
_VOWELS = {
    "a": (0.69, 0.63),
    "i": (1.04, 0.22),
    "u": (0.36, 0.28),
    "o": (0.46, 0.49),
}


def _parts():
    """Yield (color, center, radii) in material order, with the mouth last."""
    ice = (0.86, 0.91, 1.0)
    glass = (0.025, 0.055, 0.10)
    mint = (0.15, 1.0, 0.82)
    cobalt = (0.10, 0.31, 0.68)
    tomato = (1.0, 0.23, 0.19)

    # Torso, breastplate, neck, head and visor.
    yield cobalt, (0, 6.3, 0), (2.36, 1.38, 1.8)
    yield ice, (0, 6.4, -0.1), (2, 1.2, 1.85)
    yield glass, (0, 7.65, 0), (1, 0.64, 1)
    yield ice, (0, 10, 0), (3.25, 2.51, 2.13)
    yield glass, (0, 10, -1.35), (2.98, 2.03, 1.16)

    # Mirrored ear pieces, eyes and cheek marks.
    for side in (-1, 1):
        yield cobalt, (3.14 * side, 10, 0), (0.56, 1.05, 1)
        yield mint, (3.51 * side, 10, -0.22), (0.25, 0.68, 0.63)
        yield mint, (1.13 * side, 10.52, -2.35), (0.23, 0.48, 0.18)
        for mark in range(3):
            x = (1.56 + 0.18 * mark) * side
            yield cobalt, (x, 9.8, -2.245 + 0.062 * mark), (0.05, 0.14, 0.09)

    # Antenna, light and mouth.
    yield glass, (0, 12.6, 0), (0.12, 0.57, 0.12)
    yield mint, (0, 13.17, 0), (0.32, 0.32, 0.32)
    yield tomato, (0, 9.45, -2.53), _MOUTH_RADII


def _sphere():
    """Sample rings from the south pole to the north pole."""
    for row in range(_ROWS + 1):
        elevation = math.pi * (row / _ROWS - 0.5)
        radius = math.cos(elevation)
        for column in range(_SLICES):
            angle = 2 * math.pi * column / _SLICES
            yield radius * math.cos(angle), math.sin(elevation), radius * math.sin(angle)


def _indices():
    """Join adjacent rings with triangles, wrapping the final column to zero."""
    for row in range(_ROWS):
        for column in range(_SLICES):
            left = row * _SLICES + column
            right = row * _SLICES + (column + 1) % _SLICES
            yield from (left, left + _SLICES, right, right, left + _SLICES, right + _SLICES)


def _model_bytes() -> bytes:
    parts = list(_parts())
    sphere = list(_sphere())
    indices = list(_indices())
    vertex_count = len(sphere) * len(parts)
    data = bytearray(b"Pmd")

    def add(layout, *fields):
        data.extend(pack("<" + layout, *fields))

    add("f20s256sI", 1.0, b"Waffle Test Rig", b"Original procedural lip test rig", vertex_count)
    for _, center, radii in parts:
        for point in sphere:
            position = tuple(c + r * p for c, r, p in zip(center, radii, point))
            # Ellipsoid normals scale inversely with the radii.
            normal = tuple(p / r for p, r in zip(point, radii))
            length = math.hypot(*normal)
            unit_normal = tuple(n / length for n in normal)
            add("3f3f2fHHBB", *position, *unit_normal, 0, 0, 0, 0, 100, 1)

    add("I", len(indices) * len(parts))
    for part in range(len(parts)):
        offset = part * len(sphere)
        add(f"{len(indices)}H", *(offset + index for index in indices))

    add("I", len(parts))
    for color, _, _ in parts:
        diffuse = tuple(channel * 0.7 for channel in color)
        ambient = tuple(channel * 0.86 for channel in color)
        add("3f2f3f3fBBI20s", *diffuse, 1, 10, 0, 0, 0, *ambient, 255, 0, len(indices), b"")

    # One center bone with no parent and no inverse kinematics.
    add("H", 1)
    add("20sHHBH3f", "センター".encode("cp932"), 0xFFFF, 0, 1, 0, 0, 10, 0)
    add("H", 0)

    # The base morph addresses global mesh vertices. Vowel offsets address
    # entries in the base morph instead, starting at zero.
    add("H", 1 + len(_VOWELS))
    add("20sIB", b"base", len(sphere), 0)
    _, mouth_center, _ = parts[-1]
    for index, point in enumerate(sphere, start=vertex_count - len(sphere)):
        position = tuple(c + r * p for c, r, p in zip(mouth_center, _MOUTH_RADII, point))
        add("I3f", index, *position)

    for name, (width, height) in _VOWELS.items():
        add("20sIB", name.encode("ascii"), len(sphere), 3)
        for index, (x, y, _) in enumerate(sphere):
            # Lower the center as the mouth opens.
            dx = (width - _MOUTH_RADII[0]) * x
            dy = (height - _MOUTH_RADII[1]) * y - 0.28 * height
            add("I3f", index, dx, dy, 0)

    # Visible morphs, bone display group and no English name extension.
    add("B4H", 4, 1, 2, 3, 4)
    add("B50sIHB", 1, b"Root", 1, 0, 1)
    add("B", 0)
    data.extend(bytes(10 * 100))  # Ten empty toon texture names.
    add("II", 0, 0)  # No rigid bodies or joints.
    return bytes(data)


def build(folder: Path) -> Path:
    """Write Meter and its lip mapping in an existing directory and return the PMD path."""
    model = folder / "meter.pmd"
    model.write_bytes(_model_bytes())
    mapping = "".join(f"LIP_{name.upper()} {name}\n" for name in _VOWELS)
    # Keep LF line endings on Windows too.
    model.with_suffix(".pmd.shapemap").write_bytes(mapping.encode("ascii"))
    return model
