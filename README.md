# DSN Fixtures

Turn a multi-recipient bounce into two files for a parser regression test. Keep the delivery outcomes and address relationships while discarding the original message and diagnostics.

[![Checks](https://github.com/rhfardin/dsn-fixtures/actions/workflows/checks.yml/badge.svg)](https://github.com/rhfardin/dsn-fixtures/actions/workflows/checks.yml) · [MIT](LICENSE) · Python 3.11+ · [v0.3.0](https://github.com/rhfardin/dsn-fixtures/releases/tag/v0.3.0)

## Try it in under a minute

Download [`dsn-fixtures.pyz`](https://github.com/rhfardin/dsn-fixtures/releases/download/v0.3.0/dsn-fixtures.pyz) and run the built-in synthetic example with Python 3.11 or later. The demo reads no customer files and writes no output files.

```sh
python3 dsn-fixtures.pyz --demo
python3 dsn-fixtures.pyz --help
```

The [release](https://github.com/rhfardin/dsn-fixtures/releases/tag/v0.3.0) also includes a wheel, source archive and `SHA256SUMS`. Compare the download with the matching digest before running. The examples below use a source checkout. Replace `python3 dsn_fixtures.py` with `python3 dsn-fixtures.pyz` to use the archive with your own files.

## Try a mixed delivery report

```sh
python3 dsn_fixtures.py examples/mixed.eml --out output
cat output/expected.json
```

The first delivery failed after forwarding. The second was delayed. The original address for the first delivery appears again as the final address for the second.

```json
[
  {"final":"user1@example.test","original":"user2@example.test","action":"failed","status":"5.1.1"},
  {"final":"user2@example.test","original":null,"action":"delayed","status":"4.2.0"}
]
```

Feed `output/report.eml` into the parser under test. Normalize its result into the four fields above and compare it with `output/expected.json`. Rebuilding the generated report produces the same two outputs. You can also start with a synthetic **Bounce** download from [MailSandbox](https://github.com/rhfardin/mailsandbox).

## What survives

Parsers like [email-bounce-parser](https://github.com/crisp-oss/email-bounce-parser) extract bounce information. DSN Fixtures builds a reusable, minimal MIME message from the structured outcomes in [RFC 3464](https://www.rfc-editor.org/rfc/rfc3464.html).

- Recipient order, repeated aliases, action and enhanced status survive. Domains compare case-insensitively. Local parts preserve case. Aliases reset per report.
- The generator supplies fresh headers, MIME boundaries and text. Source addresses, diagnostics, attached messages and tracking identifiers are excluded. Status patterns and relationships can still be sensitive. Review the result before sharing.
- Input must be a complete top-level `multipart/report` with a direct, 7-bit `message/delivery-status` second part, a Reporting-MTA and simple rfc822 recipients. Forwarded reports, plain-text bounces and internationalized DSNs are outside scope.

Use a fresh destination directory. Exit 0 writes both files. Exit 2 signals a read, format or output error. Input is limited to 2 MiB. Use local files from a trusted source and keep raw mail outside version control. The tool performs no mail delivery.

## Build a fixture corpus

Generate a batch in one command. This example deliberately repeats the synthetic input to show that aliases restart independently.

```sh
python3 dsn_fixtures.py examples/mixed.eml examples/mixed.eml --out corpus --strict
python3 dsn_fixtures.py --verify corpus --strict
```

```text
corpus/
  manifest.json
  case-0001/report.eml
  case-0001/expected.json
  case-0002/report.eml
  case-0002/expected.json
```

The manifest counts two failures and two delays across four recipient records. Case numbers follow argument order. No source paths appear in the output. One input keeps the original two-file layout with no manifest. CLI success now prints a JSON summary. The `rebuild(data)` API still returns bytes and a list.

`--strict` applies an optional fixture policy. Expect 2.x for delivered, relayed and expanded, 4.x for delayed, and 4.x or 5.x for failed. Leave the flag off to reproduce unusual action and status combinations. The parser rejects ambiguous MIME headers and malformed recipient syntax.

Run `--verify` in CI after checkout. It rebuilds each message and compares the entire expected tree, including aliases, CRLF message bytes, LF JSON, manifest counts and filenames. A difference, extra file or broken fixture returns 1. Invalid command use, inaccessible paths and bad source reports return 2. Review the content separately. Regenerating a different internally consistent tree will pass.

Use `**/report.eml -text` in the consuming repository's `.gitattributes` to preserve MIME bytes. Keep arbitrary original mail outside your checkout. Process at most 100 inputs, 32 MiB total and 10,000 recipient records per invocation. All inputs are checked before creating the output directory.

## Automation and development

Use the exit status as the gate. A completed check prints JSON by default with `schema_version` set to `1` and a boolean `review`. Exit 0 means the selected checks passed, 1 means review and 2 means invalid input or an operational error. Handle exit 2 separately before reading stdout.

To install the command inside an active virtual environment, run these commands from the repository root.

```sh
python3 -m pip install .
dsn-fixtures --demo
python3 -m unittest -v
python3 tools/load_check.py
```

See [release changes](CHANGELOG.md), [operating limits and private reporting](SECURITY.md) and [starter tasks for contributors](CONTRIBUTING.md).

## New in 0.3.0

Add `--status-counts` to `--demo` or a batch with `--out` to see the number of recipients per enhanced delivery status in stdout. The generated fixture format is unchanged. Compare failure codes without inspecting individual recipient records.
