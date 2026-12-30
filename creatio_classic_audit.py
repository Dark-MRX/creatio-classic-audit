#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
creatio-classic-audit v2.0 (Open-Source Read-Only Auditor)
Zero-dependency Python 3 CLI for auditing legacy Creatio Classic UI (BasePageV2 / 7.x)
packages BEFORE migrating to Creatio 8.3 Freedom UI.

Runs 100% locally. No database, no network access, no customer data required.
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


CTA_URL = "https://freedommigrate.dev"
TEXT_EXTENSIONS_FOR_HYGIENE = {".js", ".cs", ".json", ".xml", ".sql"}

LEGACY_PATTERNS: List[Tuple[str, str, int, str]] = [
    ("sandbox", r"\bsandbox\.(publish|subscribe|registerMessages)\b", 3,
     "Replace sandbox messaging with Freedom UI HandlerChainService / shared attributes."),
    ("esq", r"\bTerrasoft\.EntitySchemaQuery\b|\bthis\.getEntitySchemaQuery\s*\(", 4,
     "Replace client ESQ with @creatio-devkit/common Model API or backend service."),
    ("dml_query", r"\bTerrasoft\.(InsertQuery|UpdateQuery|DeleteQuery|BatchQuery)\b", 4,
     "Replace client DML/BatchQuery with Model.save()/delete() or a backend service."),
    ("service_helper", r"\bServiceHelper\.callService\b", 3,
     "Replace ServiceHelper with sdk.HttpClientService."),
    ("ajax_fetch", r"\bTerrasoft\.AjaxProvider\b|\bfetch\s*\(", 3,
     "Replace AjaxProvider/fetch with sdk.HttpClientService."),
    ("this_get_set", r"\bthis\.(get|set)\s*\(", 1,
     "Replace synchronous this.get/set with async `await request.$context.PDS_*`."),
    ("extjs", r"\bExt\.(encode|decode|isEmpty|apply|create|Msg|getCmp)\b", 2,
     "Replace ExtJS helpers with native JS / sdk.DialogService."),
    ("jquery_dom", r"\b(document\.querySelector|document\.getElementById|\$\()", 3,
     "Remove direct DOM manipulation; use Angular/Freedom UI custom components."),
    ("process_exec", r"\bProcessModuleUtilities\.executeProcess\b", 2,
     "Replace with crt.RunBusinessProcessRequest."),
    ("show_info", r"\bthis\.(showInformationDialog|showConfirmationDialog|showWarningMessage)\b", 2,
     "Replace with sdk.DialogService / crt.ShowDialogRequest."),
    ("async_validate", r"\basyncValidate\b", 4,
     "Port to crt.SaveRecordRequest handler interceptor (return false without next?.handle on error)."),
    ("on_entity_init", r"\bonEntityInitialized\b", 2,
     "Port to crt.HandleViewModelInitRequest / post-load handler."),
    ("chain_callbacks", r"\bTerrasoft\.chain\s*\(", 2,
     "Rewrite callback-based Terrasoft.chain into linear async/await."),
    ("rights_util", r"\bRightUtilities\b", 3,
     "Replace RightUtilities with sdk.RightsService."),
    ("sys_settings", r"\bSysSettings\.querySysSettings|\bTerrasoft\.SysValue\b", 2,
     "Replace with sdk.SysSettingsService / sdk.SysValuesService."),
    ("modal_nav", r"\b(LookupUtilities\.Open|ModalBox\.|openCardInChain|NetworkUtilities\.)", 3,
     "Replace with crt.OpenPageRequest / crt.OpenLookupPageRequest / dialogs."),
    ("page_lifecycle", r"\b(getActions|getSectionActions|reloadEntity|updateDetail)\s*(?:\(|:)", 2,
     "Map actions to crt.MenuItem and reloads to crt.LoadDataRequest."),
    ("card_mode", r"\b(isAddMode|isEditMode|isCopyMode)\s*\(", 1,
     "Check request.$context.CardState instead of Classic helpers."),
    ("server_channel", r"\b(ServerChannel\.on|MsgChannelUtilities)\b", 3,
     "Verify WebSocket listener lifecycle in Freedom UI handlers."),
    ("lookup_filter", r"\blookupListConfig\b", 3,
     "Replace lookupListConfig.filter by intercepting crt.LoadDataRequest for PDS_<Col>_List."),
    ("attr_change_sub", r"\bthis\.on\s*\(\s*[\"']change:", 2,
     "Port change listeners to guarded crt.HandleViewModelAttributeChangeRequest."),
    ("custom_css", r"\bdomAttributes\b|\bless\b|\bwrapClass\b", 2,
     "Replace legacy CSS injection with Freedom UI grid layout / theme tokens."),
]

