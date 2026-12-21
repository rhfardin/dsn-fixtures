"""A deterministic large synthetic case for CI. Run from the project root."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dsn_fixtures as dsn

prefix = dsn.DEMO.split(b"Original-Recipient:")[0]
data = (
    prefix
    + b"".join(
        f"Final-Recipient: rfc822; p{i}@example.test\nAction: failed\nStatus: 5.1.1\n\n".encode()
        for i in range(10000)
    )
    + b"--private-boundary--\n"
)
group = dsn.rebuild(data, strict=True)
assert len(group[1]) == 10000
with tempfile.TemporaryDirectory() as d:
    folder = Path(d) / "batch"
    dsn.write([group], folder)
    assert dsn.verify(folder, strict=True)
print("10,000 recipient expectations regenerated and verified")
