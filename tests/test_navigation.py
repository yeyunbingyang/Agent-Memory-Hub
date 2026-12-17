"""隔离验证星图只读、来源降级与真实关系。"""

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class NavigationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.hub = self.home / "hub"
        (self.hub / "registry").mkdir(parents=True)
        for key in ("skills", "projects"):
            (self.hub / f"registry/{key}.yaml").write_text(f"version: 1\n{key}: []\n", encoding="utf-8")
        self.client = TestClient(create_app(self.hub, self.home), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)

    def save(self, url, method="PUT", **data):
        result = self.client.request(method, "/api/" + url, json=data)
        self.assertTrue(result.is_success, result.text)
        return result.json()

    def graph(self):
        result = self.client.get("/api/navigation/graph")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.headers["cache-control"], "no-store")
        for text in ("私人草稿", "仅限正文", "示例密钥", self.home.name):
            self.assertNotIn(text, result.text)
        return result.json()

    def test_enabled_and_private_data(self):
        config = self.home / "codex"
        config.mkdir()
        self.save("asset-sync/bindings/codex", config=str(config))
        self.save("asset-sync/mcp/demo", label="示例", config={"command": "fixture", "env": {"TOKEN": "示例密钥"}})
        self.save("skill-library/personal", "POST", name="demo", description="仅限正文", category="测试")
        self.save("core-prompts/templates/demo", name="示例", content="仅限正文")
        selection = {"template": "demo", "version": 1, "clients": ["codex"], "independent": True}
        preview = self.save("asset-sync/global-prompts/preview", "POST", **selection)
        self.save("asset-sync/global-prompts/apply", fingerprint=preview["fingerprint"], **selection)
        (self.hub / "runtime/personal-prompts.local.json").write_text(
            '{"folders":{},"prompts":{"mine":{"name":"私人草稿","content":"仅限正文"}}}', encoding="utf-8")
        for enabled in (True, False):
            for kind in ("mcp", "skills"):
                self.save(f"asset-sync/{kind}/codex/demo", enabled=enabled)
            def files():
                return {p: p.stat().st_mtime_ns for p in self.home.rglob("*") if p.is_file()}
            before = files()
            result = self.graph()
            self.assertEqual(before, files())
            self.assertEqual(result["errors"], [])
            live = {e["target"] for e in result["edges"] if e["kind"] == "enabled" and e["source"] == "adapter/codex"}
            self.assertEqual(live, {"skill/demo", "tool/demo"} if enabled else set())
            applied = [e for e in result["edges"] if e["kind"] == "applied"]
            self.assertEqual([(e["target"], e["version"]) for e in applied], [("core/demo", 1)])

    def test_relations_and_failure(self):
        self.save("registry/assets/core/demo", name="同名", requires=[{"id": "adapter/codex"}])
        self.save("workflows/review", revision=None, definition={
            "schema_version": 1, "name": "同名", "description": "仅限正文",
            "steps": [{"title": "验收", "references": [{"kind": "tool", "id": "absent"}]}]})
        for name in ("demo", "other"):
            self.save("skill-library/personal", "POST", name=name, description="测试", category="测试")
        path = self.hub / "runtime/skill-library/library.json"
        lib = json.loads(path.read_text(encoding="utf-8"))
        lib["packages"] = {"demo": {"repo": "Lab/Kit"}, "other": {"repo": "lab/kit"}}
        lib["updates"]["demo"] = "next"
        path.write_text(json.dumps(lib), encoding="utf-8")
        result = self.graph()
        self.assertEqual(result["stats"]["assets"], len(self.client.get("/api/registry").json()["assets"]))
        self.assertEqual(result["stats"]["issues"], 1)
        self.assertEqual(result["stats"]["updates"], 1)
        self.assertEqual([n["count"] for n in result["nodes"] if n["id"] == "repo/lab/kit"], [2])
        self.assertEqual([e["source"] for e in result["edges"] if e["kind"] == "requires"], ["core/demo"])
        self.assertEqual([e["issue"] for e in result["edges"] if e["kind"] == "step"], ["missing"])
        (self.hub / "registry/catalog.yaml").write_text("[", encoding="utf-8")
        result = self.graph()
        self.assertIn("Registry", result["errors"])
        self.assertTrue(any(n["id"] == "skill/demo" for n in result["nodes"]))
        self.assertEqual([e["issue"] for e in result["edges"] if e["kind"] == "step"], ["unknown"])
