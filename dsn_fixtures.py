"""Rebuild an RFC 3464 report as a synthetic EML and recipient expectations."""

import argparse
import json
import re
import shutil
import sys
from collections import Counter
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
from pathlib import Path

__version__ = "0.3.0"
MAX_CASES = 100
MAX_RECORDS = 10000
LIMIT = 2 * 1024 * 1024
ACTIONS = {"delivered", "relayed", "expanded", "delayed", "failed"}


def field(block, key, optional=False):
    values = [v for k, v in block.raw_items() if k.lower() == key.lower()]
    if optional and not values:
        return None
    if len(values) != 1:
        raise ValueError(f"Expected one {key}")
    return re.sub(r"\r?\n[ \t]+", " ", values[0]).strip()


def extract(data, *, strict=False):
    if len(data) > LIMIT:
        raise ValueError("Input exceeds 2 MiB")
    msg = BytesParser(policy=policy.default).parsebytes(data)
    field(msg, "content-type")
    if (
        msg.get_content_type() != "multipart/report"
        or str(msg.get_param("report-type")).lower() != "delivery-status"
        or msg.defects
        or msg["Content-Type"].defects
    ):
        raise ValueError(
            "Expected a complete multipart/report with report-type=delivery-status"
        )
    parts = list(msg.iter_parts())
    for part in parts:
        if (
            field(part, "Content-Type", True) is not None
            and part["Content-Type"].defects
        ):
            raise ValueError("Ambiguous MIME type")
    reports = [p for p in parts if p.get_content_type() == "message/delivery-status"]
    if len(reports) != 1 or len(parts) not in (2, 3) or reports[0] is not parts[1]:
        raise ValueError("Expected a single delivery-status part in second position")
    report = reports[0]
    field(report, "content-type")
    if (
        report.defects
        or not report.is_multipart()
        or (field(report, "Content-Transfer-Encoding", True) or "7bit").lower()
        != "7bit"
    ):
        raise ValueError("Expected a 7-bit delivery report")
    blocks = report.get_payload()
    if any(not v.isascii() or "\x00" in v for b in blocks for _, v in b.raw_items()):
        raise ValueError("Non-ASCII or null byte in delivery status")
    if not 2 <= len(blocks) <= MAX_RECORDS + 1 or any(
        b.defects or b.get_payload() for b in blocks
    ):
        raise ValueError("Malformed or empty status report")
    if (
        not re.fullmatch(
            r"[a-zA-Z0-9-]+;[ \t]*[!-~][ -~]*", field(blocks[0], "Reporting-MTA")
        )
        or field(blocks[0], "Final-Recipient", True) is not None
    ):
        raise ValueError("Invalid per-message block")
    aliases = {}

    def alias(value):
        match = re.fullmatch(
            r"rfc822;\s*([!-~]+)@([a-zA-Z0-9.-]+)", value, re.IGNORECASE
        )
        if (
            not match
            or not re.fullmatch(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+", match[1])
            or match[1].startswith(".")
            or match[1].endswith(".")
            or ".." in match[1]
            or len(match[2]) > 253
            or any(
                not re.fullmatch(r"(?!-)[a-zA-Z0-9-]{1,63}(?<!-)", label)
                for label in match[2].split(".")
            )
        ):
            raise ValueError("Expected simple rfc822 recipient")
        return aliases.setdefault(
            (match[1], match[2].lower()), f"user{len(aliases) + 1}@example.test"
        )

    results = []
    for block in blocks[1:]:
        action = field(block, "Action").lower()
        status = field(block, "Status")
        if action not in ACTIONS or not re.fullmatch(
            r"[245]\.[0-9]{1,3}\.[0-9]{1,3}", status
        ):
            raise ValueError("Unsupported action or status")
        if strict:
            classes = {
                "failed": "45",
                "delayed": "4",
                "delivered": "2",
                "expanded": "2",
                "relayed": "2",
            }
            if status[0] not in classes[action]:
                raise ValueError("Unexpected status class for action")
        final = alias(field(block, "Final-Recipient"))
        original = field(block, "Original-Recipient", True)
        results.append(
            {
                "final": final,
                "original": alias(original) if original is not None else None,
                "action": action,
                "status": status,
            }
        )
    return results


def rebuild(data, *, strict=False):
    # All free-form strings are generated locally. Only enums and numeric codes survive.
    results = extract(data, strict=strict)
    lines = [
        "From: postmaster@example.test",
        "To: sender@example.test",
        "Date: Thu, 01 Jan 2026 00:00:00 +0000",
        "Subject: Synthetic delivery report",
        "MIME-Version: 1.0",
        'Content-Type: multipart/report; report-type=delivery-status; boundary="dsn-test"',
        "",
        "--dsn-test",
        "Content-Type: text/plain; charset=us-ascii",
        "",
        "Synthetic delivery outcomes.",
        "--dsn-test",
        "Content-Type: message/delivery-status",
        "",
        "Reporting-MTA: dns; mx.example.test",
    ]
    for r in results:
        lines.append("")
        if r["original"]:
            lines.append("Original-Recipient: rfc822; " + r["original"])
        lines.extend(
            [
                "Final-Recipient: rfc822; " + r["final"],
                "Action: " + r["action"],
                "Status: " + r["status"],
            ]
        )
    lines.extend(["", "--dsn-test--", ""])
    return "\r\n".join(lines).encode("ascii"), results


def manifest(groups):
    actions = Counter(row["action"] for _, rows in groups for row in rows)
    return {
        "schema_version": 1,
        "reports": len(groups),
        "recipients": sum(actions.values()),
        "actions": dict(sorted(actions.items())),
    }


def files(groups):
    outputs = {}

    def encoded(data):
        return (json.dumps(data, indent=2) + "\n").encode("ascii")

    if len(groups) > 1:
        outputs["manifest.json"] = encoded(manifest(groups))
    for i, (eml, rows) in enumerate(groups, 1):
        prefix = f"case-{i:04d}/" if len(groups) > 1 else ""
        outputs[prefix + "report.eml"] = eml
        outputs[prefix + "expected.json"] = encoded(rows)
    return outputs


def load(paths, strict=False):
    groups = []
    size = count = 0
    if not 1 <= len(paths) <= MAX_CASES:
        raise ValueError("Report count outside limits")
    for path in paths:
        if not path.is_file():
            raise ValueError("Expected regular input")
        with path.open("rb") as f:
            data = f.read(LIMIT + 1)
        size += len(data)
        if size > 32 * 1024**2:
            raise ValueError("Batch exceeds byte limit")
        group = rebuild(data, strict=strict)
        count += len(group[1])
        if count > MAX_RECORDS:
            raise ValueError("Too many recipients")
        groups.append(group)
    return groups


def write(groups, folder):
    outputs = files(groups)
    folder.mkdir(mode=0o700)
    try:
        for name, value in outputs.items():
            path = folder / name
            if path.parent != folder and path.name == "report.eml":
                path.parent.mkdir(mode=0o700)
            path.write_bytes(value)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def matches(folder, groups):
    expected = files(groups)
    # Inspect only the canonical one- or two-level tree. Never follow links.
    dirs = {Path(name).parent.name for name in expected if "/" in name}
    if {entry.name for entry in folder.iterdir()} != dirs | {
        k for k in expected if "/" not in k
    }:
        return False
    for name in dirs:
        sub = folder / name
        if (
            sub.is_symlink()
            or not sub.is_dir()
            or {entry.name for entry in sub.iterdir()}
            != {"report.eml", "expected.json"}
        ):
            return False
    for name, value in expected.items():
        path = folder / name
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_size != len(value)
            or path.read_bytes() != value
        ):
            return False
    return True


