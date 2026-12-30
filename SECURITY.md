# Security Policy

`creatio-classic-audit` is designed for **air-gapped, Clean-Room pre-migration auditing** of Creatio packages:

- **Zero runtime dependencies** (Python standard library only — no third-party supply-chain exposure).
- **Zero network imports or telemetry** (enforced automatically by an AST test in `tests/test_auditor.py` on every CI run).
- **Automatic secret redaction** (`api_key_like` values are printed as `FieldName=<redacted>` and never echoed into Markdown or JSON reports).
- **CI gate support:** pass `--fail-on-hygiene` to exit with code `2` whenever emails, external URLs, IPv4 addresses, or secret-like literals remain in `.js`, `.cs`, `.json`, `.xml`, or `.sql` files.

## Reporting a Vulnerability
Please email `hello@freedommigrate.dev` with a minimal reproduction (never send live customer credentials or production database dumps).
