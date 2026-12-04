"""The shared archive vectors (vendored from omniabus, see sync_vectors.py) against the index's
archive validator: every case the game installer accepts passes, every refused one fails with
the error the vector names."""

import json
import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import omnia_index as oi  # noqa: E402
import sync_vectors  # noqa: E402

POLICY = oi.Policy.load(Path(__file__).resolve().parent.parent / "policy")


def write_vector_zip(entries: list) -> bytes:
    """The minimal stored-entry writer of omniabus game/tests/framework/zip_fixture.gd."""
    out, central = bytearray(), bytearray()
    for e in entries:
        data = bytes.fromhex(e["data_hex"]) if "data_hex" in e else e.get("data", "").encode()
        name = bytes.fromhex(e["name_hex"]) if "name_hex" in e else e["name"].encode()
        extra = bytes.fromhex(e.get("extra_hex", ""))
        crc = zlib.crc32(data)
        csize, usize = e.get("csize", len(data)), e.get("usize", len(data))
        flags, method = e.get("flags", 0x800), e.get("method", 0)
        offset = len(out)
        out += struct.pack("<IHHHHHIIIHH", 0x04034B50, 20, flags, method, 0, 0x21, crc, csize, usize,
                           len(name), len(extra))
        out += name + extra + data
        central += struct.pack("<IHHHHHHIIIHHHHHII", 0x02014B50, e.get("made_by", 0x031E), 20, flags, method,
                               0, 0x21, crc, csize, usize, len(name), len(extra), 0, 0, 0,
                               e.get("attr", 0x81A40000), offset)
        central += name + extra
    cd_offset = len(out)
    out += central
    out += struct.pack("<IHHHHIIH", 0x06054B50, 0, 0, len(entries), len(entries), len(central), cd_offset, 0)
    return bytes(out)


def mutate(data: bytes, how: str) -> bytes:
    eocd, body = data[-22:], data[:-22]
    if how == "comment":
        return body + eocd[:20] + struct.pack("<H", 4) + b"note"
    if how == "count":
        n = struct.unpack("<H", eocd[10:12])[0] - 1
        return body + eocd[:8] + struct.pack("<HH", n, n) + eocd[12:]
    if how == "disk":
        return body + eocd[:4] + struct.pack("<H", 1) + eocd[6:]
    if how == "gap":
        return body + b"\0\0\0\0" + eocd
    if how == "local_method":
        return data[:8] + struct.pack("<H", 8) + data[10:]
    raise ValueError(how)


class SharedVectorTests(unittest.TestCase):
    def test_copy_matches_its_pin(self):
        self.assertEqual(sync_vectors.main(["check"]), 0)

    def test_shared_vectors(self):
        """Archive level only (structure, names, types, limits, magic numbers, package.toml at
        the root); manifest, licence and script checks are the index's own rules."""
        cases = json.loads(sync_vectors.VECTORS.read_text("utf-8"))["cases"]
        self.assertGreater(len(cases), 55)
        for case in cases:
            data = write_vector_zip(case["entries"])
            if "mutate" in case:
                data = mutate(data, case["mutate"])
            with self.subTest(case=case["case"]), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "v.zip"
                path.write_bytes(data)
                errors = oi.inspect_archive(path, POLICY, structure_only=True).problems.errors
                if case["expect"] == "ok":
                    self.assertEqual(errors, [], case["case"])
                else:
                    pattern = re.compile(case["error"], re.IGNORECASE)
                    self.assertTrue(any(pattern.search(e) for e in errors),
                                    f"{case['case']}: no error matching {case['error']!r} in {errors}")


if __name__ == "__main__":
    unittest.main()
