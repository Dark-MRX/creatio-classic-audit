# Contributing

Thank you for helping improve `creatio-classic-audit`!

## Guidelines
1. Keep **zero external dependencies** (Python 3.8+ standard library only).
2. Never add network, socket, HTTP, or telemetry imports (CI enforces this via AST inspection).
3. Add a unit test in `tests/test_auditor.py` for every new legacy pattern or parser fix.
4. Run the test suite locally before opening a PR:

```bash
python -m unittest discover -s tests -v
```

## Adding a Legacy Rule
Append a tuple to `LEGACY_PATTERNS` in `creatio_classic_audit.py`:
`(key, regex, weight_1_to_4, migration_note)`
