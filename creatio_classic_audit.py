#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
creatio-classic-audit (Open-Source Read-Only Auditor)
Zero-dependency Python 3 CLI for auditing legacy Creatio Classic UI (BasePageV2 / 7.x)
client schemas and packages BEFORE migrating to Creatio 8.3 Freedom UI.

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

LEGACY_PATTERNS: List[Tuple[str, str, int, str]] = [
    ("sandbox", r"\bsandbox\.(publish|subscribe|registerMessages)\b", 3,
     "Replace sandbox messaging with Freedom UI HandlerChainService / shared attributes."),
    ("esq", r"\bTerrasoft\.EntitySchemaQuery\b", 4,
     "Replace client ESQ with @creatio-devkit/common Model API or backend service."),
    ("service_helper", r"\bServiceHelper\.callService\b", 3,
     "Replace ServiceHelper with sdk.HttpClientService."),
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
     "Port to crt.SaveRecordRequest handler interceptor (return false without next.handle on error)."),
    ("custom_css", r"\bdomAttributes\b|\bless\b|\bwrapClass\b", 2,
     "Replace legacy CSS injection with Freedom UI grid layout / theme tokens."),
]

CLEAN_ROOM_PATTERNS: List[Tuple[str, str]] = [
    ("email", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    ("url_http", r"https?://(?!schemas\.|www\.w3\.org|academy\.creatio\.com|example\.com)[^\s\"']+"),
    ("api_key_like", r"(?i)\b(?:api[_-]?key|secret|token|password|bearer)\s*[:=]\s*[\"'][^\"']{6,}[\"']"),
    ("ipv4", r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
]


@dataclass
class AuditItem:
    file_path: str
    schema_name: str
    entity_schema: str
    lines: int
    diff_ops: int
    details_count: int
    business_rules_count: int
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
    # Approximate top-level key count at depth 1
    depth, q, esc, count = 0, None, False, 0
    buf = []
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
            buf.clear()
        else:
            buf.append(ch)
    return count


def audit_source(raw: str, path_label: str) -> AuditItem:
    code = strip_comments(raw)
    m_def = re.search(r'define\s*\(\s*["\']([^"\']+)["\']', code)
    schema_name = m_def.group(1) if m_def else Path(path_label).stem
    m_ent = re.search(r'entitySchemaName\s*:\s*["\']([^"\']+)["\']', code)
    entity = m_ent.group(1) if m_ent else "Unknown"

    diff_ops = count_section_keys(code, "diff", "[", "]")
    details_cnt = count_section_keys(code, "details")
    rules_cnt = count_section_keys(code, "businessRules")
    methods_cnt = count_section_keys(code, "methods")

    hits: Dict[str, int] = {}
    notes: List[str] = []
    score = 0
    for key, pat, weight, note in LEGACY_PATTERNS:
        cnt = len(re.findall(pat, code))
        if cnt:
            hits[key] = cnt
            notes.append(f"[{key}: {cnt}x] {note}")
            score += min(cnt, 6) * weight

    score += diff_ops * 0.6 + details_cnt * 2.5 + rules_cnt * 2.0 + methods_cnt * 2.0
    score_int = max(1, round(score))
    if score_int <= 18:
        tier, hrs = "Simple", 8.0 + score_int * 0.35
    elif score_int <= 45:
        tier, hrs = "Medium", 14.0 + (score_int - 18) * 0.45
    elif score_int <= 85:
        tier, hrs = "Complex", 26.0 + (score_int - 45) * 0.55
    else:
        tier, hrs = "Heavy Legacy", 48.0 + (score_int - 85) * 0.45

    flags: Dict[str, List[str]] = {}
    for key, pat in CLEAN_ROOM_PATTERNS:
        raw_hits = sorted(set(re.findall(pat, raw)))
        if raw_hits:
            if key == "api_key_like":
                # Never echo literal secrets into audit reports.
                redacted = []
                for h in raw_hits[:10]:
                    name = re.split(r"\s*[:=]\s*", h, maxsplit=1)[0]
                    redacted.append(f"{name}=<redacted>")
                flags[key] = sorted(set(redacted))
            else:
                flags[key] = raw_hits[:10]

    return AuditItem(
        file_path=path_label,
        schema_name=schema_name,
        entity_schema=entity,
        lines=len(raw.splitlines()),
        diff_ops=diff_ops,
        details_count=details_cnt,
        business_rules_count=rules_cnt,
        methods_count=methods_cnt,
        legacy_hits=hits,
        notes=notes,
        clean_room_flags=flags,
        complexity_score=score_int,
        tier=tier,
        est_manual_hours=round(hrs, 1),
    )


def collect(target: Path) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if target.is_file() and target.suffix.lower() == ".zip":
        with zipfile.ZipFile(target, "r") as zf:
            for name in sorted(zf.namelist()):
                if name.lower().endswith(".js") and not name.startswith("__MACOSX/"):
                    txt = zf.read(name).decode("utf-8-sig", errors="replace")
                    if "define(" in txt:
                        out.append((name, txt))
    elif target.is_file() and target.suffix.lower() == ".js":
        out.append((str(target), target.read_text(encoding="utf-8-sig", errors="replace")))
    elif target.is_dir():
        for p in sorted(target.rglob("*.js")):
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            if "define(" in txt:
                out.append((str(p), txt))
    return out


def to_markdown(items: List[AuditItem], src: str) -> str:
    total_hrs = round(sum(i.est_manual_hours for i in items), 1)
    lines = [
        "# Creatio Classic -> Freedom UI 8.3 Audit Report",
        "",
        f"- **Source:** `{src}`",
        f"- **Schemas audited:** `{len(items)}`",
        f"- **Estimated manual refactoring effort:** `{total_hrs} hrs`",
        "",
        "| Schema | Entity | Tier | Score | Diff Ops | Details | Rules | Methods | Manual hrs | Hygiene |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for i in items:
        hyg = ", ".join(f"{k}({len(v)})" for k, v in i.clean_room_flags.items()) or "Clean"
        lines.append(
            f"| `{i.schema_name}` | `{i.entity_schema}` | **{i.tier}** | {i.complexity_score} "
            f"| {i.diff_ops} | {i.details_count} | {i.business_rules_count} | {i.methods_count} "
            f"| {i.est_manual_hours} | {hyg} |"
        )

    lines.append("\n## Clean-Room Hygiene Warnings")
    has_hygiene = False
    for i in items:
        if i.clean_room_flags:
            has_hygiene = True
            lines.append(f"\n### `{i.schema_name}`")
            for k, vals in i.clean_room_flags.items():
                lines.append(f"- **{k}:** " + ", ".join(f"`{v}`" for v in vals))
    if not has_hygiene:
        lines.append("\nNo embedded emails, external URLs, IPv4 literals, or secret-like strings detected.")

    lines.append("\n## Legacy Blockers Found")
    for i in items:
        lines.append(f"\n### `{i.schema_name}` ({i.tier}, {i.lines} lines)")
        for n in i.notes or ["No critical legacy patterns detected."]:
            lines.append(f"- {n}")

    lines.extend([
        "",
        "---",
        f"*Need these schemas migrated to clean Creatio 8.3 Freedom UI at a fixed price (no prod DB access needed)?*  ",
        f"*Free 24-hour fixed quote & $900 single-card pilot -> {CTA_URL}*",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit legacy Creatio Classic UI schemas before Freedom UI 8.3 migration.")
    ap.add_argument("input", help="Path to a .js schema, folder, or anonymized metadata .zip package")
    ap.add_argument("-o", "--output", default="audit_report.md", help="Output markdown report path")
    ap.add_argument("--json", dest="json_out", help="Optional JSON output path")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"ERROR: Not found: {src}")
        return 1

    try:
        inputs = collect(src)
    except zipfile.BadZipFile:
        print(f"ERROR: Invalid or corrupted .zip file: {src}")
        return 1

    if not inputs:
        print("No Creatio client schemas (containing 'define(') found.")
        return 1

    items = [audit_source(txt, label) for label, txt in inputs]
    md = to_markdown(items, src.name if src.is_file() else str(src))
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(md, encoding="utf-8")
    if args.json_out:
        json_path = Path(args.json_out)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps([asdict(i) for i in items], indent=2), encoding="utf-8")

    print(f"OK: Audited {len(items)} schema(s). Est. manual effort: {round(sum(i.est_manual_hours for i in items), 1)} hrs")
    print(f"Report saved to: {out_path.resolve()}")
    print(f"Need fixed-price Freedom UI 8.3 migration? -> {CTA_URL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
