"""Tests for live online /api/project-hub/* endpoints and security guardrails."""
from __future__ import annotations

import json
import os
import shutil
import time
import unittest
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


REPO_ROOT = Path(__file__).resolve().parents[1]


def make_non_c_workspace(prefix: str = "ph-api-") -> Path:
    base = REPO_ROOT / "runtime" / "test-tmp"
    base.mkdir(parents=True, exist_ok=True)
    ws = base / f"{prefix}{uuid.uuid4().hex[:10]}"
    ws.mkdir(parents=True, exist_ok=True)
    return ws


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class LiveProjectHubApiTests(unittest.TestCase):
    def setUp(self):
        self.ws = make_non_c_workspace()
        (self.ws / "data" / "registry").mkdir(parents=True, exist_ok=True)
        (self.ws / "runtime").mkdir(parents=True, exist_ok=True)
        write_text(self.ws / "README.md", "# Live Hub Demo\n\n![Logo](docs/logo.svg)\n")
        write_text(self.ws / "AGENTS.md", "# Agent Rules\n\nKeep docs structured.\n")
        write_text(self.ws / "docs" / "PRD.md", "# Main PRD\n\nMain scope.\n")
        write_text(self.ws / "docs" / "OFFLINE_PROJECT_HUB_PRD.md", "# Hub Spec\n\nSecondary PRD.\n")
        write_text(self.ws / "docs" / "BUILD_LOG.md", "# Build Log\n\n## 2026-12-16 · Init\n- Setup\n")
        write_text(self.ws / "docs" / "CHANGELOG.md", "# Changelog\n\n## 未发布\n- 新增在线项目中枢\n")
        write_text(
            self.ws / "docs" / "GLOSSARY.md",
            "# Glossary\n\n## 核心\n| 术语 | 英文 | 定义 | 模块 |\n| --- | --- | --- | --- |\n| 在线项目中枢 | Live Project Hub | 动态可视化中枢 | ProjectHub |\n",
        )
        write_text(
            self.ws / "docs" / "TECH_ROADMAP.md",
            "# Tech Roadmap\n\n## 技术栈与工具链\n| 层级 | 技术 | 用途 | 状态 |\n| --- | --- | --- | --- |\n| 前端 | Vue 3 | 界面 | 已启用 |\n",
        )
        write_text(self.ws / "docs" / "design.md", "# Design\n\nColors and states.\n")
        write_text(self.ws / "docs" / "logo.svg", '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"></svg>')
        proto_file = self.ws / "docs" / "prototypes" / "agent-memory-hub.html"
        write_text(proto_file, "<!doctype html><html><body>Proto</body></html>")
        old_ts = time.time() - 30
        os.utime(proto_file, (old_ts, old_ts))
        write_text(self.ws / "app" / "frontend" / "src" / "App.vue", "<template><div/></template>\n")
        write_text(self.ws / "runtime" / "secret.json", '{"token":"should-never-leak"}')
        write_text(self.ws / "app" / "backend" / "amh" / "secret.py", "SECRET = 1\n")

        wf = {
            "schema_version": 1,
            "name": "Git Flow",
            "description": "4-lane git flow",
            "status": "verified",
            "origin": "ai",
            "steps": [{"title": "Step 1", "note": "git status -sb", "references": []}],
            "graph": {
                "nodes": [
                    {"id": "lane-1", "type": "lane", "label": "工作区", "x": 20, "y": 20, "data": {"tag": "WORKSPACE", "label": "工作区", "tone": "p1", "width": 600, "height": 180}},
                    {"id": "git-1", "type": "step", "label": "1. 检查状态", "x": 80, "y": 70, "data": {"label": "1. 检查状态", "note": "git status -sb"}},
                ],
                "edges": [],
            },
        }
        write_text(self.ws / "data" / "workflows" / "git-workflow" / "workflow.json", json.dumps(wf, ensure_ascii=False))

        manifest = {
            "schemaVersion": "1.0",
            "project": {"id": "live-demo", "name": "Live Demo", "summary": "Live Hub Test", "version": "1.0"},
            "output": {"htmlPath": "docs/project-hub.html", "inlineLimitKb": 512},
            "sections": {
                "overview": "README.md",
                "prd": ["docs/PRD.md", "docs/OFFLINE_PROJECT_HUB_PRD.md"],
                "buildLog": "docs/BUILD_LOG.md",
                "design": "docs/design.md",
                "techRoadmap": "docs/TECH_ROADMAP.md",
                "glossary": "docs/GLOSSARY.md",
                "agents": "AGENTS.md",
            },
            "workflows": [{"path": "data/workflows/git-workflow/workflow.json", "title": "Git 泳道流程", "group": "工程协作"}],
            "prototypes": [
                {"path": "docs/prototypes/agent-memory-hub.html", "title": "完整原型副本", "role": "prototype-active", "tags": ["完整"]}
            ],
            "skills": [{"name": "no-prose", "library": "backnotprop/pstack", "purpose": "规则机检化"}],
            "extra": {"scanDir": "docs/extra", "overrides": [{"path": "docs/CHANGELOG.md", "title": "变更记录", "group": "演进"}]},
            "audit": {"ignoreGlobs": [".git/**", ".venv/**", "runtime/**"], "checkBrokenLinks": True},
        }
        write_text(self.ws / "docs" / "project-hub.json", json.dumps(manifest, ensure_ascii=False, indent=2))

    def tearDown(self):
        shutil.rmtree(self.ws, ignore_errors=True)

    def test_overview_returns_structured_data_stale_flag_and_workflows(self):
        app = create_app(workspace=self.ws, home=self.ws)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            r = client.get("/api/project-hub/overview")
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertEqual(data["audit"]["summary"]["requiredPresent"], 5)
            self.assertEqual(len(data["structured"]["glossary"]["entries"]), 1)
            self.assertEqual(len(data["workflows"]), 1)
            self.assertEqual(len(data["prototypes"]), 1)
            self.assertTrue(data["prototypes"][0]["updatedAt"])
            self.assertTrue(data["prototypes"][0]["stale"])
            self.assertEqual(len(data["declaredSkills"]), 1)

    def test_document_and_asset_endpoints_enforce_whitelist_and_block_traversal(self):
        app = create_app(workspace=self.ws, home=self.ws)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            ok_doc = client.get("/api/project-hub/document", params={"path": "docs/GLOSSARY.md"})
            self.assertEqual(ok_doc.status_code, 200)
            self.assertIn("在线项目中枢", ok_doc.json()["content"])

            for bad in (
                "../outside.md",
                "runtime/secret.json",
                "docs/../runtime/secret.json",
                "docs/../app/backend/amh/secret.py",
                "app/backend/amh/secret.py",
                r"C:\Windows\win.ini",
            ):
                r_doc = client.get("/api/project-hub/document", params={"path": bad})
                self.assertIn(r_doc.status_code, (400, 403), f"Expected reject for doc {bad}, got {r_doc.status_code}")

            ok_svg = client.get("/api/project-hub/asset", params={"path": "docs/logo.svg"})
            self.assertEqual(ok_svg.status_code, 200)
            self.assertIn("svg", ok_svg.headers.get("content-type", "").lower())

            ok_html = client.get("/api/project-hub/asset", params={"path": "docs/prototypes/agent-memory-hub.html"})
            self.assertEqual(ok_html.status_code, 200)
            self.assertIn("text/html", ok_html.headers.get("content-type", "").lower())

            for bad in ("../outside.png", "runtime/secret.json", "app/backend/amh/secret.py"):
                r_asset = client.get("/api/project-hub/asset", params={"path": bad})
                self.assertIn(r_asset.status_code, (400, 403), f"Expected reject for asset {bad}, got {r_asset.status_code}")

    def test_export_and_legacy_project_documents_remain_compatible(self):
        app = create_app(workspace=self.ws, home=self.ws)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            r_exp = client.post("/api/project-hub/export")
            self.assertEqual(r_exp.status_code, 200)
            body = r_exp.json()
            self.assertTrue((self.ws / "docs" / "project-hub.html").is_file())
            self.assertGreater(body["sizeBytes"], 1000)

            r_leg = client.get("/api/project-documents")
            self.assertEqual(r_leg.status_code, 200)
            r_readme = client.get("/api/project-documents/readme")
            self.assertEqual(r_readme.status_code, 200)
            self.assertIn("Live Hub Demo", r_readme.json()["markdown"])

    def test_module_import_does_not_require_scripts_on_sys_path(self):
        """Regression guard: importing amh.project_hub_api in isolated MCP stdio must not fail."""
        import importlib
        import sys

        saved_path = list(sys.path)
        saved_mod = sys.modules.pop("amh.project_hub_api", None)
        try:
            sys.path = [p for p in sys.path if Path(p).name.lower() != "scripts"]
            mod = importlib.import_module("amh.project_hub_api")
            self.assertTrue(hasattr(mod, "register_project_hub_routes"))
        finally:
            sys.path = saved_path
            if saved_mod is not None:
                sys.modules["amh.project_hub_api"] = saved_mod

    def test_schema_api_documents_project_hub_endpoints_and_frontend_dist_exists(self):
        schema_doc = (REPO_ROOT / "docs" / "SCHEMA_API.md").read_text(encoding="utf-8")
        for ep in (
            "/api/project-hub/overview",
            "/api/project-hub/document",
            "/api/project-hub/asset",
            "/api/project-hub/export",
        ):
            self.assertIn(ep, schema_doc, f"SCHEMA_API.md missing endpoint contract: {ep}")
        self.assertTrue((REPO_ROOT / "app" / "frontend" / "dist" / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()
