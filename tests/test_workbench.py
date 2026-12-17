"""验证七模块入口、项目文档范围和已登记资产索引。"""

import tempfile
import unittest
from pathlib import Path
from shutil import copyfile

from fastapi.testclient import TestClient

from amh.app import create_app


class WorkbenchTest(unittest.TestCase):
    def test_workflow_edit_and_concurrent_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            endpoint = "/api/workflows/review"
            definition = {"schema_version": 1, "name": "评审", "description": "",
                          "steps": [{"title": "检查", "references": [{"kind": "tool", "id": "docs"}]}]}
            body = {"revision": None, "definition": definition}
            with TestClient(create_app(workspace), base_url="http://127.0.0.1") as client:
                first = client.put(endpoint, json=body)
                self.assertEqual(first.status_code, 200, first.text)
                self.assertEqual(client.put(endpoint, json=body).status_code, 409)
                body["revision"] = first.json()["revision"]
                definition["steps"].append({"title": "交付"})
                self.assertEqual(client.put(endpoint, json=body).status_code, 200)
                self.assertEqual(client.put(endpoint, json=body).status_code, 409)
                path = workspace / "workflows/review/workflow.json"
                path.write_bytes(b'{"extension":true,' + path.read_bytes()[1:])
                original = path.read_bytes()
                body["revision"] = client.get("/api/workflows").json()[0]["revision"]
                self.assertEqual(client.put(endpoint, json=body).status_code, 409)
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(client.put("/api/workflows/con", json=body).status_code, 422)
                definition["steps"] = [{"title": "  "}]
                self.assertEqual(client.put(endpoint, json=body).status_code, 422)
                path.write_bytes(b"not-json")
                self.assertEqual(client.get("/api/workflows?include_errors=true").json(),
                                 {"items": [], "invalid": ["review"]})

    def test_routes_and_read_only_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            (workspace / "web/dist").mkdir(parents=True)
            (workspace / "web/dist/index.html").write_text("<main>Agent Hub</main>", encoding="utf-8")
            sample = workspace / "workflows/frontend-development/workflow.json"
            sample.parent.mkdir(parents=True)
            copyfile(Path(__file__).resolve().parents[1] / "app/frontend/src/prototypeWorkflow.json", sample)
            with TestClient(create_app(workspace), base_url="http://127.0.0.1") as client:
                for route in ("/", "/graph", "/registry", "/core", "/projects", "/skills", "/tools", "/workflows",
                              "/adapters", "/prompts", "/mcp", "/sync", "/project-hub?doc=design"):
                    with self.subTest(route=route):
                        self.assertIn("Agent Hub", client.get(route).text)
                workflow = client.get("/api/workflows").json()[0]
                self.assertEqual(workflow["id"], "frontend-development")
                self.assertEqual({item["kind"] for step in workflow["steps"] for item in step["references"]},
                                 {"skill", "tool"})
                adapters = {item["id"]: item for item in client.get("/api/adapters").json()}
                self.assertEqual(adapters["codex"]["mcp_files"], ["config.toml"])
                self.assertEqual(adapters["workbuddy"]["prompt_scope"], "workspace")

    def test_project_document_selection_rejects_outside_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            (workspace / "registry").mkdir()
            (workspace / "registry/projects.yaml").write_text("version: 1\nprojects:\n  - id: alpha\n", encoding="utf-8")
            (workspace / "projects/alpha/architecture").mkdir(parents=True)
            (workspace / "projects/alpha/architecture/design.md").write_text("# 设计", encoding="utf-8")
            (workspace / "projects/alpha/PROMPT.md").write_text("# 共用提示词", encoding="utf-8")
            with TestClient(create_app(workspace), base_url="http://127.0.0.1") as client:
                base = "/api/projects/alpha"
                self.assertEqual([record["id"] for record in client.get(base + "/documents").json()],
                                 ["architecture/design.md"])
                self.assertEqual(client.get(base + "/document", params={"name": "architecture/design.md"}).json(),
                                 {"markdown": "# 设计"})
                for name in ("../alpha/architecture/design.md", "PROMPT.md"):
                    self.assertEqual(client.get(base + "/document", params={"name": name}).status_code, 404)
                self.assertEqual(client.get("/api/projects/beta/documents").status_code, 404)
                index = client.get("/api/project-skills?include_skills=true").json()
                self.assertEqual(index, [{"id": "alpha", "label": "alpha", "path": None, "skills": []}])

    def test_workflow_metadata_extension_and_legacy_compatibility(self):
        import json

        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=root / "runtime") as folder:
            workspace = Path(folder)
            legacy_dir = workspace / "workflows" / "legacy-flow"
            legacy_dir.mkdir(parents=True)
            (legacy_dir / "workflow.json").write_text(json.dumps({
                "schema_version": 1, "name": "旧版流程", "description": "无扩展字段",
                "steps": [{"title": "第一步", "references": []}],
            }, ensure_ascii=False), encoding="utf-8")

            with TestClient(create_app(workspace, home=workspace / "home"), base_url="http://127.0.0.1") as client:
                listed = client.get("/api/workflows").json()
                legacy = next(item for item in listed if item["id"] == "legacy-flow")
                self.assertEqual(legacy["status"], "verified")
                self.assertEqual(legacy["origin"], "human")
                self.assertEqual(legacy["steps"][0]["note"], "")

                draft_def = {
                    "schema_version": 1, "name": "AI 草稿流程", "description": "待验证",
                    "status": "draft", "origin": "ai",
                    "steps": [{"title": "先审校", "note": "检查边界", "references": [{"kind": "skill", "id": "check"}]}],
                }
                created = client.put("/api/workflows/ai-draft", json={"revision": None, "definition": draft_def})
                self.assertEqual(created.status_code, 200, created.text)
                body = created.json()
                self.assertEqual(body["status"], "draft")
                self.assertEqual(body["origin"], "ai")
                self.assertEqual(body["steps"][0]["note"], "检查边界")

                team_plan = {
                    "schema_version": 1, "name": "构建-独立验收闭环", "description": "防自审盲区",
                    "pattern": "evaluator", "goal": "零回归交付", "guardrails": "禁止跳过实测",
                    "roles": [
                        {"id": "planner", "name": "规划官", "client": "agy", "permission": "orchestrate", "skills": ["architect"]},
                        {"id": "builder", "name": "执行器", "client": "codex", "permission": "write", "skills": ["tdd"]},
                    ],
                    "handoffs": [{"from_role": "planner", "to_role": "builder", "artifact": "实施计划", "gate": "接口确认"}],
                }
                saved_team = client.put("/api/multi-agent/team-demo", json={"revision": None, "plan": team_plan})
                self.assertEqual(saved_team.status_code, 200, saved_team.text)
                rev = saved_team.json()["revision"]
                self.assertEqual(len(client.get("/api/multi-agent").json()), 1)
                self.assertEqual(client.put("/api/multi-agent/team-demo", json={"revision": "stale", "plan": team_plan}).status_code, 409)
                self.assertEqual(client.delete(f"/api/multi-agent/team-demo?revision={rev}").status_code, 200)
                self.assertEqual(client.get("/api/multi-agent").json(), [])
