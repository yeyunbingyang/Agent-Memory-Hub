"""在隔离的 Hub 和客户端目录验证移除操作。"""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class RemovalTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.hub = self.home / "hub"
        registry = self.hub / "registry"
        registry.mkdir(parents=True)
        for key in ("skills", "projects"):
            (registry / (key + ".yaml")).write_text(f"version: 1\n{key}: []\n", encoding="utf-8")
        self.client = TestClient(create_app(self.hub, self.home), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.source = self.home / "sample"
        self.source.mkdir()
        self.original = self.source / "README.md"
        self.original.write_bytes(b"original")

    def tearDown(self):
        self.assertEqual(self.original.read_bytes(), b"original")

    def delete(self, url, expected=200, **kwargs):
        response = self.client.request("DELETE", "/api/" + url, **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def put(self, url, **body):
        response = self.client.put("/api/" + url, json=body)
        self.assertTrue(response.is_success, response.text)
        return response.json()

    def test_catalog_dependencies_and_discovery(self):
        path = "registry/assets/adapter/codex"
        versions = "registry/versions/adapter/codex"
        self.put(path, name="示例", adopt=True)
        result = self.client.post("/api/" + versions, json={"version": "1.0.0", "revision": 1})
        self.assertEqual(result.status_code, 201)
        self.put("registry/assets/core/demo", name="依赖方", requires=[{"id": "adapter/codex", "version": "1.0.0"}])
        self.delete(versions + "?revision=2&version=1.0.0", 409)
        self.delete(path + "?revision=2", 409)
        self.delete("registry/assets/core/demo?revision=1")
        self.delete(versions + "?revision=1&version=1.0.0", 409)
        self.assertEqual(self.delete(versions + "?revision=2&version=1.0.0")["versions"], [])
        self.delete(path + "?revision=2", 409)
        self.assertTrue(self.delete(path + "?revision=3")["discovered"])
        assets = {a["id"]: a for a in self.client.get("/api/registry").json()["assets"]}
        self.assertIsNone(assets["adapter/codex"]["revision"])
        self.assertNotIn("core/demo", assets)

    def test_workflow_only_archives_definition(self):
        flow = self.put("workflows/demo", revision=None, definition={"description": "说明", "schema_version": 1, "name": "验收", "steps": [
            {"title": "检查", "references": [{"kind": "tool", "id": "example"}]}]})
        directory = self.hub / "workflows/demo"
        (directory / "notes.md").write_bytes(b"notes")
        self.put("registry/assets/tool/example", name="占位")
        self.delete("registry/assets/tool/example?revision=1", 409)
        self.delete("workflows/demo?revision=old", 409)
        url = "workflows/demo?revision=" + flow["revision"]
        self.put("registry/assets/workflow/demo", name="流程", adopt=True)
        self.delete(url, 409)
        self.delete("registry/assets/workflow/demo?revision=1")
        previous = (directory / "workflow.json").read_bytes()
        self.assertEqual((self.hub / self.delete(url)["archive"]).read_bytes(), previous)
        self.assertEqual((directory / "notes.md").read_bytes(), b"notes")
        self.assertEqual(self.client.get("/api/workflows").json(), [])
        self.delete("registry/assets/tool/example?revision=1")

    def test_project_and_prompt_are_independent(self):
        project = "project-skills/demo"
        self.put(project + "/binding", label="示例", path=str(self.source))
        current = self.client.get("/api/project-skills").json()[0]
        prompt = "project-prompts/demo"
        empty = self.client.get("/api/" + prompt).json()
        saved = self.put(prompt, revision=empty["revision"], content="旧正文")
        self.delete(prompt + "?revision=" + empty["revision"], 409)
        removed = self.delete(prompt + "?revision=" + saved["revision"])
        self.assertEqual((self.hub / removed["archive"]).read_text(encoding="utf-8"), "旧正文")
        self.put(prompt, revision=removed["revision"], content="新正文")
        self.delete(project, 409, json={**current, "label": "过期"})
        self.put("registry/assets/core/demo", name="依赖方", requires=[{"id": "project/demo"}])
        self.delete(project, 409, json=current)
        self.delete("registry/assets/core/demo?revision=1")
        result = self.delete(project, json=current)
        self.assertTrue((self.hub / result["archive"]).is_file())
        self.assertEqual(self.client.get("/api/project-skills").json(), [])
        self.assertEqual((self.hub / "projects/demo/PROMPT.md").read_text(encoding="utf-8"), "新正文")

    def test_unbind_source_and_client_preserves_files(self):
        folder = "skill-sources/demo"
        body = {"label": "样例", "path": str(self.source)}
        self.put(folder, **body)
        self.delete(folder, 409, json={**body, "label": "过期"})
        self.delete(folder, json=body)
        self.assertFalse(any(row["id"] == "demo" for row in self.client.get("/api/skill-sources").json()))
        path = "asset-sync/bindings/codex"
        self.put(path, config=str(self.source))
        binding = self.client.get("/api/asset-sync").json()["bindings"]["codex"]
        self.delete(path, 409, json={})
        self.put("asset-sync/mcp/demo", config={"command": "demo"})
        self.put("asset-sync/mcp/codex/demo", enabled=True)
        self.delete(path, 409, json=binding)
        self.put("asset-sync/mcp/codex/demo", enabled=False)
        self.delete(path, json=binding)
        self.assertNotIn("codex", self.client.get("/api/asset-sync").json()["bindings"])
