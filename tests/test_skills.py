"""验证 Skills 来源、登记和持久化。"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class SkillsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name) / "Hub 工作区"
        self.home = Path(temp.name) / "本机 用户"
        self.registry = self.workspace / "registry" / "skills.yaml"
        self.registry.parent.mkdir(parents=True)
        self.registry.write_text("version: 1\nskills: []\n", encoding="utf-8")
        self.client = self.new_client()

    def new_client(self):
        client = TestClient(create_app(self.workspace, self.home), base_url="http://127.0.0.1:8765")
        self.addCleanup(client.close)
        return client

    def skill(self, root, directory, name, description="说明"):
        folder = root / directory
        folder.mkdir(parents=True, exist_ok=True)
        manifest = folder / "SKILL.md"
        manifest.write_text(
            f'---\nname: {name}\ndescription: "{description}"\n---\n\n# Skill\n',
            encoding="utf-8",
        )
        return manifest

    def scan(self, *ids):
        response = self.client.post("/api/skill-sources/scan", json={"source_ids": ids})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def register(self, *candidates):
        selections = [{key: candidate[key] for key in ("source_id", "directory", "fingerprint")}
                      for candidate in candidates]
        return self.client.post("/api/skills", json={"selections": selections})

    def test_register_toggle_restart_and_remove(self):
        source = self.home / "自定义 Skills"
        manifest = self.skill(source, "paper-index", "paper-index", "整理笔记")
        original = manifest.read_bytes()
        binding = self.client.put("/api/skill-sources/local-notes", json={
            "label": "本机笔记", "path": str(source),
        })
        self.assertEqual(binding.status_code, 200, binding.text)
        first = self.scan("local-notes")["candidates"][0]
        self.assertEqual(first["status"], "ready")
        added = self.register(first)
        self.assertEqual(added.status_code, 201, added.text)
        self.assertIn("paper-index/SKILL.md", self.registry.read_text(encoding="utf-8"))
        self.assertNotIn(str(source), self.registry.read_text(encoding="utf-8"))
        self.assertEqual(self.scan("local-notes")["candidates"][0]["status"], "registered")
        self.assertEqual(self.register(first).status_code, 409)
        result = self.client.patch("/api/skills/paper-index", json={"enabled": False})
        self.assertFalse(result.json()["enabled"])
        self.client = self.new_client()
        skills = self.client.get("/api/skills").json()
        self.assertFalse(skills[0]["enabled"])
        self.assertTrue(skills[0]["source_bound"])
        self.assertEqual(self.client.delete("/api/skills/paper-index").status_code, 204)
        self.assertEqual(self.client.get("/api/skills").json(), [])
        self.assertEqual(manifest.read_bytes(), original)

    def test_conflicts_and_invalid_documents(self):
        cc_switch = self.home / ".cc-switch" / "skills"
        agents = self.home / ".agents" / "skills"
        self.skill(cc_switch, "same-name", "same-name", "CC Switch")
        self.skill(agents, "same-name", "same-name", "共享来源")
        self.skill(agents, "bad-metadata", "true")
        self.skill(agents, ".system/deep-skill", "deep-skill")
        result = self.scan("cc-switch", "agents", "unbound")
        self.assertEqual(len(result["errors"]), 1)
        candidates = result["candidates"]
        self.assertCountEqual([row["status"] for row in candidates], ["conflict", "conflict", "invalid"])
        matches = [row for row in candidates if row["status"] == "conflict"]
        before = self.registry.read_bytes()
        self.assertEqual(self.register(*matches).status_code, 409)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.register(matches[-1]).status_code, 201)
        statuses = [row["status"] for row in self.scan("cc-switch", "agents")["candidates"]]
        self.assertCountEqual(statuses, ["registered", "occupied", "invalid"])

    def test_changed_candidate_aborts_entire_batch(self):
        source = self.home / ".cc-switch" / "skills"
        self.skill(source, "first", "first")
        self.skill(source, "second", "second")
        candidates = self.scan("cc-switch")["candidates"]
        self.skill(source, "second", "second", "内容已更新")
        before = self.registry.read_bytes()
        self.assertEqual(self.register(*candidates).status_code, 409)
        self.assertEqual(self.registry.read_bytes(), before)

    def test_global_directories_separate_roots_without_registering(self):
        url = "/api/adapters/global-directories"
        self.assertEqual([item["status"] for item in self.client.get(url).json()], ["missing", "missing"])
        self.assertFalse(self.home.exists())
        main = self.home / ".agents"
        self.skill(main / "skills", "sample", "sample")
        self.skill(self.home / ".agent" / "skills", "other", "other")
        (main / "rules").mkdir()
        (main / "rules" / "docs.md").write_text("private-content", encoding="utf-8")
        (main / "mcp.json").write_text("private-content", encoding="utf-8")
        (main / "unknown-file").touch()
        (main / "plugins").mkdir()
        (main / "plugins" / "marketplace.json").write_text(
            '{"plugins":[{"name":"sample-plugin","source":"private-content"}]}', encoding="utf-8")
        response = self.client.get(url)
        first, second = response.json()
        self.assertEqual(first["other"], 1)
        items = {item["name"]: item for item in first["entries"]}
        self.assertEqual(items["plugins"]["marketplace"]["names"], ["sample-plugin"])
        self.assertEqual(items["rules"]["names"], ["docs.md"])
        self.assertEqual(items["mcp.json"]["status"], "found")
        self.assertEqual(items["skills"]["names"], ["sample"])
        self.assertEqual(second["entries"][0]["names"], ["other"])
        self.assertNotIn("private-content", response.text)
        self.assertNotIn("unknown-file", response.text)
        self.assertEqual(self.client.get("/api/skills").json(), [])
        self.assertFalse((self.workspace / "runtime/skills.local.yaml").exists())

    def test_global_marketplace_limits_and_invalid_data(self):
        path = self.home / ".agents/plugins/marketplace.json"
        path.parent.mkdir(parents=True)
        for content, status in ((b"{", "invalid"), (b'{"plugins":[{}]}', "invalid"),
                                (b" " * (1024 * 1024 + 1), "large")):
            path.write_bytes(content)
            report = self.client.get("/api/adapters/global-directories").json()[0]
            self.assertEqual(report["entries"][0]["marketplace"]["status"], status)
            self.assertEqual(path.read_bytes(), content)

    def test_junction_or_symlink_is_skipped(self):
        source = self.home / ".agents" / "skills"
        source.mkdir(parents=True)
        manifest = self.skill(self.home / "目录外部", "linked", "linked")
        link = source / "linked"
        if os.name == "nt":
            subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(manifest.parent)],
                check=True, capture_output=True,
            )
        else:
            link.symlink_to(manifest.parent, target_is_directory=True)
        report = self.client.get("/api/adapters/global-directories").json()[0]
        self.assertEqual(report["entries"][0]["skipped"], 1)
        self.assertEqual(report["entries"][0]["names"], [])
        self.assertEqual(self.scan("agents")["candidates"], [])
        self.assertEqual(self.register({
            "source_id": "agents", "directory": "linked", "fingerprint": "0" * 64,
        }).status_code, 409)
        self.assertEqual(self.register({
            "source_id": "agents", "directory": "../linked", "fingerprint": "0" * 64,
        }).status_code, 409)

    def test_unrelated_web_origins_and_corrupt_registry(self):
        result = self.client.post(
            "/api/skill-sources/scan", json={"source_ids": ["agents"]},
            headers={"Origin": "https://example.invalid"},
        )
        self.assertEqual(result.status_code, 403)
        self.assertEqual(self.client.get("/api/skills", headers={"Host": "example.invalid"}).status_code, 400)
        snapshot = b"version: 99\nskills: []\n"
        self.registry.write_bytes(snapshot)
        self.assertEqual(self.client.delete("/api/skills/first").status_code, 500)
        self.assertEqual(self.registry.read_bytes(), snapshot)

    def test_ui_preferences_persist_across_restart(self):
        initial = self.client.get("/api/skill-library")
        self.assertEqual(initial.status_code, 200, initial.text)
        self.assertEqual(
            initial.json().get("ui_preferences"),
            {"pinned_repos": [], "recent_repos": [], "empty_folders": []},
        )
        saved = self.client.put("/api/skill-library/preferences", json={
            "pinned_repos": ["Owner/Repo-A", "owner/repo-a", "owner/repo-b", "owner/repo-c", "owner/repo-d"],
            "recent_repos": ["Owner/Repo-B", "owner/repo-a"],
            "empty_folders": [{"parent": "前端", "child": "样式"}, {"parent": "前端", "child": "样式"}],
        })
        self.assertEqual(saved.status_code, 200, saved.text)
        expected = {
            "pinned_repos": ["owner/repo-a", "owner/repo-b", "owner/repo-c"],
            "recent_repos": ["owner/repo-b", "owner/repo-a"],
            "empty_folders": [{"parent": "前端", "child": "样式"}],
        }
        self.assertEqual(saved.json(), expected)
        # 模拟重启服务（重建 FastAPI 实例与 TestClient）
        self.client = self.new_client()
        reloaded = self.client.get("/api/skill-library")
        self.assertEqual(reloaded.status_code, 200, reloaded.text)
        self.assertEqual(reloaded.json().get("ui_preferences"), expected)


if __name__ == "__main__":
    unittest.main()
