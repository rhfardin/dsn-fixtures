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

    def test_action_policy(self):
        for action, allowed in [
            ("expanded", "2"),
            ("delivered", "2"),
            ("relayed", "2"),
            ("delayed", "4"),
            ("failed", "45"),
        ]:
            for code in "245":
                sample = data.replace(b"failed", action.encode()).replace(
                    b"5.1.1", f"{code}.1.1".encode()
                )
                if code in allowed:
                    self.assertEqual(extract(sample, strict=True)[0]["action"], action)
                else:
                    with self.assertRaises(ValueError):
                        extract(sample, strict=True)
                    self.assertEqual(extract(sample)[0]["action"], action)

    def test_invalid_recipients(self):
        for bad in [
            b"@x.test",
            b"a@-x.test",
            b"a@x..test",
            b".bad@x",
            b"x..y@x",
            b"a@x@x",
            b"a<b>@x",
        ]:
            with self.assertRaises(ValueError):
                extract(data.replace(b"after@private.test", bad))

    def test_duplicate_types(self):
        for sample in [
            data.replace(b"report-type=", b"report-type=delivery-status; report-type="),
            data.replace(
                b"Content-Type: text/plain",
                b"Content-Type: text/plain\nContent-Type: text/plain",
            ),
        ]:
            with self.assertRaises(ValueError):
                extract(sample)

    def test_non_7bit(self):
        with self.assertRaises(ValueError):
            extract(
                data.replace(
                    b"Content-Type: message/delivery-status",
                    b"Content-Type: message/delivery-status\nContent-Transfer-Encoding: base64",
                )
            )

    def test_lf_crlf(self):
        self.assertEqual(rebuild(data), rebuild(data.replace(b"\n", b"\r\n")))
        self.assertNotIn(b"\n", rebuild(data)[0].replace(b"\r\n", b""))

    def test_limits(self):
        from dsn_fixtures import load

        with self.assertRaises(ValueError):
            load([Path("unused")] * 101)

    def test_cleanup_after_failure(self):
        import tempfile
        from unittest.mock import patch

        from dsn_fixtures import write

        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "out"
            with (
                patch.object(Path, "write_bytes", side_effect=[1, OSError()]),
                self.assertRaises(OSError),
            ):
                write([rebuild(data)], out)
            self.assertFalse(out.exists())
