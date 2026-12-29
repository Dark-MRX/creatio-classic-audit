# Creatio Classic -> Freedom UI 8.3 Audit Report

- **Source:** `UsrOrderPageV2.js`
- **Schemas audited:** `1`
- **Estimated manual refactoring effort:** `23.0 hrs`

| Schema | Entity | Tier | Score | Diff Ops | Details | Rules | Methods | Manual hrs | Hygiene |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `UsrOrderPageV2` | `Order` | **Medium** | 38 | 3 | 1 | 1 | 4 | 23.0 | Clean |

## Clean-Room Hygiene Warnings

No embedded emails, external URLs, IPv4 literals, or secret-like strings detected.

## Legacy Blockers Found

### `UsrOrderPageV2` (Medium, 115 lines)
- [sandbox: 1x] Replace sandbox messaging with Freedom UI HandlerChainService / shared attributes.
- [esq: 1x] Replace client ESQ with @creatio-devkit/common Model API or backend service.
- [service_helper: 1x] Replace ServiceHelper with sdk.HttpClientService.
- [this_get_set: 4x] Replace synchronous this.get/set with async `await request.$context.PDS_*`.
- [extjs: 1x] Replace ExtJS helpers with native JS / sdk.DialogService.
- [process_exec: 1x] Replace with crt.RunBusinessProcessRequest.
- [show_info: 1x] Replace with sdk.DialogService / crt.ShowDialogRequest.
- [async_validate: 1x] Port to crt.SaveRecordRequest handler interceptor (return false without next.handle on error).

---
*Need these schemas migrated to clean Creatio 8.3 Freedom UI at a fixed price (no prod DB access needed)?*  
*Free 24-hour fixed quote & $900 single-card pilot -> https://freedommigrate.dev*
