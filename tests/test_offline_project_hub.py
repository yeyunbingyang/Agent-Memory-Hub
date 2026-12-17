"""Tests for offline project hub specification, auditor, builder, workflows, and pilot."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
import uuid
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def make_non_c_tempdir(prefix: str = "hub-test-") -> Path:
    """Create a temporary workspace directory on the non-C repository drive."""
    base = REPO_ROOT / "runtime" / "test-tmp"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{prefix}{uuid.uuid4().hex[:10]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class OfflineProjectHubT1AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_non_c_tempdir("t1-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_minimal_valid_project(self, root: Path) -> None:
        write_text(root / "README.md", "# Demo Project\n\nSee [PRD](docs/PRD.md).\n")
        write_text(root / "AGENTS.md", "# Agent Rules\n\nRead `docs/GLOSSARY.md`.\n")
        write_text(root / "docs" / "PRD.md", "# PRD\n\nGoal and scope.\n")
        write_text(
            root / "docs" / "BUILD_LOG.md",
            "# Build Log\n\n## 2026-12-16 · Init\n- Setup project skeleton\n- Added manifest\n",
        )
        manifest = {
            "schemaVersion": "1.0",
            "project": {"id": "demo", "name": "Demo", "summary": "Demo project", "version": "1.0"},
            "output": {"htmlPath": "docs/project-hub.html", "inlineLimitKb": 512},
            "sections": {
                "overview": "README.md",
                "prd": "docs/PRD.md",
                "buildLog": "docs/BUILD_LOG.md",
                "design": "docs/design.md",
                "techRoadmap": "docs/TECH_ROADMAP.md",
                "glossary": "docs/GLOSSARY.md",
                "architecture": ["docs/ARCHITECTURE.md", "docs/SCHEMA_API.md"],
                "operations": ["docs/TESTING.md", "docs/RUNBOOK.md", "docs/GIT_WORKFLOW.md"],
                "agents": "AGENTS.md",
            },
            "workflows": [],
            "prototypes": [],
            "skills": [],
            "extra": {"scanDir": "docs/extra", "overrides": []},
            "audit": {
                "ignoreGlobs": [".git/**", ".venv/**", "node_modules/**", "dist/**", "runtime/**"],
                "checkBrokenLinks": True,
            },
            "git": {"enabled": False, "workflowDoc": "docs/GIT_WORKFLOW.md"},
        }
        write_text(root / "docs" / "project-hub.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    def test_missing_required_skeleton_reports_error_and_nonzero_exit(self):
        from project_hub.auditor import audit_project

        write_text(self.tmp / "README.md", "# Only Readme\n")
        write_text(self.tmp / "AGENTS.md", "# Agents\n")
        write_text(self.tmp / "docs" / "PRD.md", "# PRD\n")

        report = audit_project(self.tmp)
        missing_paths = {item["path"] for item in report["missingRequired"]}
        self.assertIn("docs/BUILD_LOG.md", missing_paths)
        self.assertIn("docs/project-hub.json", missing_paths)
        self.assertGreaterEqual(report["summary"]["errorCount"], 2)

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "audit", "--root", str(self.tmp), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc.returncode, 0)
        cli_data = json.loads(proc.stdout)
        self.assertEqual({item["path"] for item in cli_data["missingRequired"]}, missing_paths)

    def test_valid_skeleton_passes_audit_and_excludes_ignored_and_output_html(self):
        from project_hub.auditor import audit_project

        self._create_minimal_valid_project(self.tmp)
        write_text(self.tmp / "docs" / "project-hub.html", "<html>self output</html>")
        write_text(self.tmp / ".venv" / "ignored.md", "# ignored\n")
        write_text(self.tmp / "docs" / "UNINDEXED_NOTE.md", "# orphan\n")

        report = audit_project(self.tmp)
        self.assertEqual(report["missingRequired"], [])
        self.assertEqual(report["summary"]["errorCount"], 0)
        orphan_paths = {item["path"] for item in report["orphanFiles"]}
        self.assertIn("docs/UNINDEXED_NOTE.md", orphan_paths)
        self.assertNotIn("docs/project-hub.html", orphan_paths)
        self.assertNotIn(".venv/ignored.md", orphan_paths)

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "audit", "--root", str(self.tmp), "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0)

    def test_broken_relative_links_report_file_line_and_target_without_false_positives(self):
        from project_hub.auditor import audit_project

        self._create_minimal_valid_project(self.tmp)
        write_text(
            self.tmp / "docs" / "PRD.md",
            "\n".join(
                [
                    "# PRD",
                    "External: [Site](https://example.com) and [Mail](mailto:a@b.com)",
                    "Anchor: [Local](#prd)",
                    "Valid: [Readme](../README.md)",
                    "Broken link: [Old](../web/src/App.vue)",
                    "Broken img: ![Missing](images/missing.png)",
                ]
            )
            + "\n",
        )

        report = audit_project(self.tmp)
        broken = report["brokenLinks"]
        targets = {(item["source"], item["line"], item["target"]) for item in broken}
        self.assertIn(("docs/PRD.md", 5, "../web/src/App.vue"), targets)
        self.assertIn(("docs/PRD.md", 6, "images/missing.png"), targets)
        self.assertEqual(len(broken), 2)

    def test_extra_dir_scan_and_manifest_override(self):
        from project_hub.auditor import audit_project

        self._create_minimal_valid_project(self.tmp)
        write_text(self.tmp / "docs" / "extra" / "notes.md", "# Extra Notes\n")
        write_text(self.tmp / "docs" / "SPECIAL_AUDIT.md", "# Special Audit\n")

        manifest_path = self.tmp / "docs" / "project-hub.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["extra"]["overrides"] = [
            {
                "path": "docs/SPECIAL_AUDIT.md",
                "title": "专项审计报告",
                "group": "专项审查",
                "order": 5,
            }
        ]
        write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2))

        report = audit_project(self.tmp)
        extra_map = {item["path"]: item for item in report["extraFiles"]}
        self.assertIn("docs/extra/notes.md", extra_map)
        self.assertIn("docs/SPECIAL_AUDIT.md", extra_map)
        self.assertEqual(extra_map["docs/SPECIAL_AUDIT.md"]["title"], "专项审计报告")
        self.assertEqual(extra_map["docs/SPECIAL_AUDIT.md"]["group"], "专项审查")
        self.assertEqual(extra_map["docs/SPECIAL_AUDIT.md"]["order"], 5)
        orphan_paths = {item["path"] for item in report["orphanFiles"]}
        self.assertNotIn("docs/SPECIAL_AUDIT.md", orphan_paths)

    def test_structured_markdown_parsers_and_graceful_fallback(self):
        from project_hub.parsers import parse_build_log, parse_glossary, parse_tech_roadmap

        glossary_md = (
            "# Glossary\n\n"
            "## 核心架构\n"
            "| 术语 | 英文/别名 | 定义 | 关联模块 |\n"
            "| --- | --- | --- | --- |\n"
            "| 离线项目中枢 | Offline Project Hub | 单文件 HTML 入口 | docs/project-hub.html |\n"
        )
        g = parse_glossary(glossary_md)
        self.assertFalse(g["fallback"])
        self.assertEqual(len(g["entries"]), 1)
        self.assertEqual(g["entries"][0]["term"], "离线项目中枢")
        self.assertEqual(g["entries"][0]["category"], "核心架构")

        g_bad = parse_glossary("# Glossary\nJust plain freeform text without headings or tables.\n")
        self.assertTrue(g_bad["fallback"])
        self.assertEqual(g_bad["entries"], [])

        log_md = "# Build Log\n\n## 2026-12-16 · Phase 1\n- Clarified scope\n- Added PRD\n"
        bl = parse_build_log(log_md)
        self.assertFalse(bl["fallback"])
        self.assertEqual(bl["entries"][0]["date"], "2026-12-16")
        self.assertEqual(len(bl["entries"][0]["items"]), 2)

        bl_bad = parse_build_log("Random unstructured log text.\n")
        self.assertTrue(bl_bad["fallback"])

        road_md = (
            "# Tech Roadmap\n\n"
            "## 技术栈与工具链\n"
            "| 层级 | 技术/工具 | 用途 | 状态 |\n"
            "| --- | --- | --- | --- |\n"
            "| CLI | Python 3.11 | 扫描与打包 | 已启用 |\n\n"
            "## 演进路线\n"
            "### 已完成\n"
            "- 离线规范定义\n"
        )
        rm = parse_tech_roadmap(road_md)
        self.assertFalse(rm["fallback"])
        self.assertEqual(len(rm["stack"]), 1)
        self.assertEqual(rm["stack"][0]["tech"], "Python 3.11")
        self.assertEqual(len(rm["milestones"]), 1)

        rm_bad = parse_tech_roadmap("Plain roadmap note without expected sections.\n")
        self.assertTrue(rm_bad["fallback"])


class OfflineProjectHubT2BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = make_non_c_tempdir("t2-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_rich_project(self, root: Path) -> None:
        write_text(root / "README.md", "# Rich Demo\n\nOverview with <script>alert(1)</script> safety check.\n")
        write_text(root / "AGENTS.md", "# Agent Rules\n\nFollow project-hub.json.\n")
        write_text(root / "docs" / "PRD.md", "# PRD\n\nCore product requirements.\n")
        write_text(root / "docs" / "BUILD_LOG.md", "# Build Log\n\n## 2026-12-16 · Init\n- Built prototype\n")
        write_text(root / "docs" / "design.md", "# Design\n\n## 风格\n浅色简洁\n## 交互\n双栏导航\n")
        write_text(
            root / "docs" / "GLOSSARY.md",
            "# Glossary\n\n## 核心\n| 术语 | 英文 | 定义 | 模块 |\n| --- | --- | --- | --- |\n| 泳道画布 | Swimlane Canvas | 流程图画布 | workflows |\n",
        )
        write_text(root / "docs" / "prototypes" / "small-style.html", "<!doctype html><html><body><h1>Style</h1></body></html>")
        write_text(root / "docs" / "prototypes" / "huge-proto.html", "<!doctype html><html><body>" + ("x" * 20000) + "</body></html>")
        wf = {
            "schema_version": 1,
            "name": "Demo Flow",
            "description": "Swimlane test",
            "status": "verified",
            "origin": "ai",
            "steps": [{"title": "Step 1", "note": "Run git status", "references": []}],
            "graph": {
                "nodes": [
                    {"id": "lane-1", "type": "lane", "label": "工作区", "x": 20, "y": 20, "data": {"tag": "L1", "label": "工作区", "tone": "p1", "width": 800, "height": 180}},
                    {"id": "s1", "type": "step", "label": "检查状态", "x": 200, "y": 60, "data": {"label": "检查状态", "note": "执行 git status -sb"}},
                ],
                "edges": [],
            },
        }
        write_text(root / "data" / "workflows" / "demo" / "workflow.json", json.dumps(wf, ensure_ascii=False))
        manifest = {
            "schemaVersion": "1.0",
            "project": {"id": "rich-demo", "name": "Rich Demo", "summary": "Offline Hub Test", "version": "1.0"},
            "output": {"htmlPath": "docs/project-hub.html", "inlineLimitKb": 4},
            "sections": {
                "overview": "README.md",
                "prd": "docs/PRD.md",
                "buildLog": "docs/BUILD_LOG.md",
                "design": "docs/design.md",
                "glossary": "docs/GLOSSARY.md",
                "agents": "AGENTS.md",
            },
            "workflows": [{"path": "data/workflows/demo/workflow.json", "title": "演示泳道流程", "group": "工程协作"}],
            "prototypes": [
                {"path": "docs/prototypes/small-style.html", "title": "风格样张", "role": "style-specimen", "tags": ["风格"]},
                {"path": "docs/prototypes/huge-proto.html", "title": "超大原型", "role": "prototype-archive", "tags": ["历史"]},
            ],
            "skills": [{"name": "no-prose", "library": "backnotprop/pstack", "purpose": "规则机检化"}],
            "extra": {"scanDir": "docs/extra", "overrides": []},
            "audit": {"ignoreGlobs": [".git/**", ".venv/**", "node_modules/**"], "checkBrokenLinks": True},
        }
        write_text(root / "docs" / "project-hub.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    def test_build_generates_self_contained_zero_cdn_html_with_snapshot_and_webkitdirectory(self):
        from project_hub.builder import build_project_hub

        self._create_rich_project(self.tmp)
        result = build_project_hub(self.tmp)
        out_path = Path(result["outputPath"])
        self.assertTrue(out_path.is_file())

        html = out_path.read_text(encoding="utf-8")
        self.assertIn('<script type="application/json" id="hub-snapshot">', html)
        self.assertIn("webkitdirectory", html)
        self.assertNotIn("https://cdn.", html)
        self.assertNotIn("http://cdn.", html)
        self.assertIn("sandbox=", html)
        # Ensure raw script tag inside markdown payload cannot break out of JSON script block
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_build_enforces_inline_size_limit_and_includes_workflows_and_triad(self):
        from project_hub.builder import build_project_hub

        self._create_rich_project(self.tmp)
        result = build_project_hub(self.tmp)
        snapshot = result["snapshot"]

        proto_map = {p["path"]: p for p in snapshot["prototypes"]}
        self.assertFalse(proto_map["docs/prototypes/small-style.html"]["externalOnly"])
        self.assertTrue(proto_map["docs/prototypes/small-style.html"]["inlineHtml"])
        self.assertTrue(proto_map["docs/prototypes/huge-proto.html"]["externalOnly"])
        self.assertEqual(proto_map["docs/prototypes/huge-proto.html"]["inlineHtml"], "")

        self.assertEqual(len(snapshot["workflows"]), 1)
        self.assertEqual(snapshot["workflows"][0]["title"], "演示泳道流程")
        self.assertTrue(snapshot["workflows"][0]["parsed"]["valid"])

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "build", "--root", str(self.tmp)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("project-hub.html", proc.stdout)


class OfflineProjectHubT3GitWorkflowTests(unittest.TestCase):
    def test_git_workflow_json_validates_against_backend_schema_and_api(self):
        from fastapi.testclient import TestClient

        from amh.app import create_app
        from amh.workbench import WorkflowDefinition

        wf_path = REPO_ROOT / "data" / "workflows" / "git-workflow" / "workflow.json"
        self.assertTrue(wf_path.is_file(), f"Missing {wf_path}")
        definition = WorkflowDefinition.model_validate_json(wf_path.read_text(encoding="utf-8"))
        self.assertEqual(len(definition.steps), 12)
        self.assertIsNotNone(definition.graph)
        lanes = [n for n in definition.graph.nodes if n.type == "lane"]
        steps = [n for n in definition.graph.nodes if n.type != "lane"]
        self.assertEqual(len(lanes), 4)
        self.assertEqual(len(steps), 12)
        for node in steps:
            self.assertTrue((node.data.get("note") or "").strip(), f"Empty note on {node.id}")

        doc_path = REPO_ROOT / "docs" / "GIT_WORKFLOW.md"
        self.assertTrue(doc_path.is_file(), f"Missing {doc_path}")
        doc_text = doc_path.read_text(encoding="utf-8")
        self.assertIn("rebase-autostash", doc_text)
        self.assertIn("ai/", doc_text)

        ws = make_non_c_tempdir("t3-ws-")
        try:
            (ws / "data" / "workflows" / "git-workflow").mkdir(parents=True, exist_ok=True)
            shutil.copy2(wf_path, ws / "data" / "workflows" / "git-workflow" / "workflow.json")
            (ws / "data" / "registry").mkdir(parents=True, exist_ok=True)
            (ws / "runtime").mkdir(parents=True, exist_ok=True)
            app = create_app(workspace=ws, home=ws)
            with TestClient(app, base_url="http://127.0.0.1") as client:
                resp = client.get("/api/workflows")
                self.assertEqual(resp.status_code, 200)
                ids = {item["id"] for item in resp.json()}
                self.assertIn("git-workflow", ids)
        finally:
            shutil.rmtree(ws, ignore_errors=True)


class OfflineProjectHubT4SkillTests(unittest.TestCase):
    def test_offline_project_hub_skill_exists_and_contains_required_contracts(self):
        skill_path = REPO_ROOT / "data" / "skills" / "project-hub-offline" / "SKILL.md"
        self.assertTrue(skill_path.is_file(), f"Missing {skill_path}")
        text = skill_path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("name: project-hub-offline", text)
        self.assertIn("description:", text)
        for token in (
            "README.md",
            "AGENTS.md",
            "docs/PRD.md",
            "docs/BUILD_LOG.md",
            "docs/project-hub.json",
            "docs/extra/",
            "style-specimen",
            "prototype-active",
            "prototype-archive",
            "project_hub_cli.py",
            "project-architecture-standards",
        ):
            self.assertIn(token, text, f"Skill missing required contract token: {token}")
        self.assertIn("clean --root", text)
        self.assertIn("--apply", text)
        self.assertIn("assets/theme-tokens.css", text)

        assets_dir = REPO_ROOT / "data" / "skills" / "project-hub-offline" / "assets"
        self.assertTrue((assets_dir / "theme-tokens.css").is_file())
        self.assertTrue((assets_dir / "DESIGN.md").is_file())
        self.assertTrue((assets_dir / "index.html").is_file())
        self.assertFalse((assets_dir / "preview.html").exists())
        self.assertIn("assets/DESIGN.md", text)
        self.assertIn("assets/index.html", text)
        preview_html = (assets_dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("https://cdn.", preview_html)
        for token in ("首页", "HTML 参数化说明", "HTML 化 MD", "相关实例", "复制 DESIGN.md", "1. README.md", "6. 专业术语库", 'data-theme="night"'):
            self.assertIn(token, preview_html)
        src_dir = REPO_ROOT / "app" / "frontend" / "src"
        for fname in ("ProjectHub.vue", "ProjectHubSwimlane.vue", "projectHub.module.css", "projectMarkdown.js"):
            frozen = assets_dir / fname
            self.assertTrue(frozen.is_file(), f"Missing frozen frontend asset: {fname}")
            self.assertEqual(
                frozen.read_text(encoding="utf-8"),
                (src_dir / fname).read_text(encoding="utf-8"),
                f"Frozen Skill asset {fname} drifted from app/frontend/src/{fname}",
            )

    def test_clean_command_dry_run_archive_and_delete_modes(self):
        from project_hub.cleaner import clean_orphans

        tmp = make_non_c_tempdir("t4-clean-")
        try:
            write_text(tmp / "README.md", "# Demo\n")
            write_text(tmp / "AGENTS.md", "# Agents\n")
            write_text(tmp / "docs" / "PRD.md", "# PRD\n")
            write_text(tmp / "docs" / "BUILD_LOG.md", "# Log\n\n## 2026-12-16 · Init\n- ok\n")
            write_text(tmp / "docs" / "ORPHAN_A.md", "# orphan A\n")
            write_text(tmp / "docs" / "ORPHAN_B.md", "# orphan B\n")
            manifest = {
                "schemaVersion": "1.0",
                "project": {"id": "demo", "name": "Demo"},
                "sections": {
                    "overview": "README.md",
                    "agents": "AGENTS.md",
                    "prd": "docs/PRD.md",
                    "buildLog": "docs/BUILD_LOG.md",
                },
                "extra": {"scanDir": "docs/extra", "overrides": []},
            }
            write_text(tmp / "docs" / "project-hub.json", json.dumps(manifest, ensure_ascii=False, indent=2))

            # 1. Default dry-run: lists orphans without modifying disk
            dry = clean_orphans(tmp, apply=False, mode="archive")
            self.assertTrue(dry["dryRun"])
            self.assertEqual(len(dry["actions"]), 2)
            self.assertTrue((tmp / "docs" / "ORPHAN_A.md").is_file())

            # 2. Apply archive: moves orphans into docs/extra/archived/
            arch = clean_orphans(tmp, apply=True, mode="archive")
            self.assertFalse(arch["dryRun"])
            self.assertFalse((tmp / "docs" / "ORPHAN_A.md").is_file())
            self.assertTrue((tmp / "docs" / "extra" / "archived" / "ORPHAN_A.md").is_file())

            # 3. CLI dry-run + apply delete on a new orphan
            write_text(tmp / "docs" / "ORPHAN_C.md", "# orphan C\n")
            p_dry = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "clean", "--root", str(tmp), "--delete", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p_dry.returncode, 0)
            self.assertTrue((tmp / "docs" / "ORPHAN_C.md").is_file())

            p_del = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "clean", "--root", str(tmp), "--delete", "--apply", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p_del.returncode, 0)
            self.assertFalse((tmp / "docs" / "ORPHAN_C.md").is_file())
            # Required skeleton files are never touched
            self.assertTrue((tmp / "docs" / "PRD.md").is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class OfflineProjectHubT5PilotAndPortabilityTests(unittest.TestCase):
    def test_pilot_agent_memory_hub_audit_and_build(self):
        from project_hub.auditor import audit_project
        from project_hub.builder import build_project_hub

        report = audit_project(REPO_ROOT)
        self.assertTrue(report["summary"]["passed"], f"Pilot audit failed: {report['missingRequired']}")
        self.assertEqual(report["missingRequired"], [])
        self.assertEqual(report["summary"]["requiredPresent"], 5)
        # Verify real-world historical drift is honestly surfaced
        self.assertGreater(report["summary"]["brokenLinkCount"], 0)
        self.assertGreaterEqual(report["summary"]["glossaryTermCount"], 11)

        res = build_project_hub(REPO_ROOT)
        out_path = Path(res["outputPath"])
        self.assertTrue(out_path.is_file())
        snap = res["snapshot"]
        wf_titles = {w["title"] for w in snap["workflows"]}
        self.assertTrue(any("Git" in t for t in wf_titles))
        self.assertGreaterEqual(len(snap["workflows"]), 2)
        self.assertGreaterEqual(len(snap["prototypes"]), 1)

    def test_cross_project_portability_minimal_3_file_repo(self):
        tmp = make_non_c_tempdir("t5-portable-")
        try:
            write_text(tmp / "README.md", "# Tiny Tool\n")
            write_text(tmp / "AGENTS.md", "# Agents\n")
            write_text(tmp / "docs" / "PRD.md", "# PRD\n")

            p_audit = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "audit", "--root", str(tmp), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(p_audit.returncode, 0)
            data = json.loads(p_audit.stdout)
            self.assertEqual(len(data["missingRequired"]), 2)

            p_build = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "project_hub_cli.py"), "build", "--root", str(tmp)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p_build.returncode, 0)
            self.assertTrue((tmp / "docs" / "project-hub.html").is_file())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_security_guardrails_path_traversal_and_unsafe_links_and_corrupt_edges(self):
        from project_hub.builder import build_project_hub
        from project_hub.manifest import resolve_in_root
        from project_hub.parsers import parse_workflow_json

        tmp = make_non_c_tempdir("t5-sec-")
        try:
            self.assertIsNone(resolve_in_root(tmp, "../outside.md"))
            self.assertIsNone(resolve_in_root(tmp, r"C:\Windows\win.ini"))
            self.assertIsNotNone(resolve_in_root(tmp, "docs/PRD.md"))

            with self.assertRaises(ValueError):
                build_project_hub(tmp, out_path="../escape.html")

            parsed = parse_workflow_json(json.dumps({"steps": [{"title": "s1"}], "graph": {"nodes": [], "edges": 123}}))
            self.assertTrue(parsed["valid"])
            self.assertEqual(parsed["stats"]["edgeCount"], 0)

            write_text(tmp / "README.md", "# Sec\n")
            res = build_project_hub(tmp)
            html = Path(res["outputPath"]).read_text(encoding="utf-8")
            self.assertIn("function safeUrl(", html)
            self.assertIn("已拦截不安全链接", html)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
