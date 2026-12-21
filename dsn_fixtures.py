"""Rebuild an RFC 3464 report as a synthetic EML and recipient expectations."""

import argparse
import json
import re
import sys
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
from pathlib import Path

LIMIT = 2 * 1024 * 1024
ACTIONS = {"delivered", "relayed", "expanded", "delayed", "failed"}


def field(block, key, optional=False):
    values = [v for k, v in block.raw_items() if k.lower() == key.lower()]
    if optional and not values:
        return None
    if len(values) != 1:
        raise ValueError(f"Expected one {key}")
    return re.sub(r"\r?\n[ \t]+", " ", values[0]).strip()


def extract(data):
    if len(data) > LIMIT:
        raise ValueError("Input exceeds 2 MiB")
    msg = BytesParser(policy=policy.default).parsebytes(data)
    field(msg, "content-type")
    if (
        msg.get_content_type() != "multipart/report"
        or str(msg.get_param("report-type")).lower() != "delivery-status"
        or msg.defects
    ):
        raise ValueError(
            "Expected a complete multipart/report with report-type=delivery-status"
        )
    parts = list(msg.iter_parts())
    reports = [p for p in parts if p.get_content_type() == "message/delivery-status"]
    if len(reports) != 1 or len(parts) < 2 or reports[0] is not parts[1]:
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
    if len(blocks) < 2 or any(b.defects or b.get_payload() for b in blocks):
        raise ValueError("Malformed or empty status report")
    if (
        not field(blocks[0], "Reporting-MTA")
        or field(blocks[0], "Final-Recipient", True) is not None
    ):
        raise ValueError("Invalid per-message block")
    aliases = {}

    def alias(value):
        match = re.fullmatch(
            r"rfc822;\s*([!-~]+)@([a-zA-Z0-9.-]+)", value, re.IGNORECASE
        )
        if not match or "@" in match[1]:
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


def rebuild(data):
    # All free-form strings are generated locally. Only enums and numeric codes survive.
    results = extract(data)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as f:
            eml, expected = rebuild(f.read(LIMIT + 1))
        args.out.mkdir(mode=0o700)
        (args.out / "report.eml").write_bytes(eml)
        (args.out / "expected.json").write_text(
            json.dumps(expected, indent=2) + "\n", encoding="ascii"
        )
    except (OSError, ValueError, MessageError, RecursionError, IndexError, TypeError):
        parser.error(
            "Check the input format, size and destination. Output must be a new directory."
        )
    print(f"Generated {len(expected)} synthetic recipient records.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
