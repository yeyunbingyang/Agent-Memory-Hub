"""在隔离目录验证客户端同步、冲突保护与恢复。"""

import asyncio
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from amh import hub_cli
from amh.app import create_app
from amh.skill_sessions import session_owner
from amh.asset_sync import write_file
from amh.client_formats import CLIENTS


class AssetSyncTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "runtime")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.hub = self.root / "Hub"
        self.codex = self.root / "Codex"
        self.workbuddy = self.root / "WorkBuddy"
        self.project = self.root / "工作区"
        for directory in (self.hub / "registry", self.codex, self.workbuddy, self.project):
            directory.mkdir(parents=True)
        (self.hub / "registry" / "skills.yaml").write_text("version: 1\nskills: []\n", encoding="utf-8")
        self.client = self.open_client()
        self.put("/bindings/codex", {"config": str(self.codex)})
        self.put("/bindings/workbuddy", {"config": str(self.workbuddy), "workspace": str(self.project)})

    def open_client(self, raise_server_exceptions=True):
        client = TestClient(create_app(self.hub, self.root), base_url="http://localhost",
                            raise_server_exceptions=raise_server_exceptions)
        self.addCleanup(client.close)
        return client

    def put(self, path, body, expected=200):
        response = self.client.put("/api/asset-sync" + path, json=body)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def post(self, path, body=None, expected=200):
        response = self.client.post("/api/asset-sync" + path, json=body)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def wait_discovery(self, previous=None):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            status = self.client.get("/api/discovery/status").json()
            if status["finished_at"] and status["finished_at"] != previous:
                return status
            time.sleep(0.03)
        self.fail("自动扫描未在预期时间内完成。")

    def test_all_client_adapters_install_toggle_and_restore(self):
        config = {"url": "https://example.invalid/mcp", "headers": {"X-Fixture": "sample"}}
        self.put("/mcp/example", {"config": config})
        self.put("/prompts/example", {"name": "示例", "content": "# Temporary"})
        result = self.client.post("/api/skill-library/zip", content=self.skill_zip(),
                                  headers={"Content-Type": "application/zip"})
        self.assertEqual(result.status_code, 200, result.text)
        for id, format in CLIENTS.items():
            with self.subTest(client=id):
                root = {"codex": self.codex, "workbuddy": self.workbuddy}.get(id, self.root / id)
                root.mkdir(exist_ok=True)
                if id not in ("codex", "workbuddy"):
                    self.put(f"/bindings/{id}", {"config": str(root)})
                self.put(f"/skills/{id}/demo", {"enabled": True})
                self.assertTrue((root / "skills/demo/SKILL.md").is_file())
                self.put(f"/skills/{id}/demo", {"enabled": False})
                self.assertFalse((root / "skills/demo").exists())
                self.put(f"/mcp/{id}/example", {"enabled": True})
                config_path = root / format.mcp_files[0]
                self.assertTrue(config_path.is_file())
                document = config_path.read_text(encoding="utf-8")
                expected = {"gemini": "httpUrl", "opencode": '"type": "remote"',
                            "codex": "http_headers", "grokbuild": "http_headers",
                            "dsh": "streamable-http", "hermes": "mcp_servers", "zcode": '"servers"'}
                self.assertIn(expected.get(id, "example"), document)
                self.assertIn("example", self.client.get("/api/asset-sync").json()["mcp_live"][id])
                self.put(f"/mcp/{id}/example", {"enabled": False})
                self.assertNotIn("example", self.client.get("/api/asset-sync").json()["mcp_live"][id])
                target = (self.project if id == "workbuddy" else root) / format.prompt
                original = b"# Original\r\n"
                target.write_bytes(original)
                preview = self.post(f"/prompts/{id}/preview", {"id": "example"})
                self.put(f"/prompts/{id}/apply", {"id": "example", "fingerprint": preview["fingerprint"]})
                self.assertEqual(target.read_bytes(), b"# Temporary")
                preview = self.post(f"/prompts/{id}/preview", {"id": None})
                self.put(f"/prompts/{id}/apply", {"fingerprint": preview["fingerprint"]})
                self.assertEqual(target.read_bytes(), original)

    @staticmethod
    def skill_zip(content="初版", prefix="demo/", malicious=False):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            archive.writestr(prefix + "SKILL.md", f"---\nname: demo\ndescription: 示例\n---\n{content}\n")
            archive.writestr(prefix + "references/example.txt", content)
            if malicious:
                archive.writestr("../escape.txt", "禁止写入")
        return stream.getvalue()

    def test_personal_skill_creation_and_external_read_only(self):
        api = "/api/skill-library"
        skill = {"name": "demo", "category": "项目", "subcategory": "工作台", "description": "示例：测试"}
        created = self.client.post(api + "/personal", json=skill)
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(self.client.post(api + "/personal", json=skill).status_code, 409)
        self.assertTrue(self.client.get(api).json()["notes"]["demo"]["mine"])
        self.assertFalse((self.codex / "skills/demo").exists())
        folder = self.root / "external" / "native"
        folder.mkdir(parents=True)
        original = "---\nname: native\ndescription: 示例\n---\n外部原文"
        (folder / "SKILL.md").write_text(original, encoding="utf-8")
        self.client.put("/api/skill-sources/external", json={"label": "外部", "path": str(folder.parent)})
        row = self.client.post("/api/skill-sources/scan", json={"source_ids": ["external"]}).json()["candidates"][0]
        self.client.post("/api/skills", json={"selections": [{k: row[k] for k in ("source_id", "directory", "fingerprint")}]})
        url = api + "/notes/native"
        info = self.client.get(url).json()
        self.assertFalse(info["editable"])
        self.assertEqual(self.client.put(url, json={"markdown": original+"修改", "signature": info["signature"]}).status_code, 409)
        self.assertEqual((folder / "SKILL.md").read_text(encoding="utf-8"), original)

    def test_skill_editor_backup_revision_and_independent_targets(self):
        api = "/api/skill-library"
        upload = self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        self.assertEqual(upload.status_code, 200, upload.text)
        self.put("/skills/codex/demo", {"enabled": True})
        self.put("/skills/workbuddy/demo", {"enabled": True})
        self.put("/skills/workbuddy/demo", {"enabled": False})
        url = api + "/notes/demo"
        draft = self.client.get(url).json()
        self.assertTrue(draft["editable"])
        self.assertEqual(draft["references"][0]["content"], "初版")
        edits = {"signature": draft["signature"], "markdown": draft["markdown"].replace("初版", "新版"),
                 "definition": "新说明", "mine": True, "category": "项目", "subcategory": "测试"}
        self.assertEqual(self.client.put(url, json={**edits, "markdown": "# 缺少清单"}).status_code, 422)
        self.assertEqual(self.client.put(url, json={**edits, "markdown": edits["markdown"].replace("demo", "other")}).status_code, 409)
        saved = self.client.put(url, json=edits)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertFalse(saved.json()["errors"])
        self.assertEqual(self.client.get(url).json()["markdown"], edits["markdown"])
        self.assertIn("新版", (self.codex / "skills/demo/SKILL.md").read_text(encoding="utf-8"))
        self.assertFalse((self.workbuddy / "skills/demo").exists())
        self.assertTrue(self.client.get(api + "/backups").json())
        self.assertNotIn("markdown", self.client.get(api).json()["notes"]["demo"])
        stale = self.client.put(url + "?revision=" + saved.json()["revision"], json=edits)
        self.assertEqual(stale.status_code, 409)

    def test_skill_zip_sync_uninstall_to_recycle_and_restore(self):
        upload = lambda data: self.client.post("/api/skill-library/zip", content=data,
                                               headers={"Content-Type": "application/zip"})
        self.assertEqual(upload(self.skill_zip(malicious=True)).status_code, 422)
        self.assertFalse((self.hub / "escape.txt").exists())
        self.assertEqual(upload(self.skill_zip()).json()["installed"], ["demo"])
        root = Path(self.client.get("/api/skill-library").json()["storage"])
        expected = (root / "demo" / "SKILL.md").read_bytes()
        self.put("/skills/codex/demo", {"enabled": True})
        live = self.codex / "skills" / "demo" / "SKILL.md"
        self.assertEqual(live.read_bytes(), expected)
        response = self.client.post("/api/skill-library/uninstall/demo")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(live.exists())
        self.assertFalse((root / "demo").exists())
        self.assertEqual(self.client.get("/api/skill-library/backups").json(), [])
        recycled = response.json()["recycled"]
        self.assertEqual(self.client.get("/api/skill-library/recycle").json()[0]["id"], recycled)
        self.assertEqual(self.client.post(f"/api/skill-library/recycle/{recycled}/restore").status_code, 200)
        self.assertEqual(self.client.get("/api/skill-library/recycle").json(), [])
        self.assertFalse(live.exists())
        self.assertEqual((root / "demo" / "SKILL.md").read_bytes(), expected)

    def test_shared_agents_and_custom_binding(self):
        api = "/api/asset-sync"
        settings = {"visibleAgents": ["codex", "hermes"]}
        self.put("/agents", settings)
        self.assertEqual(self.open_client().get(api).json()["visibleAgents"], settings["visibleAgents"])
        self.put("/agents", {"visibleAgents": []}, 422)
        custom = self.root / "自定义"
        custom.mkdir()
        path = custom / "rules.md"
        path.write_text("示例规则", encoding="utf-8")
        mcp = custom / "servers.toml"
        mcp.write_text("[mcp_servers.demo]\ncommand='demo'\n", encoding="utf-8")
        binding = {"config": str(self.codex), "mode": "custom", "skills_path": str(custom / "packages"),
                   "prompt_path": str(path), "mcp_path": str(mcp)}
        self.post("/bindings/codex/validate", binding)
        self.assertNotIn("prompt_path", self.client.get(api).json()["bindings"]["codex"])
        self.put("/bindings/codex", binding)
        self.assertEqual(self.post("/mcp/import/codex")["imported"], ["demo"])
        self.assertIn("demo", self.client.get(api).json()["mcp_live"]["codex"])
        self.assertEqual(self.client.get(api + "/prompts/import/codex").json()["content"], "示例规则")
        self.client.post("/api/skill-library/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        self.put("/skills/codex/demo", {"enabled": True})
        self.assertTrue((custom / "packages/demo/SKILL.md").is_file())
        self.put("/bindings/codex", {"config": str(self.codex)}, 409)
        with patch.dict(os.environ, {"CODEX_HOME": str(self.codex)}):
            self.assertEqual(self.client.get(api + "/agents/scan").json()["codex"]["config"], str(self.codex))
        self.assertEqual(self.client.get(api).json()["bindings"]["codex"], binding)

    def test_skill_and_reference_favorites_persist_without_changing_notes(self):
        api = "/api/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        library = self.client.get(api).json()
        favorite = self.client.put(api + "/favorites/skills/demo", json={"enabled": True})
        self.assertEqual(favorite.json()["skills"], ["demo"])
        response = self.client.post(api + "/favorites/references",
                                    json={"url": "https://example.org/guide", "title": "指南", "skill": "demo"})
        self.assertEqual(response.status_code, 200, response.text)
        favorites = response.json()
        reopened = self.open_client().get(api).json()
        self.assertEqual(reopened["favorites"], favorites)
        self.assertEqual(reopened.get("notes"), library.get("notes"))
        self.assertEqual(self.client.post(api + "/favorites/references",
                                         json={"url": "javascript:alert(1)"}).status_code, 422)
        reference_id = favorites["references"][0]["id"]
        self.assertEqual(self.client.delete(api + "/favorites/references/" + reference_id).json()["references"], [])
        self.assertEqual(self.client.put(api + "/favorites/skills/demo", json={"enabled": False}).json()["skills"], [])

    def test_codex_session_and_correction(self):
        api = "/api/skill-library"
        def action(verb):
            return self.client.post(api + "/session", json={"agent": "codex", "name": "demo", "action": verb, "source": "mcp"})

        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        for verb, enabled in (("install", True), ("install", True), ("disable", False), ("enable", True)):
            response = action(verb)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["enabled"], enabled)
            self.assertEqual(response.json()["master"], "agents")
        global_dir = self.root / ".agents/skills"
        self.assertFalse((self.codex / "skills/demo").exists())
        self.assertTrue((global_dir / "demo/SKILL.md").exists())
        self.assertEqual(self.client.get(api + "/operations").json()["entries"][0]["source"], "mcp")
        self.client.put(api + "/correction", json={"enabled": True})
        local = self.codex / "skills/another"
        local.mkdir(parents=True)
        manifest = local / "SKILL.md"
        manifest.write_bytes(b"---\nname: another\ndescription: test\n---\n")
        self.client.post(api + "/correction/scan")
        self.assertTrue(local.exists())
        manifest.write_bytes(manifest.read_bytes() + b"updated")
        self.client.post(api + "/correction/scan")
        self.assertTrue(local.exists())
        response = self.client.post(api + "/correction/scan")
        self.assertEqual(response.json()["errors"], [])
        self.assertFalse(local.exists())
        self.assertTrue((global_dir / "another/SKILL.md").read_bytes().endswith(b"updated"))
        self.assertEqual(self.client.get(api + "/operations").json()["entries"][0]["result"], "已统一")
        self.client.post(api + "/correction/scan")
        local.mkdir()
        manifest.write_bytes(b"---\nname: another\ndescription: conflict\n---\n")
        for _ in range(2):
            self.client.post(api + "/correction/scan")
        self.assertTrue(local.exists())
        self.assertEqual(self.client.get(api + "/operations").json()["entries"][0]["result"], "待核对")

    @patch.object(hub_cli, "locate", return_value=(8765, False))
    def test_session_without_web_backend(self, _locate):
        self.client.post("/api/skill-library/zip", content=self.skill_zip(),
                         headers={"Content-Type": "application/zip"})
        refused = urllib.error.URLError(ConnectionRefusedError())
        with patch("amh.app.app", self.client.app), patch("urllib.request.OpenerDirector.open", side_effect=refused):
            for action, enabled in (("install", True), ("disable", False), ("enable", True)):
                row = hub_cli.call("codex", action, "mcp", name="demo")
                self.assertEqual(row["enabled"], enabled)
                self.assertEqual(row["activation_mode"], "global")
                self.assertEqual(hub_cli.call("codex", "check", name="demo")["enabled"], enabled)
                self.assertEqual(hub_cli.call("workbuddy", "check", name="demo")["enabled"], enabled)
            self.assertTrue(hub_cli.call("workbuddy", "check", name="demo")["enabled"])
            self.put("/skill-activation-mode", {"mode": "independent"})
            disabled = hub_cli.call("codex", "disable", "mcp", name="demo")
            self.assertFalse(disabled["enabled"])
            self.assertEqual(disabled["activation_mode"], "independent")
            self.assertTrue(hub_cli.call("workbuddy", "check", name="demo")["enabled"])
            hub_cli.call("codex", "enable", "mcp", name="demo")
            self.assertEqual(hub_cli.call("codex", "list", query="demo")["entries"][0]["name"], "demo")
            history = hub_cli.call("codex", "history")["entries"]
            self.assertEqual([x["action"] for x in history[:5]], ["enable", "disable", "enable", "disable", "install"])
            self.assertTrue(all(x["source"] == "mcp" for x in history[:5]))
            with self.assertRaisesRegex(RuntimeError, "参数不合法"):
                hub_cli.call("codex", "enable", name="../demo")
            with self.assertRaisesRegex(RuntimeError, "绑定"):
                hub_cli.call("hermes", "check", name="demo")
            with session_owner(self.hub), self.assertRaisesRegex(RuntimeError, "占用"):
                hub_cli.call("codex", "enable", name="demo")
            self.assertTrue(hub_cli.call("codex", "check", name="demo")["enabled"])

    def test_session_real_stdio_and_cli_without_server(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        self.client.post("/api/skill-library/zip", content=self.skill_zip(),
                         headers={"Content-Type": "application/zip"})
        shutil.copytree(Path(hub_cli.__file__).parent, self.hub / "amh",
                        ignore=shutil.ignore_patterns("__pycache__"))
        args = ["-B", "-X", "utf8", str(self.hub / "amh/hub_cli.py")]
        env = dict.fromkeys(("HOME", "USERPROFILE", "TMP", "TEMP"), str(self.root))

        async def verify():
            params = StdioServerParameters(command=sys.executable, args=args + ["mcp", "--agent", "codex"],
                                           env=env, cwd=str(self.hub))
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    self.assertEqual(len((await client.list_tools()).tools), 8)
                    for tool in ("skills_install", "skills_check"):
                        result = await client.call_tool(tool, {"name": "demo"})
                        self.assertFalse(result.isError, result.content)
                        data = json.loads(result.content[0].text)
                        self.assertTrue(data["enabled"])
                        self.assertEqual(data["agent"], "codex")

        # 只占用端口，不监听，保证测试请求不会发送到正在使用的面板。
        with socket.socket() as guard:
            guard.bind(("127.0.0.1", 0))
            env["AMH_PORT"] = str(guard.getsockname()[1])
            asyncio.run(verify())
            cli = subprocess.run([sys.executable, *args, "skills", "history", "--agent", "codex"],
                                 env={**os.environ, **env}, cwd=self.hub, capture_output=True,
                                 encoding="utf-8", timeout=30)
            self.assertEqual(cli.returncode, 0, cli.stderr)
            entry = json.loads(cli.stdout)["entries"][0]
            self.assertEqual((entry["name"], entry["action"], entry["source"]), ("demo", "install", "mcp"))

    @patch.object(hub_cli, "locate", return_value=(8765, True))
    def test_session_does_not_repeat_ambiguous_requests(self, _locate):
        with patch.object(hub_cli, "local_call") as local, patch("urllib.request.OpenerDirector.open") as send:
            send.return_value = io.BytesIO(b'{"enabled":true}')
            self.assertTrue(hub_cli.call("codex", "enable", name="demo")["enabled"])
            send.return_value = io.BytesIO(b"invalid")
            with self.assertRaisesRegex(RuntimeError, "响应异常"):
                hub_cli.call("codex", "enable", name="demo")
            for exc in (urllib.error.URLError(TimeoutError()), ConnectionResetError(), http.client.BadStatusLine(""),
                        urllib.error.HTTPError("http://localhost", 409, "conflict", {}, io.BytesIO(b"{}"))):
                send.side_effect = exc
                with self.assertRaises(RuntimeError):
                    hub_cli.call("codex", "install", name="demo")
            local.assert_not_called()

    def test_skill_activation_mode_global_and_independent(self):
        api = "/api/asset-sync"
        session_api = "/api/skill-library/session"
        # 默认启用模式为全局模式
        self.assertEqual(self.client.get(api).json()["skillActivationMode"], "global")
        self.assertEqual(self.client.get(api).json()["mcpActivationMode"], "global")
        # 校验非法模式被拒绝
        self.put("/skill-activation-mode", {"mode": "invalid"}, 422)
        self.put("/mcp-activation-mode", {"mode": "invalid"}, 422)
        # 配置管理 Agent 列表，并验证更新模式与更新 visibleAgents 互不覆盖
        self.put("/agents", {"visibleAgents": ["codex", "workbuddy"]})
        self.put("/skill-activation-mode", {"mode": "independent"})
        self.put("/mcp-activation-mode", {"mode": "independent"})
        state = self.open_client().get(api).json()
        self.assertEqual(state["visibleAgents"], ["codex", "workbuddy"])
        self.assertEqual(state["skillActivationMode"], "independent")
        self.assertEqual(state["mcpActivationMode"], "independent")
        self.put("/agents", {"visibleAgents": ["codex", "workbuddy", "claude"]})
        self.assertEqual(self.open_client().get(api).json()["skillActivationMode"], "independent")
        self.assertEqual(self.open_client().get(api).json()["mcpActivationMode"], "independent")
        self.put("/mcp-activation-mode", {"mode": "global"})
        self.assertEqual(self.open_client().get(api).json()["mcpActivationMode"], "global")

        # 安装测试技能
        self.client.post("/api/skill-library/zip", content=self.skill_zip(),
                         headers={"Content-Type": "application/zip"})

        # 独立模式：仅启用 codex，不影响 workbuddy
        res = self.client.post(session_api, json={"agent": "codex", "action": "enable", "name": "demo"}).json()
        self.assertEqual(res["activation_mode"], "independent")
        self.assertEqual(res["applied_agents"], ["codex"])
        self.assertTrue(self.client.post(session_api, json={"agent": "codex", "action": "check", "name": "demo"}).json()["enabled"])
        self.assertFalse(self.client.post(session_api, json={"agent": "workbuddy", "action": "check", "name": "demo"}).json()["enabled"])

        # 切换为全局模式：启用/停用自动同步全部已绑定管理 Agent（跳过未绑定的 claude）
        self.put("/skill-activation-mode", {"mode": "global"})
        res = self.client.post(session_api, json={"agent": "codex", "action": "enable", "name": "demo"}).json()
        self.assertEqual(res["activation_mode"], "global")
        self.assertEqual(res["applied_agents"], ["codex", "workbuddy"])
        self.assertEqual(res["agent_states"], {"codex": True, "workbuddy": True})
        self.assertTrue(self.client.post(session_api, json={"agent": "workbuddy", "action": "check", "name": "demo"}).json()["enabled"])

        # 单次调用显式指定 scope=independent 时，仅停用 codex
        res = self.client.post(session_api, json={"agent": "codex", "action": "disable", "name": "demo", "scope": "independent"}).json()
        self.assertEqual(res["activation_mode"], "independent")
        self.assertFalse(self.client.post(session_api, json={"agent": "codex", "action": "check", "name": "demo"}).json()["enabled"])
        self.assertTrue(self.client.post(session_api, json={"agent": "workbuddy", "action": "check", "name": "demo"}).json()["enabled"])

        # 全局模式下停用，同步停用所有已绑定管理 Agent
        res = self.client.post(session_api, json={"agent": "codex", "action": "disable", "name": "demo"}).json()
        self.assertEqual(res["activation_mode"], "global")
        self.assertEqual(res["agent_states"], {"codex": False, "workbuddy": False})
        self.assertFalse(self.client.post(session_api, json={"agent": "workbuddy", "action": "check", "name": "demo"}).json()["enabled"])

    def test_session_remote_name_guard_and_reuse(self):
        command = {"name": "demo", "action": "install", "agent": "codex", "repo": "example/skills",
                   "manifest": "skills/demo/SKILL.md"}
        api = "/api/skill-library/session"
        with patch("amh.skill_library.get_public", return_value=self.skill_zip(prefix="example-main/skills/demo/")) as fetch:
            self.assertEqual(self.client.post(api, json={**command, "name": "wrong"}).status_code, 409)
            self.assertEqual(self.client.get("/api/skills").json(), [])
            installed = self.client.post(api, json=command)
            self.assertEqual(installed.status_code, 200, installed.text)
            self.assertTrue(installed.json()["global_master"])
            self.assertEqual(self.client.post(api, json={**command, "repo": "other/skills"}).status_code, 409)
            self.assertTrue(self.client.post(api, json=command).json()["enabled"])
            self.assertEqual(fetch.call_count, 1)
        self.assertFalse((self.codex / "skills/demo").exists())

    def test_codex_hub_approvals_survive_sync_without_leaking(self):
        config = self.codex / "config.toml"
        config.write_text('[mcp_servers.other]\ncommand = "demo"\n', encoding="utf8")
        self.post("/skill-service/codex")
        self.assertNotIn("tools", tomllib.loads(config.read_text(encoding="utf8"))["mcp_servers"]["agent-hub"])
        with config.open("a", encoding="utf8") as stream:
            stream.write('\n[mcp_servers.agent-hub.tools.skills_install]\napproval_mode = "approve"\n')
        expected = tomllib.loads(config.read_text(encoding="utf8"))
        self.assertFalse(self.post("/mcp/resync")["errors"])
        self.post("/skill-service/codex")
        self.put("/mcp/codex/agent-hub", {"enabled": False})
        self.put("/mcp/codex/agent-hub", {"enabled": True})
        self.assertEqual(tomllib.loads(config.read_text(encoding="utf8")), expected)
        self.put("/mcp/workbuddy/agent-hub", {"enabled": True})
        buddy = json.loads((self.workbuddy / "mcp.json").read_bytes())
        self.assertNotIn("tools", buddy["mcpServers"]["agent-hub"])

    def test_session_rule_idempotent_and_kept_across_prompt_changes(self):
        config = self.codex / "config.toml"
        config.write_text("# original\n", encoding="utf8")
        for _ in range(2):
            self.post("/skill-service/codex")
        prompt = self.codex / "AGENTS.md"
        self.assertEqual(prompt.read_text(encoding="utf8").count("<!-- agent-hub:skills -->"), 1)
        self.assertEqual(tomllib.loads(config.read_text(encoding="utf8"))["mcp_servers"]["agent-hub"]["args"][-1], "codex")
        self.put("/prompts/test", {"name": "示例", "content": "fixture"})
        selection = self.post("/prompts/codex/preview", {"id": "test"})
        self.put("/prompts/codex/apply", {"id": "test", "fingerprint": selection["fingerprint"]})
        self.assertIn("skills_install", prompt.read_text(encoding="utf8"))

    def shared_fixture(self, name="demo"):
        paths = []
        for root in (self.root / ".agents/skills", self.codex / "skills"):
            path = root / name / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"---\nname: {name}\ndescription: 示例\n---\n内容", encoding="utf-8")
            paths.append(path)
        return paths

    def test_managed_links_toggle_independently(self):
        shared, local = self.shared_fixture()
        local.unlink()
        claude = self.root / ".claude"
        claude.mkdir()
        self.put("/bindings/claude", {"config": str(claude)})
        with self.client:
            first = self.wait_discovery()
            for client, root in (("claude", claude), ("workbuddy", self.workbuddy)):
                self.put(f"/skills/{client}/demo", {"enabled": True})
                self.assertEqual((root / "skills/demo").resolve(), shared.parent)
            self.wait_discovery(first["finished_at"])
            self.client.post("/api/adapters/shared-skills/scan")
            copies = self.client.get("/api/skills").json()[0]["installations"]
            self.assertEqual(copies["claude"]["origin"], "agents")
            self.assertTrue(copies["workbuddy"]["linked"])
            self.put("/skills/claude/demo", {"enabled": False})
            self.assertFalse((claude / "skills/demo").exists())
            self.assertTrue((self.workbuddy / "skills/demo/SKILL.md").is_file())
            self.put("/skills/workbuddy/demo", {"enabled": False})
            self.assertTrue(shared.is_file())

    def test_hermes_nested_local_toggle_and_duplicate(self):
        hermes = self.root / ".hermes"
        for folder in ("category/nested", ".archive/hidden", "other/deep/ignored", "category/demo", "demo"):
            path = hermes / "skills" / folder
            path.mkdir(parents=True)
            (path / "SKILL.md").write_text(f"---\nname: {path.name}\ndescription: 示例\n---\n", encoding="utf8")
        shared, _ = self.shared_fixture()
        for path in ("category/demo", "demo"):
            (hermes / "skills" / path / "SKILL.md").write_bytes(shared.read_bytes())
        config = hermes / "config.yaml"
        config.write_text(f"# 保留注释\nskills:\n  external_dirs: ['{shared.parent.parent}']\n", encoding="utf8")
        self.put("/bindings/hermes", {"config": str(hermes)})
        with self.client:
            self.wait_discovery()
            rows = {x["name"]: x for x in self.client.get("/api/skills").json()}
            self.assertEqual(set(rows), {"nested", "demo"})
            self.assertEqual(rows["nested"]["path"], "category/nested/SKILL.md")
            self.assertEqual(len(rows["demo"]["installations"]["hermes"]["directories"]), 2)
            for name in rows:
                self.put(f"/skills/hermes/{name}", {"enabled": False})
            self.client.post("/api/adapters/shared-skills/scan")
            for row in self.client.get("/api/skills").json():
                self.assertFalse(row["installations"]["hermes"]["enabled"])
            self.put("/skills/hermes/nested", {"enabled": True})
            text = config.read_text(encoding="utf8")
            self.assertIn("# 保留注释", text)
            self.assertIn('disabled: ["demo"]', text)
            self.assertTrue((hermes / "skills/category/nested/SKILL.md").exists())
            self.assertTrue(shared.exists())

    def test_shared_retire_and_codex_per_path_toggle(self):
        api = "/api/adapters/shared-skills"
        shared, local = self.shared_fixture()
        config = self.codex / "config.toml"
        config.write_text("# 保留注释\nmodel = 'demo'\n", encoding="utf8")
        dsh = self.root / ".dsh"
        dsh.mkdir()
        self.put("/bindings/dsh", {"config": str(dsh)})
        original = shared.read_bytes()
        with self.client:
            self.wait_discovery()
            detail = self.client.get(api).json()["rows"]["demo"]["clients"]
            self.assertTrue(detail["codex"]["eligible"])
            self.assertEqual(detail["dsh"]["status"], "shared")
            result = self.client.post(api + "/retire/codex", json={"names": ["demo"]})
            self.assertEqual(result.status_code, 200, result.text)
            batch = self.hub / "runtime/skill-library/retired" / result.json()["batch"]
            self.assertEqual((batch / "demo/SKILL.md").read_bytes(), original)
            self.assertFalse(local.exists())
            self.assertEqual(shared.read_bytes(), original)
            self.assertEqual(len(self.client.get("/api/skill-library/backups").json()), 1)
            self.put("/skills/codex/demo", {"enabled": False})
            state = self.client.get(api).json()["rows"]["demo"]["clients"]
            self.assertFalse(state["codex"]["enabled"])
            self.assertTrue(state["dsh"]["enabled"])
            doc = tomllib.loads(config.read_text(encoding="utf8"))
            self.assertFalse(doc["skills"]["config"][0]["enabled"])
            self.assertEqual(doc["skills"]["config"][0]["path"], str(shared))
            self.put("/skills/codex/demo", {"enabled": True})
            self.assertIn("# 保留注释", config.read_text(encoding="utf8"))
            self.assertFalse(local.exists())
            self.assertEqual(shared.read_bytes(), original)

    def test_shared_dsh_and_hermes_disable_only_one_reader(self):
        api = "/api/adapters/shared-skills"
        for name in ("demo", "another"):
            shared, local = self.shared_fixture(name)
            local.unlink()
        hermes = self.root / ".hermes"
        dsh = self.root / ".dsh"
        hermes.mkdir()
        dsh.mkdir()
        config = hermes / "config.yaml"
        config.write_text("skills:\n  external_dirs:\n    - '" + str(shared.parent.parent) + "'\n", encoding="utf8")
        self.put("/bindings/hermes", {"config": str(hermes)})
        self.put("/bindings/dsh", {"config": str(dsh)})
        with self.client:
            self.wait_discovery()
            self.put("/skills/dsh/demo", {"enabled": False})
            view = self.hub / "runtime/skill-library/dsh-view/skills"
            self.assertFalse((view / "demo").exists())
            self.assertEqual((view / "another/SKILL.md").read_bytes(), shared.read_bytes())
            self.put("/skills/hermes/another", {"enabled": False})
            data = self.client.post(api + "/scan").json()
            self.assertTrue(data["dsh_private"])
            self.assertFalse(data["rows"]["demo"]["clients"]["dsh"]["enabled"])
            self.assertTrue(data["rows"]["demo"]["clients"]["codex"]["enabled"])
            self.assertTrue(data["rows"]["demo"]["clients"]["hermes"]["enabled"])
            self.assertFalse(data["rows"]["another"]["clients"]["hermes"]["enabled"])
            self.assertTrue(data["rows"]["another"]["clients"]["dsh"]["enabled"])
            self.put("/skills/dsh/demo", {"enabled": True})
            self.assertFalse(self.client.post(api + "/scan").json()["dsh_private"])
            self.assertTrue((shared.parent.parent / "demo/SKILL.md").exists())

    def test_shared_publish_is_explicit_and_reuses_global_copy(self):
        self.client.post("/api/skill-library/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        api = "/api/adapters/shared-skills"
        manifest = self.root / ".agents/skills/demo/SKILL.md"
        with self.client:
            self.wait_discovery()
            self.assertFalse(manifest.exists())
            self.assertEqual(self.client.post(api + "/publish/demo").status_code, 200)
            original = manifest.read_bytes()
            self.assertFalse((self.hub / "runtime/skill-library/skills/demo").exists())
            self.assertEqual(self.client.get("/api/skills").json()[0]["source_id"], "agents")
            self.client.post(api + "/scan")
            self.assertEqual(self.client.post(api + "/publish/demo").status_code, 409)
            self.put("/skills/codex/demo", {"enabled": True})
            self.assertFalse((self.codex / "skills/demo").exists())
            self.assertEqual(manifest.read_bytes(), original)
            self.put("/skills/workbuddy/demo", {"enabled": True})
            self.assertTrue((self.workbuddy / "skills/demo/SKILL.md").exists())
            self.put("/skills/workbuddy/demo", {"enabled": False})
            self.assertEqual(manifest.read_bytes(), original)

    def test_global_distribution_initial_scope_and_rollback(self):
        api = "/api/adapters/shared-skills"
        shared, local = self.shared_fixture("existing")
        local.unlink()
        hermes = self.root / ".hermes"
        dsh = self.root / ".dsh"
        for client, folder in (("hermes", hermes), ("dsh", dsh)):
            folder.mkdir()
            self.put("/bindings/" + client, {"config": str(folder)})
        config = hermes / "config.yaml"
        config.write_text(f"skills:\n  external_dirs: ['{shared.parent.parent}']\n", encoding="utf8")
        original = config.read_bytes()
        self.client.post("/api/skill-library/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        with self.client:
            self.wait_discovery()
            selection = {"clients": ["workbuddy"]}
            with patch("amh.app.save_yaml", side_effect=OSError("模拟登记失败")):
                result = self.client.post(api + "/publish/demo", json=selection)
                self.assertEqual(result.status_code, 500, result.text)
            self.assertFalse((shared.parent.parent / "demo").exists())
            self.assertTrue((self.hub / "runtime/skill-library/skills/demo").exists())
            self.assertFalse((self.codex / "config.toml").exists())
            self.assertFalse((dsh / "cordis.patch.yml").exists())
            self.assertEqual(config.read_bytes(), original)
            result = self.client.post(api + "/publish/demo", json=selection)
            self.assertEqual(result.status_code, 200, result.text)
            self.put("/skills/workbuddy/demo", {"enabled": True})
            rows = self.client.post(api + "/scan").json()["rows"]
            for client in ("codex", "hermes", "dsh"):
                self.assertFalse(rows["demo"]["clients"][client]["enabled"])
                self.assertTrue(rows["existing"]["clients"][client]["enabled"])
            self.assertEqual((self.workbuddy / "skills/demo").resolve(), shared.parent.parent / "demo")

    def test_global_master_update_restore_and_disabled_reader(self):
        api = "/api/skill-library"
        prefix = "fixture-main/skills/demo/"
        repo = {"repo": "demo/fixture", "branch": "main", "path": "skills"}
        claude = self.root / ".claude"
        agy = self.root / ".agy"
        for client, path in (("claude", claude), ("agy", agy)):
            path.mkdir()
            self.put("/bindings/" + client, {"config": str(path)})
        with self.client:
            self.wait_discovery()
            with patch("amh.skill_library.get_public", return_value=self.skill_zip(prefix=prefix)):
                self.client.put(api + "/repositories", json=repo)
                installed = self.client.post(api + "/install", json={**repo, "manifest": "skills/demo/SKILL.md"})
                self.assertEqual(installed.status_code, 200, installed.text)
            self.put("/skills/workbuddy/demo", {"enabled": True})
            promoted = self.client.post("/api/adapters/shared-skills/publish/demo")
            self.assertEqual(promoted.status_code, 200, promoted.text)
            self.assertEqual(promoted.json()["errors"], [])
            root = self.root / ".agents/skills/demo"
            self.assertEqual((self.workbuddy / "skills/demo").resolve(), root)
            self.put("/skills/claude/demo", {"enabled": True})
            self.put("/skills/agy/demo", {"enabled": True})
            self.put("/skills/codex/demo", {"enabled": False})
            with patch("amh.skill_library.get_public", return_value=self.skill_zip("新版", prefix=prefix)):
                self.assertIn("demo", self.client.post(api + "/updates").json()["updates"])
                self.assertEqual(self.client.put(api + "/update/demo?hub_only=true").status_code, 409)
                result = self.client.put(api + "/update/demo")
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["errors"], [])
            for folder in (root, claude / "skills/demo", self.workbuddy / "skills/demo", agy / "skills/demo"):
                self.assertEqual((folder / "references/example.txt").read_text(encoding="utf8"), "新版")
            self.assertNotEqual((agy / "skills/demo").resolve(), root)
            restore = api + "/backups/" + promoted.json()["backup"] + "/restore?replace=true"
            result = self.client.post(restore)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual((root / "references/example.txt").read_text(encoding="utf8"), "初版")
            self.assertFalse((self.hub / "runtime/skill-library/skills/demo").exists())
            shared = self.client.post("/api/adapters/shared-skills/scan").json()
            self.assertFalse(shared["rows"]["demo"]["clients"]["codex"]["enabled"])
            self.assertEqual(self.client.get("/api/skills").json()[0]["source_id"], "agents")

    def test_global_restore_keeps_actual_directory_and_rolls_back(self):
        api = "/api/skill-library"
        root = self.root / ".agents/skills/alias"
        root.mkdir(parents=True)
        manifest = root / "SKILL.md"
        original = b"---\nname: demo\ndescription: sample\n---\n"
        manifest.write_bytes(original)
        with self.client:
            self.wait_discovery()
            backup = self.client.get(api + "/backups").json()[0]["id"]
            restore = api + "/backups/" + backup + "/restore?replace=true"
            manifest.write_bytes(original + b"modified")
            with patch("amh.app.save_yaml", side_effect=OSError("模拟登记失败")):
                self.assertEqual(self.client.post(restore).status_code, 500)
            self.assertEqual(manifest.read_bytes(), original + b"modified")
            self.assertEqual(self.client.post(restore).status_code, 200)
            self.assertEqual(manifest.read_bytes(), original)
            self.assertFalse((root.parent / "demo").exists())
            self.assertEqual(self.client.get("/api/skills").json()[0]["path"], "alias/SKILL.md")

    def test_shared_conflict_blocks_entire_batch(self):
        shared, local = self.shared_fixture()
        _, conflict = self.shared_fixture("other")
        conflict.write_bytes(conflict.read_bytes() + b"changed")
        api = "/api/adapters/shared-skills"
        with self.client:
            self.wait_discovery()
            rows = self.client.get(api).json()["rows"]
            self.assertEqual(rows["other"]["clients"]["codex"]["status"], "conflict")
            result = self.client.post(api + "/retire/codex", json={"names": ["demo", "other"]})
            self.assertEqual(result.status_code, 409, result.text)
            self.assertEqual(shared.read_bytes(), local.read_bytes())
            self.assertTrue(conflict.exists())

    def test_shared_retire_rolls_back_after_registry_failure(self):
        api = "/api/adapters/shared-skills"
        shared, local = self.shared_fixture()
        shared.unlink()
        with self.client:
            self.wait_discovery()
            shared.write_bytes(local.read_bytes())
            cache = local.parent / "__pycache__/demo.pyc"
            cache.parent.mkdir()
            cache.write_bytes(b"cache")
            report = self.client.post(api + "/scan").json()
            self.assertEqual(report["rows"]["demo"]["clients"]["codex"]["status"], "cache")
            with patch("amh.app.save_yaml", side_effect=OSError("test")):
                result = self.client.post(api + "/retire/codex", json={"names": ["demo"]})
            self.assertEqual(result.status_code, 500)
            self.assertTrue(cache.exists())
            self.assertTrue(local.exists())
            self.assertEqual(self.client.get("/api/skills").json()[0]["source_id"], "client-codex")

    def test_missing_name_shared_and_client_backup_roundtrip(self):
        api = "/api/skill-library"
        original = "---\ndescription: 示例说明\n---\n# 示例\n".encode()
        files = [base / "demo/SKILL.md" for base in (self.root / ".agents/skills", self.codex / "skills")]
        for path in files:
            path.parent.mkdir(parents=True)
            path.write_bytes(original)
        with self.client:
            status = self.wait_discovery()["skills"]
            self.assertEqual(status, {"added": 1, "conflicts": [], "errors": []})
            rows = self.client.get("/api/skills").json()
            self.assertEqual([row["name"] for row in rows], ["demo"])
            self.assertEqual(rows[0]["installations"]["codex"]["status"], "matching")
            backups = self.client.get(api + "/backups").json()
            self.assertEqual(len(backups), 1)
            archive = self.client.get(api + "/backups/" + backups[0]["id"] + "/download").content
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                self.assertEqual(z.read("SKILL.md"), original)
            with patch("amh.skill_library.generate_notes", return_value={}) as draft:
                self.assertEqual(self.client.post(api + "/notes/demo/generate").status_code, 200)
                draft.assert_called_once_with("demo", "示例说明", original.decode())
            result = self.client.post(api + "/uninstall/demo").json()
            restored = self.client.post(api + "/recycle/" + result["recycled"] + "/restore")
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertFalse((self.hub / "runtime/skill-library/skills/demo").exists())
            self.assertEqual(self.client.get("/api/skills").json()[0]["source_id"], "agents")
            for path in files:
                self.assertEqual(path.read_bytes(), original)

    def test_missing_name_different_shared_copy_stays_conflicted(self):
        for i, base in enumerate((self.root / ".agents/skills", self.codex / "skills")):
            path = base / "demo/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"---\ndescription: 示例\n---\n版本 {i}", encoding="utf-8")
        with self.client:
            status = self.wait_discovery()["skills"]
            self.assertEqual(status, {"added": 0, "conflicts": ["demo"], "errors": []})
            self.assertEqual(self.client.get("/api/skills").json(), [])

    def test_origin_can_pin_official_release_without_changing_client(self):
        api = "/api/skill-library"
        path = self.codex / "skills/demo/SKILL.md"
        path.parent.mkdir(parents=True)
        original = "---\ndescription: 示例说明\n---\n".encode()
        path.write_bytes(original)
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr("release/clis/demo/SKILL.md", original)
        with self.client:
            self.wait_discovery()
            self.client.put(api + "/repositories/credential", json={"token": ""})
            with patch("amh.skill_library.get_public", return_value=stream.getvalue()) as fetch:
                entry = {"repo": "example/tools", "branch": "refs/tags/v1.2.3", "path": "clis/demo/SKILL.md"}
                result = self.client.put(api + "/origin/demo", json=entry)
                self.assertEqual(result.json(), {"matched": True})
                self.assertEqual(fetch.call_args.args[0], "https://codeload.github.com/example/tools/zip/refs/tags/v1.2.3")
                self.assertEqual(self.client.get(api + "/diff/demo").json()["files"], [])
                self.assertEqual(self.client.post(api + "/updates").json(), {"updates": {}, "dirty": {}, "errors": []})
                self.assertEqual(fetch.call_args.args[0], "https://codeload.github.com/example/tools/zip/refs/tags/v1.2.3")
                self.assertEqual(path.read_bytes(), original)

    def test_missing_name_zip_requires_valid_parent_and_preserves_explicit_fields(self):
        api = "/api/skill-library/zip"
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.comment = b'{"name":"ignored"}'
            for directory, extra in (("", ""), ("skills/valid/", ""), ("Invalid Name/", ""),
                                     ("empty/", "name: null\n"), ("bad/", "name: false\n"),
                                     ("another/", "name: explicit\n")):
                z.writestr(directory + "SKILL.md", f"---\n{extra}description: 示例\n---\n")
            z.writestr("no-description/SKILL.md", "---\nversion: 1\n---\n")
        response = self.client.post(api, content=stream.getvalue(), headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertCountEqual(response.json()["installed"], ["valid", "explicit"])

    def test_archive_lifecycle_only_explicit_delete_recycles(self):
        api = "/api/skill-library"
        store = self.hub / "runtime/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        with self.client:
            previous = self.wait_discovery()["finished_at"]
            self.assertFalse(list(store.glob("*/*.zip")))
            self.assertFalse(self.client.post(api + "/snapshots", json={"names": ["demo"]}).json()["saved"])
            self.put("/skills/codex/demo", {"enabled": True})
            previous = self.wait_discovery(previous)["finished_at"]
            backups = self.client.get(api + "/backups").json()
            self.assertEqual(len(backups), 1)
            archive = backups[0]["id"] + ".zip"
            self.assertTrue((store / "backups" / archive).exists())
            self.client.post(api + "/snapshots", json={"names": ["demo"]})
            self.assertEqual(self.client.get(api + "/backups").json(), backups)
            self.put("/skills/codex/demo", {"enabled": False})
            previous = self.wait_discovery(previous)["finished_at"]
            self.assertEqual(self.client.get(api + "/backups").json(), [])
            self.assertEqual(self.client.get(api + "/backups?history=true").json(), backups)
            self.assertTrue((store / "inactive" / archive).exists())
            self.assertTrue((store / "skills/demo/SKILL.md").is_file())
            self.assertEqual(self.client.get(api + "/recycle").json(), [])
            self.put("/skills/workbuddy/demo", {"enabled": True})
            self.wait_discovery(previous)
            self.assertEqual(self.client.get(api + "/backups").json(), backups)
            self.assertFalse((store / "inactive" / archive).exists())
            (store / "skills/demo/SKILL.md").write_bytes((store / "skills/demo/SKILL.md").read_bytes() + b"v2")
            result = self.client.post(api + "/uninstall/demo")
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(len(self.client.get(api + "/recycle").json()), 2)
            self.assertEqual(len(list((store / "recycle").glob("*.zip"))), 2)
            self.assertFalse(list((store / "backups").glob("*.zip")))
            self.assertTrue((store / "recycle" / archive).exists())
            restored = self.client.post(api + "/recycle/" + result.json()["recycled"] + "/restore")
            self.assertEqual(restored.status_code, 200, restored.text)
            self.assertTrue((store / "inactive" / archive).exists())
            self.assertFalse(list((store / "recycle").glob("*.zip")))
            self.assertFalse((self.workbuddy / "skills/demo").exists())

    def test_migrate_legacy_archives_by_explicit_deletion_and_digest(self):
        api = "/api/skill-library"
        store = self.hub / "runtime/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        result = self.client.post(api + "/uninstall/demo").json()
        old = store / "backups"
        old.mkdir(exist_ok=True)
        path = old / (result["recycled"] + ".zip")
        (store / "recycle" / path.name).rename(path)
        for i, name in enumerate(("demo", "unknown")):
            other = old / (str(i) * 32 + ".zip")
            other.write_bytes(path.read_bytes())
            with zipfile.ZipFile(other, "a") as archive:
                item = json.loads(archive.comment)
                archive.comment = json.dumps({**item, "id": other.stem, "name": name}).encode()
        with self.client:
            self.wait_discovery()
            self.assertEqual(len(self.client.get(api + "/recycle").json()), 1)
            self.assertTrue((store / "inactive" / other.name).exists())
            self.assertFalse(list(old.glob("*.zip")))
            self.assertEqual(len(list((store / "recycle").glob("*.zip"))), 1)

    def test_discovery_preserves_distinct_client_versions_read_only(self):
        api = "/api/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        paths = {}
        for root in (self.codex, self.workbuddy):
            path = root / "skills/demo/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("---\nname: demo\ndescription: 示例\n---\n客户端", encoding="utf-8")
            paths[path] = (path.read_bytes(), path.stat().st_mtime_ns)
        with self.client:
            self.wait_discovery()
            backups = self.client.get(api + "/backups").json()
            self.assertEqual(len(backups), 2)
            self.assertEqual(len({item["digest"] for item in backups}), 2)
            for path, original in paths.items():
                self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), original)

    def test_notes_usage_and_manual_backup(self):
        api = "/api/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        notes = {"definition": "定义", "usage": "步骤", "project": "示例", "mine": True,
                 "category": "项目", "subcategory": "示例"}
        self.assertIn("初版", self.client.get(api + "/notes/demo").json()["markdown"])
        self.assertEqual(self.client.put(api + "/notes/demo", json=notes).status_code, 200)
        self.assertEqual(self.client.put(api + "/notes/demo", json=notes).status_code, 409)
        for count in (1, 2):
            self.assertEqual(self.client.post(api + "/usage/demo").json()["count"], count)
        self.put("/skills/codex/demo", {"enabled": True})
        response = self.client.post(api + "/snapshots", json={"names": ["demo", "missing"]}).json()
        self.assertEqual(len(response["errors"]), 1)
        backup = api + "/backups/" + response["saved"][0]
        archive = self.client.get(backup + "/download").content
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            self.assertEqual(package.read("references/example.txt").decode(), "初版")
        self.client.post(api + "/uninstall/demo")
        self.assertEqual(self.client.post(backup + "/restore").status_code, 404)
        self.assertEqual(self.client.post(api + "/recycle/" + response["saved"][0] + "/restore").status_code, 200)
        reopened = self.open_client().get(api).json()
        self.assertEqual(reopened["notes"]["demo"]["subcategory"], "示例")
        self.assertEqual(reopened["usage"]["demo"]["count"], 2)
        self.assertEqual((Path(reopened["storage"]) / "demo/references/example.txt").read_text(encoding="utf-8"), "初版")

    def test_remote_skill_discovery_update_and_storage_relocation(self):
        api = "/api/skill-library"
        path = "fixture-main/skills/demo/"
        origin = {"repo": "demo/fixture", "branch": "main", "path": "skills"}
        with patch("amh.skill_library.get_public", return_value=self.skill_zip(prefix=path)):
            added = self.client.put(api + "/repositories", json=origin)
            self.assertEqual(added.json()["count"], 1)
            payload = {**origin, "manifest": "skills/demo/SKILL.md"}
            response = self.client.post(api + "/install", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
        self.put("/skills/codex/demo", {"enabled": True})
        with patch("amh.skill_library.get_public", return_value=self.skill_zip("新版", prefix=path)):
            self.assertIn("demo", self.client.post(api + "/updates").json()["updates"])
            response = self.client.put(api + "/update/demo")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["errors"], [])
        synced = self.codex / "skills" / "demo" / "references" / "example.txt"
        self.assertEqual(synced.read_text(encoding="utf-8"), "新版")
        alternate = self.root / "Shared Skills"
        moved = self.client.put(api + "/storage", json={"path": str(alternate), "method": "auto"})
        self.assertEqual(moved.status_code, 200, moved.text)
        self.assertEqual(moved.json()["errors"], [])
        self.assertTrue((alternate / "demo" / "SKILL.md").is_file())
        self.assertEqual(synced.read_text(encoding="utf-8"), "新版")
        self.put("/skills/codex/demo", {"enabled": False})
        self.assertFalse(synced.exists())
        self.assertTrue((alternate / "demo" / "SKILL.md").is_file())

    def test_disable_observed_copy_keeps_primary(self):
        primary = self.codex / "skills/demo/SKILL.md"
        secondary = self.workbuddy / "skills/another-directory/SKILL.md"
        for path in (primary, secondary):
            path.parent.mkdir(parents=True)
            path.write_text("---\nname: demo\ndescription: 示例\n---\n", encoding="utf-8")
        with self.client:
            self.wait_discovery()
            result = self.client.post("/api/skill-library/native/workbuddy/demo/disable")
            self.assertEqual(result.status_code, 200, result.text)
            self.assertFalse(secondary.parent.exists())
            self.assertTrue(primary.is_file())
            self.assertTrue(result.json()["backup"])
            record = self.client.get("/api/skills").json()[0]
            self.assertNotIn("workbuddy", record["installations"])
            self.assertEqual(record["source_id"], "client-codex")

    def test_native_update_creates_hub_copy_and_keeps_original(self):
        api = "/api/skill-library"
        native = self.codex / "skills/demo"
        native.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(self.skill_zip())) as package:
            for item in package.namelist():
                target = native / item.removeprefix("demo/")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(package.read(item))
        original = (native / "SKILL.md").read_bytes()
        with self.client:
            self.wait_discovery()
            with patch("amh.skill_library.get_public", return_value=self.skill_zip(prefix="main/demo/")):
                linked = self.client.put(api + "/origin/demo", json={"repo": "example/skills"})
                self.assertTrue(linked.json()["matched"], linked.text)
            with patch("amh.skill_library.get_public", return_value=self.skill_zip("新版", prefix="main/demo/")):
                preview = self.client.post(api + "/updates").json()
                self.assertIn("demo", preview["updates"])
                previous = self.client.get("/api/discovery/status").json()["finished_at"]
                response = self.client.put(api + "/update/demo")
                self.assertEqual(response.status_code, 200, response.text)
            target = Path(self.client.get(api).json()["storage"]) / "demo/SKILL.md"
            self.assertIn("新版", target.read_text(encoding="utf-8"))
            self.assertEqual((native / "SKILL.md").read_bytes(), original)
            self.wait_discovery(previous)
            self.assertEqual(len(self.client.get(api + "/backups").json()), 2)

    def test_cc_switch_wal_snapshot_and_read_only_import(self):
        import sqlite3
        from contextlib import closing

        source = self.root / ".cc-switch"
        source.mkdir()
        self.client.post("/api/skill-library/zip", content=self.skill_zip(),
                         headers={"Content-Type": "application/zip"})
        url = "/api/skill-library/cc-switch"
        with closing(sqlite3.connect(source / "cc-switch.db")) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("CREATE TABLE skills (id, name, directory, repo_owner, repo_name, repo_branch, "
                       "readme_url, enabled_codex)")
            db.execute("INSERT INTO skills VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
                "demo:skill", "demo", "demo", "owner", "repo", "main",
                "https://github.com/owner/repo/blob/main/demo/SKILL.md", 1,
            ))
            db.commit()
            files = {p: p.read_bytes() for p in source.glob("*.db*")}
            with patch("amh.cc_switch_import.Path.home", return_value=self.root):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, response.text)
                preview = response.json()
                self.assertEqual(preview["rows"][0]["status"], "candidate")
                payload = {"fingerprint": preview["fingerprint"], "ids": ["demo:skill"]}
                self.assertEqual(self.client.post(url, json=payload).json(), {"imported": 1})
                self.assertEqual(self.client.post(url, json=payload).status_code, 409)
            self.assertEqual({p: p.read_bytes() for p in files}, files)
            self.assertEqual(self.client.get("/api/asset-sync").json()["skills"], {})
            self.assertEqual(self.client.get("/api/skill-library").json()["packages"]["demo"]["repo"], "owner/repo")

    def test_scan_tracks_identical_client_copies_and_drift(self):
        codex = self.codex / "skills/demo"
        work = self.workbuddy / "skills/demo"
        for folder in (codex, work):
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("---\nname: demo\ndescription: 示例\n---\n", encoding="utf8")
        with self.client:
            first = self.wait_discovery()
            rows = self.client.get("/api/skills").json()
            self.assertEqual(len(rows), 1)
            self.assertEqual({c["status"] for c in rows[0]["installations"].values()}, {"primary", "matching"})
            (work / "extra.md").write_text("客户端本地改动", encoding="utf8")
            (codex / "extra.md").write_text("客户端原有文件", encoding="utf8")
            self.put("/bindings/codex", {"config": str(self.codex)})
            self.wait_discovery(first["finished_at"])
            copies = self.client.get("/api/skills").json()[0]["installations"]
            self.assertIn("different", {c["status"] for c in copies.values()})

    def test_detach_repository_keeps_local_skill(self):
        api = "/api/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        file = Path(self.client.get(api).json()["storage"]) / "demo/SKILL.md"
        original = file.read_bytes()
        url = api + "/origin/demo"
        with patch("amh.skill_library.get_public", return_value=self.skill_zip("新版", prefix="main/demo/")):
            self.assertEqual(self.client.put(url, json={"repo": "group/example"}).status_code, 200)
        source = self.client.get(api).json()["packages"]["demo"]
        self.assertEqual(self.client.request("DELETE", url, json={}).status_code, 409)
        self.assertEqual(self.client.request("DELETE", url, json=source).status_code, 200)
        data = self.client.get(api).json()
        for key in ("packages", "updates", "dirty"):
            self.assertNotIn("demo", data.get(key, {}))
        self.assertEqual(original, file.read_bytes())

    def test_link_preview_guard_and_rollback(self):
        api = "/api/skill-library"
        self.client.post(api + "/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        root = Path(self.client.get(api).json()["storage"]) / "demo"
        (root / ".sample-origin.json").write_text('{"collection": "sample"}', encoding="utf-8")
        self.assertEqual(self.client.get(api).json()["projects"]["demo"], "sample")
        manifest = root / "SKILL.md"
        manifest.write_text(manifest.read_text(encoding="utf-8").replace(
            "name: demo", "name: demo\nhomepage: https://github.com/group/example"), encoding="utf-8")
        self.assertEqual(self.client.get(api + "/origins").json()["hints"][0]["repo"], "group/example")
        before = manifest.read_bytes()
        with patch("amh.skill_library.get_public", return_value=self.skill_zip("新版", prefix="main/demo/")):
            linked = self.client.put(api + "/origin/demo", json={"repo": "group/example"})
            self.assertFalse(linked.json()["matched"])
            self.client.post(api + "/updates?repo=group/other")
            self.assertIn("demo", self.client.get(api).json()["updates"])
            check = self.client.post(api + "/updates?repo=group/example").json()
            self.assertIn("demo", check["dirty"])
            self.assertEqual(self.client.put(api + "/update/demo").status_code, 409)
            preview = self.client.get(api + "/diff/demo").json()
            self.assertIn("新版", preview["diff"])
            self.assertIn(".sample-origin.json", preview["files"])
            params = {"replace_local": preview["local"], "expected": preview["remote"]}
            manifest.write_bytes(before + b"changed")
            self.assertEqual(self.client.put(api + "/update/demo", params=params).status_code, 409)
            manifest.write_bytes(before)
            self.assertEqual(self.client.put(api + "/update/demo", params=params).status_code, 200)
        self.assertEqual(self.client.get(api + "/backups").json(), [])
        backup = self.client.get(api + "/backups?history=true").json()[0]["id"]
        restore = api + "/backups/" + backup + "/restore"
        self.assertEqual(self.client.post(restore).status_code, 409)
        self.assertEqual(self.client.post(restore + "?replace=true").status_code, 200)
        self.assertEqual(before, manifest.read_bytes())
        self.assertEqual(len(self.client.get(api + "/backups?history=true").json()), 2)

    def test_disable_and_reenable_native_skill_using_managed_copy(self):
        manifest = self.codex / "skills" / "source-folder" / "SKILL.md"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("---\nname: demo\ndescription: 本机样例\n---\n", encoding="utf-8")
        original = manifest.read_bytes()
        with self.client:
            self.wait_discovery()
            result = self.client.post("/api/skill-library/native/codex/demo/disable")
            self.assertEqual(result.status_code, 200, result.text)
            self.assertFalse(manifest.exists())
            self.put("/skills/codex/demo", {"enabled": True})
            self.assertEqual((self.codex / "skills" / "demo" / "SKILL.md").read_bytes(), original)

    def test_mcp_cross_client_sync_strips_client_metadata_and_guards_auth_fields(self):
        agy = self.root / ".gemini" / "config"
        agy.mkdir(parents=True)
        self.put("/bindings/agy", {"config": str(agy)})
        self.put("/mcp/node_repl", {
            "native": "codex",
            "config": {
                "command": "node",
                "args": ["-v"],
                "env": {"DEMO": "1"},
                "env_vars": ["PATH"],
                "startup_timeout_sec": 20,
            },
        })
        self.put("/mcp/codex/node_repl", {"enabled": True})
        self.put("/mcp/agy/node_repl", {"enabled": True})
        self.put("/mcp/workbuddy/node_repl", {"enabled": True})

        codex_entry = tomllib.loads((self.codex / "config.toml").read_text(encoding="utf-8"))["mcp_servers"]["node_repl"]
        self.assertEqual(codex_entry["startup_timeout_sec"], 20)
        self.assertEqual(codex_entry["env_vars"], ["PATH"])

        agy_entry = json.loads((agy / "mcp_config.json").read_text(encoding="utf-8"))["mcpServers"]["node_repl"]
        self.assertEqual(agy_entry["command"], "node")
        self.assertEqual(agy_entry["args"], ["-v"])
        self.assertEqual(agy_entry["env"], {"DEMO": "1"})
        self.assertNotIn("startup_timeout_sec", agy_entry)
        self.assertNotIn("env_vars", agy_entry)
        self.assertIs(agy_entry["disabled"], False)

        # 含无法跨客户端转换的认证字段时仍拒绝跨端下发，但允许下发回原客户端
        self.put("/mcp/secure_http", {
            "native": "codex",
            "config": {"url": "https://example.com/mcp", "bearer_token_env_var": "DEMO_TOKEN"},
        })
        self.put("/mcp/codex/secure_http", {"enabled": True})
        self.put("/mcp/agy/secure_http", {"enabled": True}, 422)

    def test_mcp_paste_formats_live_matrix_and_edit_synchronization(self):
        pasted = self.post("/mcp/parse", {"text": '[mcp_servers.demo]\ncommand = "fixture"\n'})
        self.assertEqual(pasted["entries"][0]["native"], "codex")
        pasted = self.post("/mcp/parse", {"text": '{"mcp":{"demo":{"type":"local","command":["fixture","-v"]}}}'})
        self.assertEqual(pasted["entries"][0]["config"]["args"], ["-v"])
        self.put("/mcp/demo", {"config": {"command": "fixture"}, "label": "示例", "tags": ["示例"]})
        for client in ("codex", "workbuddy"):
            self.put(f"/mcp/{client}/demo", {"enabled": True})
        self.put("/mcp/demo", {"config": {"command": "updated"}, "label": "已更新", "sync_active": True})
        state = self.client.get("/api/asset-sync").json()
        self.assertEqual(state["mcp_live"], {"codex": ["demo"], "workbuddy": ["demo"]})
        self.assertIn('command = "updated"', (self.codex / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((self.workbuddy / "mcp.json").read_bytes())["mcpServers"]["demo"]["command"], "updated")

    def test_prompt_app_library_applied_edit_and_external_content_recovery(self):
        target = self.codex / "AGENTS.md"
        target.write_bytes(b"# original\n")
        self.put("/prompts/demo", {"name": "Codex 示例", "content": "# A", "client": "codex"})
        self.post("/prompts/workbuddy/preview", {"id": "demo"}, 409)
        preview = self.post("/prompts/codex/preview", {"id": "demo"})
        self.put("/prompts/codex/apply", {"id": "demo", "fingerprint": preview["fingerprint"]})
        self.put("/prompts/demo", {"name": "Codex 示例", "content": "# B", "client": "codex", "sync_active": True})
        self.assertEqual(target.read_bytes(), b"# B")
        target.write_bytes(b"# external\n")
        self.assertEqual(self.post("/prompts/codex/inspect")["size"], len(b"# external\n"))
        entries = self.client.get("/api/asset-sync").json()["prompts"]
        self.assertEqual(entries["demo"]["content"], "# external\n")
        self.assertTrue(any(item["content"] == "# original\n" for item in entries.values()))
        preview = self.post("/prompts/codex/preview", {"id": None})
        self.put("/prompts/codex/apply", {"id": None, "fingerprint": preview["fingerprint"]})
        self.assertEqual(target.read_bytes(), b"# original\n")

    def test_startup_discovers_assets_and_excludes_manually_removed_entries(self):
        manifest = self.codex / "skills" / "auto-demo" / "SKILL.md"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("---\nname: auto-demo\ndescription: 示例\n---\n", encoding="utf-8")
        mcp = self.codex / "config.toml"
        contents = b'[mcp_servers.auto-demo]\ncommand = "fixture"\n'
        mcp.write_bytes(contents)
        with patch("amh.app.DISCOVERY_INTERVAL", 0.3), self.client:
            status = self.wait_discovery()
            self.assertEqual(status["skills"]["added"], 1)
            self.assertEqual(status["mcp"]["added"], 1)
            self.assertEqual(self.client.get("/api/skills").json()[0]["source_id"], "client-codex")
            self.assertEqual(self.client.get("/api/asset-sync").json()["mcp"]["auto-demo"]["native"], "codex")
            self.assertEqual(self.client.delete("/api/skills/auto-demo").status_code, 204)
            self.assertEqual(self.client.delete("/api/asset-sync/mcp/auto-demo").status_code, 204)
            self.wait_discovery(previous=status["finished_at"])
            self.assertEqual(self.client.get("/api/skills").json(), [])
            self.assertEqual(self.client.get("/api/asset-sync").json()["mcp"], {})
            self.assertEqual(mcp.read_bytes(), contents)
            self.assertTrue(manifest.is_file())
            self.assertEqual(self.post("/mcp/import/codex")["imported"], ["auto-demo"])

    def test_new_source_triggers_scan_and_conflicting_servers_stay_unregistered(self):
        (self.codex / "config.toml").write_text('[mcp_servers.shared]\ncommand = "one"\n', encoding="utf-8")
        (self.workbuddy / "mcp.json").write_text(
            '{"mcpServers":{"shared":{"command":"two"},"buddy-only":{"command":"fixture"}}}', encoding="utf-8",
        )
        source = self.root / "Source"
        skill = source / "automatic"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: automatic\ndescription: 示例\n---\n", encoding="utf-8")
        with self.client:
            status = self.wait_discovery()
            self.assertEqual(status["mcp"]["conflicts"], ["shared"])
            self.assertEqual(set(self.client.get("/api/asset-sync").json()["mcp"]), {"buddy-only"})
            self.assertEqual(self.client.put("/api/skill-sources/local-demo", json={
                "label": "示例", "path": str(source),
            }).status_code, 200)
            self.assertEqual(self.wait_discovery(previous=status["finished_at"])["skills"]["added"], 1)

    def test_skills_lifecycle_and_external_changes(self):
        source = self.root / "sources"
        skill = source / "fixture"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo\ndescription: 示例\n---\n", encoding="utf-8")
        resources = skill / "references"
        resources.mkdir()
        (resources / "example.txt").write_text("示例", encoding="utf-8")
        self.assertEqual(self.client.put("/api/skill-sources/demo", json={
            "label": "示例目录", "path": str(source),
        }).status_code, 200)
        scan = self.client.post("/api/skill-sources/scan", json={"source_ids": ["demo"]}).json()
        candidate = scan["candidates"][0]
        selection = {key: candidate[key] for key in ("source_id", "directory", "fingerprint")}
        self.assertEqual(self.client.post("/api/skills", json={"selections": [selection]}).status_code, 201)
        occupied = self.codex / "skills" / "demo"
        occupied.mkdir(parents=True)
        self.put("/skills/codex/demo", {"enabled": True}, 409)
        self.assertTrue(occupied.is_dir())
        occupied.rmdir()
        for client, root in (("codex", self.codex), ("workbuddy", self.workbuddy)):
            self.put(f"/skills/{client}/demo", {"enabled": True})
            copied = root / "skills" / "demo" / "references" / "example.txt"
            self.assertEqual(copied.read_text(encoding="utf-8"), "示例")
        self.client = self.open_client()
        self.assertEqual(self.client.get("/api/asset-sync").json()["skills"]["codex"], ["demo"])
        self.assertEqual(self.client.delete("/api/skills/demo").status_code, 409)
        copied.write_text("外部修改", encoding="utf-8")
        self.put("/skills/workbuddy/demo", {"enabled": False}, 409)
        self.assertEqual(copied.read_text(encoding="utf-8"), "外部修改")
        copied.write_text("示例", encoding="utf-8")
        for client, root in (("codex", self.codex), ("workbuddy", self.workbuddy)):
            self.put(f"/skills/{client}/demo", {"enabled": False})
            self.assertFalse((root / "skills" / "demo").exists())
        self.assertTrue((resources / "example.txt").exists())
        self.assertEqual(self.client.delete("/api/skills/demo").status_code, 204)

    def test_mcp_import_update_disable_and_keep_surrounding_settings(self):
        codex_file = self.codex / "config.toml"
        codex_file.write_text(
            '# 保留注释\nmodel = "fixture"\n\n[mcp_servers.existing]\ncommand = "fixture"\nenabled = false\n',
            encoding="utf-8",
        )
        buddy_file = self.workbuddy / "mcp.json"
        buddy_file.write_text('{"other":true,"mcpServers":{"independent":{"command":"fixture"}}}', encoding="utf-8")
        self.assertEqual(self.post("/mcp/import/codex")["imported"], ["existing"])
        self.put("/mcp/codex/existing", {"enabled": True})
        original = tomllib.loads(codex_file.read_text(encoding="utf-8"))
        self.assertTrue(original["mcp_servers"]["existing"]["enabled"])
        self.put("/mcp/demo", {"config": {"url": "https://example.invalid/mcp", "headers": {"X-Demo": "fixture"}}})
        for client in ("codex", "workbuddy"):
            self.put(f"/mcp/{client}/demo", {"enabled": True})
        codex_text = codex_file.read_text(encoding="utf-8")
        self.assertIn("# 保留注释", codex_text)
        self.assertEqual(tomllib.loads(codex_text)["mcp_servers"]["demo"]["http_headers"], {"X-Demo": "fixture"})
        buddy_document = json.loads(buddy_file.read_bytes())
        self.assertEqual(buddy_document["mcpServers"]["demo"]["type"], "http")
        buddy_document["mcpServers"]["demo"]["url"] = "https://example.invalid/changed"
        buddy_file.write_text(json.dumps(buddy_document), encoding="utf-8")
        self.put("/mcp/workbuddy/demo", {"enabled": False}, 409)
        self.assertEqual(json.loads(buddy_file.read_bytes()), buddy_document)
        self.put("/mcp/codex/demo", {"enabled": False})
        self.assertEqual(tomllib.loads(codex_file.read_text(encoding="utf-8")), original)

    def test_workbuddy_legacy_file_and_ambiguous_file_names(self):
        legacy = self.workbuddy / ".mcp.json"
        legacy.write_text('{"mcpServers":{}}', encoding="utf-8")
        self.put("/mcp/demo", {"config": {"command": "fixture"}})
        self.put("/mcp/workbuddy/demo", {"enabled": True})
        before = legacy.read_bytes()
        self.assertEqual(json.loads(before)["mcpServers"]["demo"]["command"], "fixture")
        current = self.workbuddy / "mcp.json"
        current.write_text("{}", encoding="utf-8")
        self.put("/mcp/workbuddy/demo", {"enabled": False}, 409)
        self.assertEqual(legacy.read_bytes(), before)
        self.assertEqual(current.read_bytes(), b"{}")

    def test_prompt_preview_staleness_switch_and_restore_exact_original(self):
        target = self.project / "AGENTS.md"
        original = b"\xef\xbb\xbf# original\r\n"
        target.write_bytes(original)
        self.put("/prompts/one", {"name": "预设一", "content": "# 第一个\n"})
        self.put("/prompts/two", {"name": "预设二", "content": "# 第二个\n"})
        self.assertEqual(self.client.get("/api/asset-sync/prompts/import/workbuddy").json()["content"], "# original\r\n")
        preview = self.post("/prompts/workbuddy/preview", {"id": "one"})
        self.assertEqual(target.read_bytes(), original)
        target.write_bytes(b"# changed\n")
        self.put("/prompts/workbuddy/apply", {"id": "one", "fingerprint": preview["fingerprint"]}, 409)
        target.write_bytes(original)
        for id, text in (("one", "# 第一个\n"), ("two", "# 第二个\n"), (None, "# original\r\n")):
            preview = self.post("/prompts/workbuddy/preview", {"id": id})
            self.put("/prompts/workbuddy/apply", {"id": id, "fingerprint": preview["fingerprint"]})
            self.assertEqual(preview["after"], text)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual([file.read_bytes() for file in self.project.glob(".amh-AGENTS-*.bak")], [original])
        self.assertFalse((self.workbuddy / "AGENTS.md").exists())
        for id in ("one", None):
            preview = self.post("/prompts/codex/preview", {"id": id})
            self.put("/prompts/codex/apply", {"id": id, "fingerprint": preview["fingerprint"]})
        self.assertFalse((self.codex / "AGENTS.md").exists())

    def test_client_rollback_when_state_write_fails(self):
        target = self.codex / "config.toml"
        original = b'model = "fixture"\n'
        target.write_bytes(original)
        self.put("/mcp/demo", {"config": {"command": "fixture"}})
        self.client = self.open_client(raise_server_exceptions=False)

        def fail_state(path, contents):
            if path.name == "asset-sync.local.json":
                raise PermissionError("模拟无法写入同步状态")
            return write_file(path, contents)

        with patch("amh.asset_sync.write_file", side_effect=fail_state):
            response = self.client.put("/api/asset-sync/mcp/codex/demo", json={"enabled": True})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(self.client.get("/api/asset-sync").json()["mcp_applied"], {})

    def test_default_binding_can_sync_skills(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.codex)}):
            self.put("/bindings/codex", {"mode": "auto", "config": str(self.codex)})
        self.assertEqual(self.client.get("/api/asset-sync").json()["scan_only"], [])
        self.client.post("/api/skill-library/zip", content=self.skill_zip(), headers={"Content-Type": "application/zip"})
        self.put("/skills/codex/demo", {"enabled": True})
        self.assertTrue((self.codex / "skills/demo/SKILL.md").is_file())
        self.put("/skills/codex/demo", {"enabled": False})

    def test_scan_profiles_and_user_memory(self):
        home = self.root / "profile"
        dsh = home / ".dsh/profiles/desktop"
        agy = home / ".gemini/config"
        work = home / ".workbuddy"
        for folder in (dsh, agy, work):
            folder.mkdir(parents=True)
        (dsh / "cordis.patch.yml").write_text("[]", encoding="utf-8")
        (agy / "mcp_config.json").write_text("{}", encoding="utf-8")
        (work / "MEMORY.md").write_text("示例偏好", encoding="utf-8")
        (work / "mcp.json").write_text("{}", encoding="utf-8")

        self.put("/bindings/workbuddy", {"config": str(work)})
        with patch("amh.asset_sync.Path.home", return_value=home), patch.dict(os.environ, {
                "DSH_HOME": "", "AGY_HOME": "", "WORKBUDDY_HOME": ""}):
            found = self.client.get("/api/asset-sync/agents/scan").json()
            self.assertEqual(found["dsh"]["config"], str(home / ".dsh"))
            self.assertEqual(found["dsh"]["mcp_path"], str(dsh / "cordis.patch.yml"))
            self.assertEqual(found["agy"]["config"], str(agy))
            self.assertEqual(found["workbuddy"]["prompt_path"], str(work / "MEMORY.md"))

    @unittest.skipUnless(os.name == "nt", "需要 Windows 盘符与目录联接")
    def test_binding_accepts_c_drive_and_rejects_root_and_linked_ancestors(self):
        self.post("/bindings/gemini/validate", {"config": "C:/Windows"})
        self.put("/bindings/codex", {"config": "C:/"}, 422)
        junction = self.root / "别名"
        operation = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(junction), str(self.root)],
            capture_output=True, check=False,
        )
        if operation.returncode:
            self.skipTest("无法创建测试联接")
        self.addCleanup(junction.rmdir)
        self.put("/bindings/codex", {"config": str(junction / "Codex")}, 422)

    def test_discover_cache_single_repo_and_stars(self):
        api = "/api/skill-library"
        with patch("amh.skill_library.get_public", return_value=self.skill_zip(prefix="other-main/skills/demo/")) as fetch:
            first = self.client.get(api + "/discover?fresh=false&repo=demo/other")
            self.assertEqual(first.status_code, 200, first.text)
            self.assertEqual([row["name"] for row in first.json()["entries"]], ["demo"])
            self.assertFalse(first.json()["cached"])
            self.assertEqual(fetch.call_count, 1)

            second = self.client.get(api + "/discover?fresh=false&repo=demo/other")
            self.assertEqual(second.status_code, 200, second.text)
            self.assertEqual([row["name"] for row in second.json()["entries"]], ["demo"])
            self.assertTrue(second.json()["cached"])
            self.assertEqual(fetch.call_count, 1)

        with patch("amh.skill_library.get_public", return_value=b'{"stargazers_count": 120}') as star_fetch:
            r1 = self.client.post(api + "/repositories/stars", json={"repos": ["demo/other"], "refresh": True})
            self.assertEqual(r1.status_code, 200, r1.text)
            info1 = r1.json()["stars"]["demo/other"]
            self.assertEqual(info1["stars"], 120)
            self.assertIsNone(info1["previous_stars"])
            self.assertIsNone(info1["delta"])
            self.assertEqual(star_fetch.call_count, 1)

        with patch("amh.skill_library.get_public", return_value=b'{"stargazers_count": 145}') as star_fetch:
            cached = self.client.post(api + "/repositories/stars", json={"repos": ["demo/other"], "refresh": False})
            self.assertEqual(cached.json()["stars"]["demo/other"]["stars"], 120)
            self.assertEqual(star_fetch.call_count, 0)

            r2 = self.client.post(api + "/repositories/stars", json={"repos": ["demo/other"], "refresh": True})
            info2 = r2.json()["stars"]["demo/other"]
            self.assertEqual(info2["stars"], 145)
            self.assertEqual(info2["previous_stars"], 120)
            self.assertEqual(info2["delta"], 25)
            self.assertEqual(star_fetch.call_count, 1)
