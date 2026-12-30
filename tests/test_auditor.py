import ast
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "creatio_classic_audit.py"
sys.path.insert(0, str(ROOT))
import creatio_classic_audit as audit  # noqa: E402


class TestCreatioClassicAudit(unittest.TestCase):
    def test_zero_network_imports_ast(self):
        tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
        forbidden = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ftplib", "smtplib"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], forbidden)
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn(node.module.split(".")[0], forbidden)

    def test_sample_order_page_score_and_tier(self):
        sample = (ROOT / "examples" / "UsrOrderPageV2.js").read_text(encoding="utf-8")
        item = audit.audit_source(sample, "UsrOrderPageV2.js")
        self.assertEqual(item.schema_type, "Page")
        self.assertEqual(item.tier, "Medium")
        self.assertEqual(item.complexity_score, 38)
        self.assertEqual(item.est_manual_hours, 23.0)
        self.assertEqual(item.clean_room_flags, {})

    def test_skip_already_freedom_ui(self):
        code = 'define("UsrModern", ["@creatio-devkit/common"], function(sdk) { return { viewConfigDiff: [] }; });'
        item = audit.audit_source(code, "UsrModern.js")
        self.assertEqual(item.schema_type, "AlreadyFreedomUI")
        self.assertEqual(item.tier, "Freedom UI (skip)")
        self.assertEqual(item.est_manual_hours, 0.0)

    def test_trivial_module(self):
        code = 'define("UsrConst", [], function() { return { OK: 1 }; });'
        item = audit.audit_source(code, "UsrConst.js")
        self.assertEqual(item.schema_type, "MixinOrModule")
        self.assertEqual(item.tier, "Trivial")

    def test_zip_full_hygiene_redaction_and_fail_flag(self):
        with tempfile.TemporaryDirectory() as td:
            zp = Path(td) / "pkg.zip"
            md_out = Path(td) / "nested" / "report.md"
            js_out = Path(td) / "nested" / "report.json"
            with zipfile.ZipFile(zp, "w") as zf:
                zf.writestr(
                    "Schemas/UsrOrderPageV2/descriptor.json",
                    json.dumps({"Descriptor": {"Name": "UsrOrderPageV2", "Parent": {"Name": "BasePageV2"}}}),
                )
                zf.writestr(
                    "Schemas/UsrOrderPageV2/UsrOrderPageV2.js",
                    'define("UsrOrderPageV2", [], function() { return { entitySchemaName: "Order", mixins: { A: "x" }, diff: [] }; });',
                )
                zf.writestr(
                    "Schemas/UsrSvc/UsrSvc.cs",
                    'public class UsrSvc : BaseService { private const string ApiPassword = "TopSecretValue99"; }',
                )
                zf.writestr(
                    "Data/SysSettingsValue/data.json",
                    '{"Email":"admin@corp.internal","Url":"https://internal.local/api","Ip":"10.0.0.1"}',
                )

            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(zp), "-o", str(md_out), "--json", str(js_out), "--fail-on-hygiene"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            md_text = md_out.read_text(encoding="utf-8")
            js_text = js_out.read_text(encoding="utf-8")
            self.assertIn("ApiPassword=<redacted>", md_text)
            self.assertIn("admin@corp.internal", md_text)
            self.assertNotIn("TopSecretValue99", md_text)
            self.assertNotIn("TopSecretValue99", js_text)
            data = json.loads(js_text)
            self.assertEqual(data["cs_stats"]["cs_files"], 1)
            self.assertEqual(data["schemas"][0]["schema_type"], "Page")


if __name__ == "__main__":
    unittest.main()