CLEAN_ROOM_PATTERNS: List[Tuple[str, str]] = [
    ("email", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("url_http", r"https?://(?!schemas\.|www\.w3\.org|academy\.creatio\.com|example\.com)[^\s\"'<>]+"),
    ("api_key_like", r"(?i)[A-Za-z0-9_]*(?:api[_-]?key|secret|token|password|bearer)\s*[:=]\s*[\"'][^\"']{6,}[\"']"),
    ("ipv4", r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
]


@dataclass
class AuditItem:
    file_path: str
    schema_name: str
    schema_type: str
    entity_schema: str
    lines: int
    diff_ops: int
    attributes_count: int
    details_count: int
    business_rules_count: int
    mixins_count: int
    modules_count: int
    messages_count: int
    methods_count: int
    legacy_hits: Dict[str, int] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    clean_room_flags: Dict[str, List[str]] = field(default_factory=dict)
    complexity_score: int = 0
    tier: str = "Simple"
    est_manual_hours: float = 0.0


def strip_comments(code: str) -> str:
    pat = r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*[\s\S]*?\*/)'
    return re.sub(pat, lambda m: "" if m.group(0).startswith(("//", "/*")) else m.group(0), code)


def extract_block(text: str, start: int, o: str, c: str) -> Optional[str]:
    i = text.find(o, start)
    if i == -1:
        return None
    depth, q, esc = 0, None, False
    for idx in range(i, len(text)):
        ch = text[idx]
        if q:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == q:
                q = None
            continue
        if ch in ("'", '"', "`"):
            q = ch
            continue
        if ch == o:
            depth += 1
        elif ch == c:
            depth -= 1
            if depth == 0:
                return text[i:idx + 1]
    return None


def count_section_keys(code: str, name: str, o: str = "{", c: str = "}") -> int:
    m = re.search(rf'\b{name}\s*:\s*(?:/\*\*[^*]*\*/\s*)?\{o}', code)
    if not m:
        return 0
    blk = extract_block(code, m.start(), o, c)
    if not blk:
        return 0
    if o == "[":
        return len(re.findall(r'"operation"\s*:', blk)) or len(re.findall(r'\boperation\s*:', blk))
    depth, q, esc, count = 0, None, False, 0
    for ch in blk[1:-1]:
        if q:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == q:
                q = None
            continue
        if ch in ("'", '"'):
            q = ch
            continue
        if ch in "{[(":
            depth += 1
        elif ch in "}])":
            depth = max(0, depth - 1)
        elif depth == 0 and ch == ":":
            count += 1
    return count


def scan_hygiene(raw: str) -> Dict[str, List[str]]:
    flags: Dict[str, List[str]] = {}
    for key, pat in CLEAN_ROOM_PATTERNS:
        raw_hits = sorted(set(re.findall(pat, raw)))
        if not raw_hits:
            continue
        if key == "api_key_like":
            redacted = [re.split(r"\s*[:=]\s*", h, maxsplit=1)[0] + "=<redacted>" for h in raw_hits[:10]]
            flags[key] = sorted(set(redacted))
        else:
            flags[key] = raw_hits[:10]
    return flags


def classify_schema(code: str, schema_name: str, parent_hint: str = "") -> str:
    if "@creatio-devkit" in code or "viewConfigDiff" in code:
        return "AlreadyFreedomUI"
    p = parent_hint.lower()
    sn = schema_name.lower()
    if "basesection" in p or ("sectionv2" in sn and "diff" in code):
        return "Section"
    if "basepage" in p or "pagev2" in sn:
        return "Page"
    if "baseminipage" in p or "minipage" in sn:
        return "MiniPage"
    if "basegriddetail" in p or "detailv2" in sn or "ConfigurationGridUtilities" in code:
        return "Detail"
    if re.search(r'\b(details|businessRules|entitySchemaName)\s*:', code):
        return "Page"
    if re.search(r'\bdiff\s*:\s*(?:/\*\*[^*]*\*/\s*)?\[', code):
        return "Page"
    return "MixinOrModule"


def audit_source(raw: str, path_label: str, desc_parents: Optional[Dict[str, str]] = None) -> AuditItem:
    clean_raw = raw.lstrip("\ufeff")
    code = strip_comments(clean_raw)
    m_def = re.search(r'define\s*\(\s*["\']([^"\']+)["\']', code)
    schema_name = m_def.group(1) if m_def else Path(path_label).stem
    schema_type = classify_schema(code, schema_name, (desc_parents or {}).get(schema_name, ""))
    m_ent = re.search(r'entitySchemaName\s*:\s*["\']([^"\']+)["\']', code)
    entity = m_ent.group(1) if m_ent else "Unknown"

    diff_ops = count_section_keys(code, "diff", "[", "]")
    attrs_cnt = count_section_keys(code, "attributes")
    details_cnt = count_section_keys(code, "details")
    rules_cnt = count_section_keys(code, "businessRules") or count_section_keys(code, "rules")
    mixins_cnt = count_section_keys(code, "mixins")
    modules_cnt = count_section_keys(code, "modules")
    messages_cnt = count_section_keys(code, "messages")
    methods_cnt = count_section_keys(code, "methods")

    hits: Dict[str, int] = {}
    notes: List[str] = []
    score = 0
    if schema_type != "AlreadyFreedomUI":
        for key, pat, weight, note in LEGACY_PATTERNS:
            cnt = len(re.findall(pat, code))
            if cnt:
                hits[key] = cnt
                notes.append(f"[{key}: {cnt}x] {note}")
                score += min(cnt, 6) * weight
        if mixins_cnt:
            notes.append(f"[mixins: {mixins_cnt}x] Verify Classic mixins (e.g., editable grids) in Freedom UI.")
            score += min(mixins_cnt, 4) * 3
        if modules_cnt:
            notes.append(f"[modules: {modules_cnt}x] Embedded Classic modules may require custom Angular Elements.")
            score += min(modules_cnt, 4) * 4
        if messages_cnt:
            notes.append(f"[messages: {messages_cnt}x] Classic sandbox message contracts declared.")
            score += min(messages_cnt, 5) * 2

    if schema_type == "AlreadyFreedomUI":
        score_int, tier, hrs = 0, "Freedom UI (skip)", 0.0
    else:
        score += diff_ops * 0.6 + details_cnt * 2.5 + rules_cnt * 2.0 + methods_cnt * 2.0 + max(0, attrs_cnt - 3) * 0.8
        score_int = max(1, round(score))
        if (schema_type == "MixinOrModule" and score_int <= 10) or (score_int <= 5 and not methods_cnt and not details_cnt):
            tier, hrs = "Trivial", 1.5 + score_int * 0.15
        elif score_int <= 18:
            tier, hrs = "Simple", 7.0 + score_int * 0.35
        elif score_int <= 45:
            tier, hrs = "Medium", 14.0 + (score_int - 18) * 0.45
        elif score_int <= 85:
            tier, hrs = "Complex", 26.0 + (score_int - 45) * 0.55
        else:
            tier, hrs = "Heavy Legacy", 48.0 + (score_int - 85) * 0.45

    return AuditItem(
        file_path=path_label,
        schema_name=schema_name,
        schema_type=schema_type,
        entity_schema=entity,
        lines=len(clean_raw.splitlines()),
        diff_ops=diff_ops,
        attributes_count=attrs_cnt,
        details_count=details_cnt,
        business_rules_count=rules_cnt,
        mixins_count=mixins_cnt,
        modules_count=modules_cnt,
        messages_count=messages_cnt,
        methods_count=methods_cnt,
        legacy_hits=hits,
        notes=notes,
        clean_room_flags=scan_hygiene(clean_raw),
        complexity_score=score_int,
        tier=tier,
        est_manual_hours=round(hrs, 1),
    )


def collect(target: Path) -> Tuple[List[Tuple[str, str]], Dict[str, str], Dict[str, Dict[str, List[str]]], Dict[str, int]]:
    js_out: List[Tuple[str, str]] = []
    desc_parents: Dict[str, str] = {}
    pkg_hygiene: Dict[str, Dict[str, List[str]]] = {}
    cs_stats = {"cs_files": 0, "web_services": 0, "event_listeners": 0}

    def inspect(name: str, text: str) -> None:
        ext = Path(name).suffix.lower()
        if ext in TEXT_EXTENSIONS_FOR_HYGIENE:
            hits = scan_hygiene(text)
            if hits:
                pkg_hygiene[name] = hits
        if ext == ".cs":
            cs_stats["cs_files"] += 1
            if "ServiceContract" in text or "BaseService" in text:
                cs_stats["web_services"] += 1
            if "BaseEntityEventListener" in text:
                cs_stats["event_listeners"] += 1
        elif ext == ".json" and name.lower().endswith("descriptor.json"):
            try:
                d = json.loads(text.lstrip("\ufeff"))
                desc = d.get("Descriptor", d)
                sn = desc.get("Name", "")
                parent = (desc.get("Parent") or {}).get("Name", "")
                if sn and parent:
                    desc_parents[sn] = parent
            except Exception:
                pass
        elif ext == ".js" and "define(" in text:
            js_out.append((name, text))

    if target.is_file() and target.suffix.lower() == ".zip":
        with zipfile.ZipFile(target, "r") as zf:
            for name in sorted(zf.namelist()):
                if name.endswith("/") or name.startswith("__MACOSX/"):
                    continue
                if Path(name).suffix.lower() in TEXT_EXTENSIONS_FOR_HYGIENE:
                    inspect(name, zf.read(name).decode("utf-8-sig", errors="replace"))
    elif target.is_file():
        inspect(str(target), target.read_text(encoding="utf-8-sig", errors="replace"))
    elif target.is_dir():
        for p in sorted(target.rglob("*")):
            if p.is_file() and p.suffix.lower() in TEXT_EXTENSIONS_FOR_HYGIENE:
                inspect(str(p), p.read_text(encoding="utf-8-sig", errors="replace"))
    return js_out, desc_parents, pkg_hygiene, cs_stats


def to_markdown(
    items: List[AuditItem],
    src: str,
    pkg_hygiene: Dict[str, Dict[str, List[str]]],
    cs_stats: Dict[str, int],
) -> str:
    total_hrs = round(sum(i.est_manual_hours for i in items), 1)
    lines = [
        "# Creatio Classic -> Freedom UI 8.3 Audit Report (v2.0)",
        "",
        f"- **Source:** `{src}`",
        f"- **Schemas audited:** `{len(items)}`",
        f"- **C# backend files:** `{cs_stats['cs_files']}` (WebServices: `{cs_stats['web_services']}`, EntityEventListeners: `{cs_stats['event_listeners']}`)",
        f"- **Estimated manual refactoring effort:** `{total_hrs} hrs`",
        "",
        "| Schema | Type | Entity | Tier | Score | Diff Ops | Details | Rules | Methods | Manual hrs | Hygiene |",
        "| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for i in items:
        hyg = ", ".join(f"{k}({len(v)})" for k, v in i.clean_room_flags.items()) or "Clean"
        lines.append(
            f"| `{i.schema_name}` | `{i.schema_type}` | `{i.entity_schema}` | **{i.tier}** | {i.complexity_score} "
            f"| {i.diff_ops} | {i.details_count} | {i.business_rules_count} | {i.methods_count} "
            f"| {i.est_manual_hours} | {hyg} |"
        )

    lines.append("\n## Clean-Room Hygiene Warnings (ALL `.js/.cs/.json/.xml/.sql` files)")
    if not pkg_hygiene:
        lines.append("\nNo embedded emails, external URLs, IPv4 literals, or secret-like strings detected.")
    else:
        for fname, flags in sorted(pkg_hygiene.items()):
            lines.append(f"\n### `{fname}`")
            for k, vals in flags.items():
                lines.append(f"- **{k}:** " + ", ".join(f"`{v}`" for v in vals))

    lines.append("\n## Legacy Blockers Found")
    for i in items:
        lines.append(f"\n### `{i.schema_name}` ({i.schema_type} · {i.tier}, {i.lines} lines)")
        for n in i.notes or ["No critical legacy patterns detected."]:
            lines.append(f"- {n}")

    lines.extend([
        "",
        "---",
        "*Need these schemas migrated to clean Creatio 8.3 Freedom UI at a fixed price (no prod DB access needed)?*  ",
        f"*Free 24-hour fixed quote & $690 first-partner pilot -> {CTA_URL}*",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit legacy Creatio Classic UI packages before Freedom UI 8.3 migration (v2.0).")
    ap.add_argument("input", help="Path to a .js schema, folder, or anonymized metadata .zip package")
    ap.add_argument("-o", "--output", default="audit_report.md", help="Output markdown report path")
    ap.add_argument("--json", dest="json_out", help="Optional JSON output path")
    ap.add_argument("--fail-on-hygiene", action="store_true", help="Exit with code 2 if Clean-Room PII/secret warnings are found (useful in CI)")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"ERROR: Not found: {src}")
        return 1

    try:
        inputs, desc_parents, pkg_hygiene, cs_stats = collect(src)
    except zipfile.BadZipFile:
        print(f"ERROR: Invalid or corrupted .zip file: {src}")
        return 1

    if not inputs:
        print("No Creatio client schemas (containing 'define(') found.")
        return 1

    items = [audit_source(txt, label, desc_parents) for label, txt in inputs]
    md = to_markdown(items, src.name if src.is_file() else str(src), pkg_hygiene, cs_stats)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    if args.json_out:
        json_path = Path(args.json_out)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps({
            "source": src.name if src.is_file() else str(src),
            "cs_stats": cs_stats,
            "package_hygiene": pkg_hygiene,
            "schemas": [asdict(i) for i in items],
        }, indent=2), encoding="utf-8")

    print(f"OK: Audited {len(items)} schema(s). C# files: {cs_stats['cs_files']}. Est. manual effort: {round(sum(i.est_manual_hours for i in items), 1)} hrs")
    print(f"Report saved to: {out_path.resolve()}")
    if pkg_hygiene:
        print(f"WARNING: Clean-Room hygiene flags detected in {len(pkg_hygiene)} file(s).")
        if args.fail_on_hygiene:
            return 2
    print(f"Need fixed-price Freedom UI 8.3 migration? -> {CTA_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
