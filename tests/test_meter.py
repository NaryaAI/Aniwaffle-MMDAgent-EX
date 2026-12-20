"""Check Meter's PMD mesh, lip morphs and reproducible binary output."""

import hashlib
import io
import struct
import tempfile
import unittest
from pathlib import Path

import meter


class MeterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.model = meter.build(self.folder)
        self.mapping = self.folder / "meter.pmd.shapemap"

    def test_writes_only_the_model_and_mapping(self):
        self.assertEqual(self.model, self.folder / "meter.pmd")
        self.assertEqual(set(self.folder.iterdir()), {self.model, self.mapping})
        self.assertEqual(self.mapping.read_bytes(), b"LIP_A a\nLIP_I i\nLIP_U u\nLIP_O o\n")

    def test_matches_reference_files(self):
        self.assertEqual(
            hashlib.sha256(self.model.read_bytes()).hexdigest(),
            "a551c7a728dfdc19fd3fc6734c1c2a777bffc878cfc26a4bbbc5ea799b0e4281",
        )
        self.assertEqual(
            hashlib.sha256(self.mapping.read_bytes()).hexdigest(),
            "ec4f27a617bc69d53f7e0383db9cfb63071e8d30aa8fae00a49d469be45f733c",
        )

    def test_lip_mapping_targets_distinct_mouth_morphs(self):
        stream = io.BytesIO(self.model.read_bytes())

        def read(layout):
            record = struct.Struct("<" + layout)
            return record.unpack(stream.read(record.size))

        self.assertEqual(read("3sf"), (b"Pmd", 1.0))
        stream.read(20 + 256)  # Model name and comment.
        (vertex_count,) = read("I")
        self.assertEqual(vertex_count, 10880)
        vertices = [read("3f26x") for _ in range(vertex_count)]
        (index_count,) = read("I")
        self.assertEqual(index_count % 3, 0)
        self.assertLess(max(read(f"{index_count}H")), vertex_count)
        (material_count,) = read("I")
        self.assertEqual(sum(read("46xI20x")[0] for _ in range(material_count)), index_count)

        self.assertEqual(read("H"), (1,))  # Single center bone.
        stream.read(39)
        self.assertEqual(read("H"), (0,))  # No IK chains.
        self.assertEqual(read("H"), (5,))  # Base plus four vowel morphs.
        name, count, kind = read("20sIB")
        self.assertEqual((name.rstrip(b"\0"), count, kind), (b"base", 544, 0))
        for index in range(vertex_count - count, vertex_count):
            self.assertEqual(read("I3f"), (index, *vertices[index]))

        shapes = set()
        for line in self.mapping.read_bytes().splitlines():
            _, target = line.split()
            name, size, kind = read("20sIB")
            self.assertEqual((name.rstrip(b"\0"), size, kind), (target, count, 3))
            offsets = []
            for index in range(size):
                local_index, dx, dy, dz = read("I3f")
                self.assertEqual(local_index, index)
                self.assertEqual(dz, 0)
                offsets.append((dx, dy))
            self.assertTrue(any(dx or dy for dx, dy in offsets))
            shapes.add(tuple(offsets))
        self.assertEqual(len(shapes), 4)
