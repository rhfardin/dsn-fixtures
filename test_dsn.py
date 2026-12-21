import unittest
from pathlib import Path

from dsn_fixtures import LIMIT, extract, rebuild

data = (Path(__file__).parent / "examples/mixed.eml").read_bytes()


class Report(unittest.TestCase):
    def test_rebuild(self):
        eml, rows = rebuild(data)
        self.assertEqual([r["status"] for r in rows], ["5.1.1", "4.2.0"])
        self.assertEqual(rows[0]["original"], rows[1]["final"])
        self.assertNotEqual(rows[0]["original"], rows[0]["final"])
        self.assertEqual(rebuild(eml), (eml, rows))

    def test_leaks(self):
        eml, rows = rebuild(data)
        for token in [
            b"Z9",
            b"private",
            b"author",
            b"after@",
            b"before@",
            b"550",
            b"sensitive",
            b"Diagnostic-Code",
        ]:
            self.assertNotIn(token, eml + str(rows).encode())

    def test_case(self):
        rows = extract(data.replace(b"before@PRIVATE", b"Before@PRIVATE"))
        self.assertNotEqual(rows[0]["original"], rows[1]["final"])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            extract(data.replace(b"Action: failed", b"Action: failed\nAction: delayed"))

    def test_invalid(self):
        for bad in [b"8.1.1", b"5.1.1 (private)", b"5.1.1234", b"5.0"]:
            with self.assertRaises(ValueError):
                extract(data.replace(b"5.1.1", bad))

    def test_bad_action(self):
        with self.assertRaises(ValueError):
            extract(data.replace(b"delayed", b"private"))

    def test_forwarded(self):
        with self.assertRaises(ValueError):
            extract(b"Content-Type: message/rfc822\n\n" + data)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            extract(data.split(b"--private-boundary--")[0])

    def test_size(self):
        with self.assertRaises(ValueError):
            extract(b"x" * (LIMIT + 1))
