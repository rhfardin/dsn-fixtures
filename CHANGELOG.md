# Changes

## 0.3.0

Add `--status-counts` to `--demo` or a batch with `--out` to see the number of recipients per enhanced delivery status in stdout. The generated fixture format is unchanged. Compare failure codes without inspecting individual recipient records.

## 0.2.0

Build a batch of synthetic reports and verify fixture directories offline. Reject malformed MIME headers and use an optional action and status policy. Single-input output paths remain unchanged.

## Upgrading

CLI success now emits JSON. Verify exact file bytes after checkout. Aliases restart per input. Review status codes and relationships before sharing.

## Run the offline demo

Download `dsn-fixtures.pyz` and check its digest against `SHA256SUMS`. Use Python 3.11 or later.

```sh
python3 dsn-fixtures.pyz --demo
```

The wheel installs the `dsn-fixtures` command. The source archive includes examples, tests and a synthetic load check. [See the guide and limits](https://github.com/rhfardin/dsn-fixtures/tree/v0.2.0#readme).

## 0.1.0

Initial command-line preview.
