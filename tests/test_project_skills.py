"""验证项目 Skills 的作用域、自动登记及目录边界。"""

import os
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class ProjectSkillsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = self.root / "hub"
        registry = self.workspace / "registry"
        registry.mkdir(parents=True)
        (registry / "skills.yaml").write_text("version: 1\nskills: []\n", encoding="utf-8")
        self.client = TestClient(create_app(self.workspace, self.root / "home"), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.api = "/api/project-skills"

    def manifest(self, project, source, name="review"):
        file = self.root / project / source / name / "SKILL.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"---\nname: {name}\ndescription: 项目示例\n---\n", encoding="utf-8")
        return file

    def bind(self, project):
        result = self.client.put(f"{self.api}/{project}/binding", json={
            "label": project, "path": str(self.root / project),
        })
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def scan(self, project):
        result = self.client.post(f"{self.api}/{project}/scan")
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_project_scope_and_unregister(self):
        manifest = self.manifest("alpha", ".agents/skills")
        self.manifest("beta", ".workbuddy/skills")
        self.assertEqual(self.bind("alpha")["added"], 1)
        self.assertEqual(self.bind("beta")["added"], 1)
        self.assertEqual(self.client.get("/api/skills").json(), [])
        url = f"{self.api}/alpha/skills/review"
        self.assertFalse(self.client.patch(url, json={"enabled": False}).json()["enabled"])
        self.assertFalse(self.scan("alpha")["skills"][0]["enabled"])
        self.assertTrue(self.scan("beta")["skills"][0]["enabled"])
        self.assertEqual(self.client.delete(url).status_code, 204)
        candidate = self.scan("alpha")["candidates"][0]
        self.assertEqual(self.scan("alpha")["skills"], [])
        self.assertTrue(manifest.is_file())
        self.assertNotIn(str(self.root), (self.workspace / "registry" / "projects.yaml").read_text(encoding="utf-8"))
        selection = {key: candidate[key] for key in ("source_id", "directory", "fingerprint")}
        self.assertEqual(self.client.post(f"{self.api}/alpha/register", json=selection).status_code, 201)
        self.assertEqual(self.scan("alpha")["skills"][0]["name"], "review")

    def test_conflict_stale_selection_and_startup_scan(self):
        file = self.manifest("alpha", ".codex/skills")
        self.manifest("alpha", ".claude/skills")
        result = self.bind("alpha")
        self.assertEqual([row["status"] for row in result["candidates"]], ["conflict", "conflict"])
        candidate = result["candidates"][0]
        selection = {key: candidate[key] for key in ("source_id", "directory", "fingerprint")}
        file.write_text(file.read_text(encoding="utf-8") + "正文已变化", encoding="utf-8")
        self.assertEqual(self.client.post(f"{self.api}/alpha/register", json=selection).status_code, 409)
        self.manifest("alpha", "skills", "checklist")
        with TestClient(create_app(self.workspace, self.root / "home"), base_url="http://127.0.0.1") as client:
            deadline = time.monotonic() + 5
            while client.get("/api/discovery/status").json()["finished_at"] is None and time.monotonic() < deadline:
                time.sleep(0.02)
            registry = (self.workspace / "registry" / "projects.yaml").read_text(encoding="utf-8")
            self.assertIn("name: checklist", registry)

    def test_invalid_bindings_leave_registry_empty(self):
        paths = ["relative"]
        if os.name == "nt":
            paths.append(r"C:\Users\demo\project")
        for path in paths:
            result = self.client.put(f"{self.api}/alpha/binding", json={"label": "项目", "path": path})
            self.assertEqual(result.status_code, 422, result.text)
        self.assertEqual(self.client.get(self.api).json(), [])
