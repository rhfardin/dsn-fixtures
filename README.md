# DSN Fixtures

Turn a multi-recipient bounce into two files for a parser regression test. Keep the delivery outcomes and address relationships while discarding the original message and diagnostics.

[![Checks](https://github.com/rhfardin/dsn-fixtures/actions/workflows/checks.yml/badge.svg)](https://github.com/rhfardin/dsn-fixtures/actions/workflows/checks.yml) · [MIT](LICENSE) · Python 3.11+ · v0.1.0 developer preview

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

## Install and test

Run the examples from the repository root. The Python code uses the standard library. To install the command in an active virtual environment and run the tests locally, use

```sh
python3 -m pip install .
dsn-fixtures --help
python3 -m unittest -v
```

The installed command accepts the same arguments as `python3 dsn_fixtures.py`. See the [implementation](dsn_fixtures.py), [test data](examples/) and [contributor guide](CONTRIBUTING.md).
