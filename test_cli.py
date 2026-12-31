"""Exercise the real entry point with a working directory outside the checkout."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import dsn_fixtures as tool

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "examples"


class Command(unittest.TestCase):
    def test_status_counts(self):
        r = json.loads(self.run_cli(0, "--demo", "--status-counts"))
        self.assertEqual(r["status_counts"], {"4.2.0": 1, "5.1.1": 1})

    def test_no_verify_counts(self):
        self.run_cli(2, "--verify", self.out, "--status-counts")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cwd = Path(temp.name)
        self.out = self.cwd / "output"

    def run_cli(self, code, *args):
        r = subprocess.run(
            [sys.executable, str(ROOT / "dsn_fixtures.py"), *args],
            cwd=self.cwd,
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(r.returncode, code, r.stderr)
        self.assertNotIn(b"Traceback", r.stderr)
        if code == 2:
            self.assertFalse(r.stdout)
            return r.stderr.decode()
        self.assertFalse(r.stderr)
        return r.stdout.decode()

    def test_version(self):
        self.assertEqual(self.run_cli(0, "--version").strip(), tool.__version__)
        self.assertIn(
            f'version = "{tool.__version__}"', (ROOT / "pyproject.toml").read_text()
        )

    def test_demo_is_offline_and_creates_nothing(self):
        result = json.loads(self.run_cli(0, "--demo"))
        self.assertFalse(result["review"])
        self.assertEqual(result["schema_version"], 1)
        self.assertFalse(list(self.cwd.iterdir()))

    def test_empty_command(self):
        self.run_cli(2)

    def test_conflicting_modes(self):
        self.run_cli(2, "--demo", "file")

    def test_batch_no_metadata(self):
        raw = self.cwd / "confidential.eml"
        raw.write_bytes(
            (SAMPLES / "mixed.eml").read_bytes().replace(b"Z9", b"DO-NOT-COPY")
        )
        r = json.loads(self.run_cli(0, raw, raw, "--out", self.out, "--strict"))
        self.assertEqual(r["actions"], {"failed": 2, "delayed": 2})
        self.run_cli(0, "--verify", self.out)
        self.assertEqual(
            (self.out / "case-0001/report.eml").read_bytes(),
            (self.out / "case-0002/report.eml").read_bytes(),
        )
        for f in self.out.rglob("*"):
            if f.is_file():
                for marker in (b"DO-NOT-COPY", b"private", b"confidential"):
                    self.assertNotIn(marker, f.read_bytes())
        (self.out / "manifest.json").write_text("{}")
        self.run_cli(1, "--verify", self.out)

    def test_no_partial_batch(self):
        f = self.cwd / "confidential"
        f.write_bytes(b"private")
        err = self.run_cli(2, SAMPLES / "mixed.eml", f, "--out", self.out)
        self.assertNotIn("confidential", err)
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.mkdir()
        self.run_cli(2, SAMPLES / "mixed.eml", "--out", self.out)
        self.assertFalse(list(self.out.iterdir()))

    def test_exact_tree(self):
        self.run_cli(0, SAMPLES / "mixed.eml", "--out", self.out)
        self.run_cli(0, "--verify", self.out)
        extra = self.out / "raw.eml"
        extra.touch()
        self.run_cli(1, "--verify", self.out)
        extra.unlink()
        (self.out / "expected.json").unlink()
        self.run_cli(1, "--verify", self.out)

    def test_noncanonical_message(self):
        self.run_cli(0, SAMPLES / "mixed.eml", "--out", self.out)
        (self.out / "report.eml").write_bytes((SAMPLES / "mixed.eml").read_bytes())
        self.run_cli(1, "--verify", self.out)
