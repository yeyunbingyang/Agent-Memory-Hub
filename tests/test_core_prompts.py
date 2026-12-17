"""验证通用范本与项目指令独立持久化。"""

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class CorePromptsTest(unittest.TestCase):
    api = "/api/core-prompts"

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "runtime")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "AGENTS.md"
        self.file.write_bytes(b"# Hub")
        self.client = TestClient(create_app(self.root), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)

    def test_template_lifecycle(self):
        url = self.api + "/templates/sample"
        entry = {"name": "审查", "content": "审查代码"}
        first = self.client.put(url, json=entry).json()
        self.assertEqual(self.client.put(url, json=entry).status_code, 409)
        self.assertEqual(self.client.get(self.api).json()["templates"]["sample"], first)
        old = {"revision": first["revision"]}
        entry["content"] = "复核变更"
        new = self.client.put(url, params=old, json=entry).json()
        self.assertEqual(self.client.delete(url, params=old).status_code, 409)
        self.assertEqual(self.client.delete(url, params={"revision": new["revision"]}).status_code, 200)
        self.assertEqual(self.client.get(self.api).json()["templates"], {})
        self.assertEqual(self.file.read_bytes(), b"# Hub")

    def test_personal_library_isolation(self):
        url = self.api + "/personal"
        first = self.client.get(url).json()
        self.assertEqual(first["prompts"], {})
        params = {"revision": first["revision"]}
        data = {"folders": {"a": "写作"}, "prompts": {"one": {"folder": "a", "name": "提纲", "content": "整理"}}}
        saved = self.client.put(url, params=params, json=data)
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(self.client.get(url).json(), saved.json())
        self.assertEqual(self.client.put(url, params=params, json=data).status_code, 409)
        params["revision"] = saved.json()["revision"]
        data["folders"]["b"] = "写作"
        self.assertEqual(self.client.put(url, params=params, json=data).status_code, 422)
        data["folders"].clear()
        self.assertEqual(self.client.put(url, params=params, json=data).status_code, 422)
        data["prompts"]["one"]["folder"] = None
        self.assertEqual(self.client.put(url, params=params, json=data).status_code, 200)
        self.assertEqual(self.client.get(self.api).json()["templates"], {})
        self.assertEqual(self.file.read_bytes(), b"# Hub")
        self.assertFalse((self.root / "core").exists())

    def test_file_revision(self):
        current = self.client.get(self.api).json()
        self.assertEqual(current["path"], str(self.file))
        payload = {"revision": current["revision"], "content": "# Hub\n\n测试"}
        url = self.api + "/instructions"
        self.assertEqual(self.client.put(url, json=payload).status_code, 200)
        self.assertEqual(self.file.read_text(encoding="utf-8"), payload["content"])
        self.file.write_bytes(b"external")
        self.assertEqual(self.client.put(url, json=payload).status_code, 409)
        self.assertEqual(self.file.read_bytes(), b"external")
        self.assertFalse((self.root / "core").exists())

    def test_personal_upgrade_and_folder_tree(self):
        url = self.api + "/personal"
        path = self.root / "runtime/personal-prompts.local.json"
        path.parent.mkdir(exist_ok=True)
        old = b'{"folders":{"a":"A"},"prompts":{"one":{"folder":"a","name":"One","content":"old"}}}'
        path.write_bytes(old)
        data = self.client.get(url).json()
        self.assertEqual(path.read_bytes(), old)
        self.assertEqual(data["schema_version"], 2)
        params = {"revision": data.pop("revision")}
        data["folders"].update(b="B", c="C", d="D")
        data["colors"]["标签"] = 2
        prompt = data["prompts"]["one"]
        prompt.update(tags=["标签"], trash=True, star=True, uses=5, last=123, folder="c",
                      content="new", history=[{"name": "One", "content": "old", "modified": 1}])
        for bad in ({"d": "c", "c": "b", "b": "a"}, {"a": "b", "b": "a"}, {"c": "missing"}):
            data["parents"] = bad
            self.assertEqual(self.client.put(url, params=params, json=data).status_code, 422)
        self.assertEqual(path.read_bytes(), old)
        data["parents"] = {"c": "b", "b": "a"}
        saved = self.client.put(url, params=params, json=data)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(self.client.get(url).json(), saved.json())
        self.assertEqual(saved.json()["prompts"]["one"]["history"][0]["content"], "old")
        self.assertEqual(self.client.put(url, params=params, json=data).status_code, 409)
        self.assertEqual(self.file.read_bytes(), b"# Hub")

    def test_independent_distribution_read_only_and_rollback(self):
        api = "/api/asset-sync"
        for app in ("codex", "workbuddy"):
            folder = self.root / app
            folder.mkdir()
            body = {"config": str(folder)}
            if app == "workbuddy":
                body["workspace"] = str(folder)
            result = self.client.put(f"{api}/bindings/{app}", json=body)
            self.assertEqual(result.status_code, 200, result.text)
            (folder / "AGENTS.md").write_bytes(b"original")
        codex = self.root / "codex/AGENTS.md"
        work = self.root / "workbuddy/AGENTS.md"
        template = self.api + "/templates/memory"
        first = self.client.put(template, json={"name": "指令", "content": "one"}).json()
        self.client.put(template, params={"revision": first["revision"]}, json={"name": "指令", "content": "two"})
        for version, agents in [(1, ["codex", "workbuddy"]), (2, ["codex"])]:
            body = {"template": "memory", "version": version, "clients": agents, "independent": True}
            preview = self.client.post(api + "/global-prompts/preview", json=body).json()
            self.assertEqual(preview["targets"][0]["after"], preview["after"])
            body["fingerprint"] = preview["fingerprint"]
            self.assertEqual(self.client.put(api + "/global-prompts/apply", json=body).status_code, 200)
        self.assertEqual((codex.read_bytes(), work.read_bytes()), (b"two", b"one"))
        path = api + "/prompts/codex/"
        state = self.root / "runtime/asset-sync.local.json"
        snapshot = state.read_bytes()
        token = self.client.post(path + "restore-preview").json()["fingerprint"]
        codex.write_bytes(b"external")
        self.assertTrue(self.client.get(path + "current").json()["changed"])
        self.assertEqual(self.client.put(path + "restore", json={"fingerprint": token}).status_code, 409)
        self.assertEqual(state.read_bytes(), snapshot)
        self.assertEqual(codex.read_bytes(), b"external")
        codex.write_bytes(b"two")
        self.assertEqual(self.client.put(path + "restore", json={"fingerprint": token}).status_code, 200)
        self.assertEqual(codex.read_bytes(), b"one")
        self.assertEqual(self.client.get(api).json()["global_prompts"]["codex"]["version"], 1)
        preview = self.client.post(path + "preview", json={"id": None}).json()
        self.assertEqual(self.client.put(path + "apply", json={"fingerprint": preview["fingerprint"]}).status_code, 200)
        self.assertEqual((codex.read_bytes(), work.read_bytes()), (b"original", b"one"))

    def test_global_version_switch_requires_all_previous_targets(self):
        paths = {app: self.root / app for app in ("codex", "claude")}
        for app, directory in paths.items():
            directory.mkdir()
            response = self.client.put(f"/api/asset-sync/bindings/{app}", json={"config": str(directory)})
            self.assertEqual(response.status_code, 200, response.text)
        codex = paths["codex"] / "AGENTS.md"
        claude = paths["claude"] / "CLAUDE.md"
        codex.write_bytes(b"original codex")
        claude.write_bytes(b"original claude")
        url = self.api + "/templates/memory"
        first = self.client.put(url, json={"name": "全局记忆", "content": "旧版"}).json()
        second = self.client.put(url, params={"revision": first["revision"]},
                                 json={"name": "全局记忆", "content": "新版"}).json()
        self.assertEqual(second["history"][0]["content"], "旧版")
        api = "/api/asset-sync/global-prompts/"
        selection = {"template": "memory", "version": 1, "clients": list(paths)}
        preview = self.client.post(api + "preview", json=selection)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(codex.read_bytes(), b"original codex")
        selection["fingerprint"] = preview.json()["fingerprint"]
        self.assertEqual(self.client.put(api + "apply", json=selection).status_code, 200)
        self.assertEqual(claude.read_text(encoding="utf-8"), "旧版")
        selection.update(version=2, clients=["codex"])
        self.assertEqual(self.client.post(api + "preview", json=selection).status_code, 409)
        selection["clients"] = list(paths)
        self.assertEqual(self.client.put(api + "apply", json=selection).status_code, 409)
        selection["fingerprint"] = self.client.post(api + "preview", json=selection).json()["fingerprint"]
        self.assertEqual(self.client.put(api + "apply", json=selection).status_code, 200)
        self.assertEqual(codex.read_text(encoding="utf-8"), "新版")
        self.assertEqual(claude.read_text(encoding="utf-8"), "新版")
        self.assertEqual(self.file.read_bytes(), b"# Hub")
        self.assertEqual(self.client.delete(url, params={"revision": second["revision"]}).status_code, 409)
