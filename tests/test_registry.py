"""验证资产登记、版本冲突及依赖校验。"""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class RegistryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.workspace = Path(folder.name)
        (self.workspace / "registry").mkdir()
        (self.workspace / "registry/skills.yaml").write_text("version: 1\nskills: []\n", encoding="utf-8")
        self.client = TestClient(create_app(self.workspace), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)

    def save(self, asset, name="验收样例", **fields):
        return self.client.put("/api/registry/assets/" + asset, json={"name": name, **fields})

    def version(self, asset, version, revision):
        return self.client.post("/api/registry/versions/" + asset, json={"version": version, "revision": revision})

    def test_discover_only_shared_template_metadata(self):
        template = {"name": "通用校对", "content": "仅限正文，不得进入索引"}
        response = self.client.put("/api/core-prompts/templates/_shared", json=template)
        self.assertEqual(response.status_code, 200, response.text)
        private = self.workspace / "runtime/personal-prompts.local.json"
        private.parent.mkdir(exist_ok=True)
        private.write_text('{"folders":{},"prompts":{"mine":{"name":"个人草稿","content":"个人正文"}}}', encoding="utf-8")
        result = self.client.get("/api/registry")
        self.assertNotIn(template["content"], result.text)
        self.assertNotIn("个人草稿", result.text)
        rows = [row for row in result.json()["assets"] if row["kind"] == "core"]
        self.assertEqual([(r["id"], r["name"], r["link"]) for r in rows],
                         [("core/_shared", "通用校对", "/core?template=_shared")])
        self.assertEqual(self.save("core/_shared", adopt=True).status_code, 200)
        self.assertEqual(self.version("core/_shared", "1.0.0", 1).status_code, 201)

    def test_register_adopt_edit_and_reload(self):
        self.assertEqual(self.save("adapter/codex").status_code, 409)
        adopted = self.save("adapter/codex", adopt=True)
        self.assertEqual(adopted.status_code, 200, adopted.text)
        self.assertEqual(adopted.json()["link"], "/adapters?client=codex")
        registered = self.save("skill/demo", entrypoint="skills/demo/SKILL.md")
        self.assertEqual(registered.status_code, 200, registered.text)
        self.assertEqual(self.save("skill/demo").status_code, 409)
        version = self.version("skill/demo", "1.0.0-rc.1", 1)
        self.assertEqual(version.status_code, 201, version.text)
        self.assertEqual(self.version("skill/demo", "1.0.0-rc.1", 2).status_code, 409)
        self.assertEqual(self.version("skill/demo", "1.0.0-rc.01", 2).status_code, 422)
        self.assertEqual(self.save("skill/demo", revision=1).status_code, 409)
        self.assertEqual(self.save("skill/demo", "新名称", revision=2).status_code, 200)
        with TestClient(create_app(self.workspace), base_url="http://127.0.0.1") as other:
            assets = {row["id"]: row for row in other.get("/api/registry").json()["assets"]}
        self.assertEqual(assets["skill/demo"]["name"], "新名称")
        self.assertEqual(assets["skill/demo"]["versions"][0]["version"], "1.0.0-rc.1")

    def test_reject_invalid_dependencies_and_paths_without_partial_writes(self):
        self.assertEqual(self.save("project/demo", entrypoint="../AGENTS.md").status_code, 422)
        self.assertEqual(self.save("project/demo", entrypoint="C:/test/file.md").status_code, 422)
        self.assertEqual(self.save("project/demo", requires=[{"id": "skill/unknown"}]).status_code, 422)
        self.assertEqual(self.save("skill/demo").status_code, 200)
        self.assertEqual(self.save("project/demo", requires=[{"id": "skill/demo", "version": "1.0.0"}]).status_code, 422)
        self.assertEqual(self.version("skill/demo", "1.0.0", 1).status_code, 201)
        dependency = {"id": "skill/demo", "version": "1.0.0"}
        self.assertEqual(self.save("project/demo", requires=[dependency, dependency]).status_code, 422)
        self.assertEqual(self.save("project/demo", requires=[dependency]).status_code, 200)
        self.assertEqual(self.save("skill/demo", revision=2, requires=[{"id": "project/demo"}]).status_code, 409)
        response = self.client.get("/api/registry")
        self.assertEqual(response.headers["cache-control"], "no-store")
        assets = {row["id"]: row for row in response.json()["assets"]}
        self.assertEqual(assets["project/demo"]["requires"], [dependency])
        self.assertEqual(assets["skill/demo"]["requires"], [])
