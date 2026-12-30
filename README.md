# creatio-classic-audit

[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org/)
[![CI](https://github.com/Dark-MRX/creatio-classic-audit/actions/workflows/ci.yml/badge.svg)](https://github.com/Dark-MRX/creatio-classic-audit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](SECURITY.md)

**Free, local, zero-dependency CLI auditor** for legacy **Creatio Classic UI (`BasePageV2` / 7.x)** client schemas before migrating to **Creatio 8.3 Freedom UI**.

Since Creatio 8.3.2 retired the Classic UI shell, partners and enterprise teams need a fast way to spot hidden JavaScript blockers *before* quoting or starting a migration.

- **100% local:** no network calls, no database, no customer data required.
- **Accepts:** a single `.js` schema, a directory, or an anonymized metadata `.zip` package.
- **Classifies schema types:** `Page`, `Section`, `Detail`, `MiniPage`, `MixinOrModule`, and skips `AlreadyFreedomUI` (`0h`).
- **22 legacy blockers + 4 Clean-Room hygiene rules:** checks `sandbox`, `ESQ`, `Insert/Update/Delete/BatchQuery`, `ServiceHelper`, `AjaxProvider/fetch`, `this.get/set`, `Ext.*`, DOM/jQuery, `ProcessModuleUtilities`, `asyncValidate`, `onEntityInitialized`, `Terrasoft.chain`, `RightUtilities`, `SysSettings/SysValue`, `LookupUtilities/ModalBox/NetworkUtilities`, `mixins`, `modules`, `messages`, `rules`, `lookupListConfig`, `change:*` listeners, and legacy CSS.
- **Full-package Clean-Room scan:** checks **ALL** `.js`, `.cs`, `.json`, `.xml`, and `.sql` files inside `.zip` archives for embedded emails, URLs, IPv4s, and secret-like literals (`ApiPassword=<redacted>`), plus counts C# `WebService` / `EntityEventListener` files.

## Quick Start

```bash
# Try it on the bundled Classic Order schema or full sample package .zip
python creatio_classic_audit.py examples/UsrOrderPageV2.js -o sample_audit_report.md --json audit.json
python creatio_classic_audit.py examples/sample_classic_package.zip -o pkg_audit.md --fail-on-hygiene

# Or audit your own anonymized package .zip / folder (CI exits code 2 on PII/secret hits)
python creatio_classic_audit.py path/to/anonymized_package.zip -o audit_report.md --json audit.json --fail-on-hygiene
```

Secrets matched by `api_key_like` are automatically redacted (`apiKey=<redacted>`) in reports so you never accidentally share live credentials.

## Sample Output

| Schema | Entity | Tier | Score | Diff Ops | Details | Rules | Methods | Manual hrs | Hygiene |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `UsrOrderPageV2` | `Order` | **Medium** | 38 | 3 | 1 | 1 | 4 | 23.0 | Clean |

## Need This Migrated at a Fixed Price?

I run **FreedomMigrate** — an async, white-label `Classic -> Freedom UI 8.3` migration service built for Creatio partners (UAE, Israel, Singapore, Australia, EU & US).

- **Zero production data access** (Configuration metadata `.zip` only)
- **100% async delivery** (Slack/Jira/PRs + narrated Loom walkthroughs, `<4h` reply SLA)
- **\$690 first-partner pilot** for 1 Medium/Complex card (`Score ≤ 65`) in 5 business days — **\$0 upfront, live 8.3 sandbox Loom demo before invoice + 7-day post-merge fix warranty**

→ Free 24-hour audit & sample walkthrough: **https://freedommigrate.dev**