def verify(folder, strict=False):
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Invalid directory")
    if (folder / "report.eml").exists():
        paths = [folder / "report.eml"]
    else:
        count = sum(1 for f in folder.iterdir() if f.name.startswith("case-"))
        if not 2 <= count <= MAX_CASES:
            return False
        paths = [folder / f"case-{i:04d}" / "report.eml" for i in range(1, count + 1)]
    if any(f.parent.is_symlink() or f.is_symlink() or not f.is_file() for f in paths):
        return False
    try:
        return matches(folder, load(paths, strict))
    except (
        ValueError,
        MessageError,
        RecursionError,
        IndexError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        AssertionError,
    ):
        return False


DEMO = b'From: postmaster@private.test\nTo: author@private.test\nSubject: Internal ticket Z9\nMIME-Version: 1.0\nContent-Type: multipart/report; report-type=delivery-status; boundary="private-boundary"\n\n--private-boundary\nContent-Type: text/plain\n\nOriginal sensitive text Z9\n--private-boundary\nContent-Type: message/delivery-status\n\nReporting-MTA: dns; mail.private.test\n\nOriginal-Recipient: rfc822; before@private.test\nFinal-Recipient: rfc822; after@private.test\nAction: failed\nStatus: 5.1.1\nDiagnostic-Code: smtp; 550 unknown after@private.test\n\nFinal-Recipient: rfc822; before@PRIVATE.test\nAction: delayed\nStatus: 4.2.0\n\n--private-boundary\nContent-Type: message/rfc822\n\nSubject: Original Z9\n\nPayload Z9\n--private-boundary--\n'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("files", nargs="*", type=Path)
    modes = p.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--out", type=Path, help="New directory for all generated reports"
    )
    modes.add_argument(
        "--verify", type=Path, help="Check canonical fixtures and reject extra files"
    )
    modes.add_argument(
        "--demo",
        action="store_true",
        help="Print synthetic outcomes without writing files",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="Check expected action and status combinations",
    )
    p.add_argument(
        "--status-counts",
        action="store_true",
        help="Count recipients by enhanced delivery status",
    )
    a = p.parse_args(argv)
    if a.verify and a.status_counts:
        p.error("--status-counts requires --demo or --out")
    if bool(a.files) != bool(a.out):
        p.error("Use input files with --out only")
    try:
        if a.verify:
            ok = verify(a.verify, a.strict)
            report = {"schema_version": 1, "review": not ok}
        elif a.demo:
            group = rebuild(DEMO, strict=a.strict)
            groups = [group]
            report = {**manifest([group]), "expected": group[1], "review": False}
        else:
            groups = load(a.files, a.strict)
            write(groups, a.out)
            report = {**manifest(groups), "review": False}
        if a.status_counts:
            counts = Counter(row["status"] for _, rows in groups for row in rows)
            report["status_counts"] = dict(sorted(counts.items()))
    except (
        OSError,
        ValueError,
        MessageError,
        RecursionError,
        IndexError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        AssertionError,
    ):
        p.error(
            "Check report structure, batch limits and paths. Output requires a new directory."
        )
    print(json.dumps(report, indent=2))
    return int(report["review"])


if __name__ == "__main__":
    sys.exit(main())
