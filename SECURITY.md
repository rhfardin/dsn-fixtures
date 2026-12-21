# Security and operating limits

Use trusted local EML files in a restricted working directory. MIME parsing happens before all structure limits can be checked. Original data remains in source files. Generated examples retain status codes, counts and relationships. Inspect all artifacts before sharing. Verification checks consistency only.

Review the [input requirements](README.md) before running the latest release. Use patched runtimes, regular local files and a trusted parent directory. Resource limits in this tool do not cap total process memory or CPU time. Run untrusted inputs in an isolated job with independent limits. Treat command arguments, Python exceptions, logs and output as potentially sensitive.

## Report a vulnerability

Use [GitHub private reporting](https://github.com/rhfardin/dsn-fixtures/security/advisories/new). Include the version, impact and a minimal synthetic example. Keep customer files, tokens and private paths out of reports.
