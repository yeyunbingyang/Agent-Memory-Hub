"""验证项目共用提示词的隔离、持久化和并发保护。"""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class ProjectPromptsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name) / "hub"
        registry = self.workspace / "registry"
        registry.mkdir(parents=True)
        (registry / "projects.yaml").write_text(
            "version: 1\nprojects:\n  - id: alpha\n  - id: beta\n", encoding="utf-8",
        )
        self.client = TestClient(create_app(self.workspace), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.url = "/api/project-prompts/alpha"

    def test_save_and_reload_markdown_in_project_scope(self):
        empty = self.client.get(self.url)
        self.assertEqual(empty.json()["content"], "")
        self.assertEqual(empty.headers["cache-control"], "no-store")
        content = "# 项目共用\n\n保留原始 Markdown 格式。  \n"
        result = self.client.put(self.url, json={"content": content, "revision": empty.json()["revision"]})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual((self.workspace / "projects/alpha/PROMPT.md").read_bytes(), content.encode("utf-8"))
        self.assertEqual(self.client.get("/api/project-prompts/beta").json()["content"], "")
        self.assertFalse((self.workspace / "runtime").exists())
        with TestClient(create_app(self.workspace), base_url="http://127.0.0.1") as reopened:
            self.assertEqual(reopened.get(self.url).json(), result.json())

    def test_unknown_project_empty_content_and_stale_edit(self):
        revision = self.client.get(self.url).json()["revision"]
        empty = self.client.put(self.url, json={"content": " \n", "revision": revision})
        self.assertEqual(empty.status_code, 422)
        missing = self.client.put("/api/project-prompts/missing", json={"content": "说明", "revision": revision})
        self.assertEqual(missing.status_code, 404)
        saved = self.client.put(self.url, json={"content": "第一版", "revision": revision})
        self.assertEqual(saved.status_code, 200)
        prompt = self.workspace / "projects/alpha/PROMPT.md"
        prompt.write_text("从外部编辑的版本", encoding="utf-8")
        stale = self.client.put(self.url, json={"content": "过期草稿", "revision": saved.json()["revision"]})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.client.get(self.url).json()["content"], "从外部编辑的版本")
