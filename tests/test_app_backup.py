import io
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app
from amh.app_backup import (
    BACKUP_FORMAT,
    BACKUP_VERSION,
    BackupError,
    create_backup,
    import_backup_bytes,
    list_backups,
    load_schedule,
    maybe_run_auto_backup,
    preview_restore,
    restore_backup,
    save_schedule,
)


def _seed_workspace(root: Path) -> None:
    (root / "registry").mkdir(parents=True, exist_ok=True)
    (root / "registry" / "skills.yaml").write_text("version: 1\nskills: []\n", encoding="utf-8")
    (root / "registry" / "projects.yaml").write_text("version: 1\nprojects: []\n", encoding="utf-8")

    (root / "core" / "templates").mkdir(parents=True, exist_ok=True)
    (root / "core" / "templates" / "prompts.json").write_text(
        json.dumps({"version": 1, "templates": [{"id": "t1", "title": "原始模板"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (root / "projects" / "demo").mkdir(parents=True, exist_ok=True)
    (root / "projects" / "demo" / "PROMPT.md").write_text("# Demo Prompt v1\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("# Hub Agents v1\n", encoding="utf-8")

    (root / "runtime").mkdir(parents=True, exist_ok=True)
    (root / "runtime" / "personal-prompts.local.json").write_text(
        json.dumps({"version": 1, "items": [{"id": "p1", "body": "hello"}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    (root / "runtime" / "asset-sync.local.json").write_text(
        json.dumps({"version": 1, "bindings": {"codex": {"config": "C:\\fake-codex"}}}, ensure_ascii=False),
        encoding="utf-8",
    )
    # 缓存/临时文件不应被备份
    (root / "runtime" / "temp-screenshot.png").write_bytes(b"fake-png")

    skill_dir = root / "runtime" / "skill-library" / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text("---\nname: demo-skill\ndescription: demo\n---\nbody v1\n", encoding="utf-8")
    (root / "runtime" / "skill-library" / "library.json").write_text(
        json.dumps({"version": 1, "storage": str(root / "runtime" / "skill-library" / "skills"), "repositories": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    (root / "runtime" / "skill-library" / "discover-cache.json").write_text("{}", encoding="utf-8")
    (root / "runtime" / "skill-library" / ".session.lock").write_text("", encoding="utf-8")

    archive_dir = root / "runtime" / "skill-library" / "backups"
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / "old-skill.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)


class AppBackupTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tempdir.name) / "hub"
        self.home = Path(self.tempdir.name) / "home"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.home.mkdir(parents=True, exist_ok=True)
        _seed_workspace(self.workspace)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_create_full_and_config_backups_exclude_caches(self):
        full = create_backup(self.workspace, label="首次完整备份", scope="full", include_archives=False)
        self.assertEqual(full["label"], "首次完整备份")
        self.assertIn("skill_master", full["categories"])
        self.assertNotIn("skill_archives", full["categories"])

        with zipfile.ZipFile(full["path"], "r") as zf:
            names = set(zf.namelist())
        self.assertIn("manifest.json", names)
        self.assertIn("data/registry/skills.yaml", names)
        self.assertIn("data/runtime/skill-library/skills/demo-skill/SKILL.md", names)
        self.assertNotIn("data/runtime/temp-screenshot.png", names)
        self.assertNotIn("data/runtime/skill-library/discover-cache.json", names)
        self.assertNotIn("data/runtime/skill-library/.session.lock", names)
        self.assertNotIn("data/runtime/skill-library/backups/old-skill.zip", names)

        cfg = create_backup(self.workspace, label="轻量配置", scope="config", include_archives=False)
        self.assertNotIn("skill_master", cfg["categories"])
        self.assertIn("prompts", cfg["categories"])

        with_arch = create_backup(self.workspace, label="含归档", scope="full", include_archives=True)
        self.assertIn("skill_archives", with_arch["categories"])

    def test_restore_with_auto_snapshot_and_selective_categories(self):
        backup = create_backup(self.workspace, label="基线版本", scope="full")
        backup_path = Path(backup["path"])

        # 修改提示词与本机配置
        (self.workspace / "AGENTS.md").write_text("# Hub Agents v2 (modified)\n", encoding="utf-8")
        (self.workspace / "runtime" / "asset-sync.local.json").write_text(
            json.dumps({"version": 1, "bindings": {"codex": {"config": "D:\\new-codex"}}}),
            encoding="utf-8",
        )

        # 仅恢复 prompts 分类，保留新的 runtime_config
        preview = preview_restore(self.workspace, backup_path, categories=["prompts"])
        self.assertEqual(preview["summary"]["overwrite"], 1)
        self.assertFalse(preview["includes_runtime_config"])

        result = restore_backup(self.workspace, backup_path, categories=["prompts"], auto_snapshot=True)
        self.assertEqual(result["restored_files"], 1)
        self.assertIsNotNone(result["snapshot"])
        self.assertEqual((self.workspace / "AGENTS.md").read_text(encoding="utf-8"), "# Hub Agents v1\n")
        # runtime_config 未被覆盖
        current_sync = json.loads((self.workspace / "runtime" / "asset-sync.local.json").read_text(encoding="utf-8"))
        self.assertEqual(current_sync["bindings"]["codex"]["config"], "D:\\new-codex")

        # 通过自动安全快照一键回滚到恢复前状态
        snapshot_path = Path(result["snapshot"]["path"])
        rollback = restore_backup(self.workspace, snapshot_path, categories=["prompts"], auto_snapshot=False)
        self.assertGreaterEqual(rollback["restored_files"], 1)
        self.assertEqual((self.workspace / "AGENTS.md").read_text(encoding="utf-8"), "# Hub Agents v2 (modified)\n")

    def test_reject_corrupted_sha256_and_disallowed_paths(self):
        backup = create_backup(self.workspace, label="待篡改", scope="config")
        raw_bytes = Path(backup["path"]).read_bytes()

        # 篡改某个文件内容但不更新 manifest sha256
        tampered = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zin, zipfile.ZipFile(tampered, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "data/AGENTS.md":
                    data = b"tampered-content"
                zout.writestr(item, data)
        with self.assertRaises(BackupError):
            import_backup_bytes(self.workspace, "tampered.zip", tampered.getvalue())

        # 构造包含代码目录（非白名单）的非法备份包
        evil = io.BytesIO()
        evil_manifest = {
            "format": BACKUP_FORMAT,
            "version": BACKUP_VERSION,
            "backup_id": "evil",
            "created_at": "2026-01-01T00:00:00+00:00",
            "label": "evil",
            "scope": "config",
            "include_archives": False,
            "file_count": 1,
            "total_bytes": 4,
            "categories": {},
            "files": [{
                "path": "amh/app.py",
                "category": "prompts",
                "size": 4,
                "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
            }],
        }
        with zipfile.ZipFile(evil, "w") as zout:
            zout.writestr("manifest.json", json.dumps(evil_manifest))
            zout.writestr("data/amh/app.py", b"test")
        with self.assertRaises(BackupError):
            import_backup_bytes(self.workspace, "evil.zip", evil.getvalue())

    def test_http_api_create_download_upload_preview_restore_delete(self):
        app = create_app(workspace=self.workspace, home=self.home)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            overview = client.get("/api/app-backup/overview")
            self.assertEqual(overview.status_code, 200)
            self.assertEqual(overview.json()["backups"], [])
            self.assertGreater(overview.json()["inventory"]["total_files"], 0)

            created = client.post("/api/app-backup/create", json={"label": "接口备份", "scope": "full"})
            self.assertEqual(created.status_code, 200)
            backup_id = created.json()["backup"]["id"]

            downloaded = client.get(f"/api/app-backup/{backup_id}/download")
            self.assertEqual(downloaded.status_code, 200)
            zip_bytes = downloaded.content

            # 修改文件内容
            (self.workspace / "projects" / "demo" / "PROMPT.md").write_text("# Changed\n", encoding="utf-8")

            # 上传同一份 ZIP 模拟跨机导入
            uploaded = client.post(
                "/api/app-backup/upload",
                files={"file": ("external-backup.zip", zip_bytes, "application/zip")},
            )
            self.assertEqual(uploaded.status_code, 200)
            imported_id = uploaded.json()["backup"]["id"]
            self.assertEqual(uploaded.json()["preview"]["summary"]["overwrite"], 1)

            # 执行恢复
            restored = client.post(
                f"/api/app-backup/{imported_id}/restore",
                json={"categories": ["projects"], "auto_snapshot": True},
            )
            self.assertEqual(restored.status_code, 200)
            self.assertEqual(restored.json()["restored_files"], 1)
            self.assertEqual(
                (self.workspace / "projects" / "demo" / "PROMPT.md").read_text(encoding="utf-8"),
                "# Demo Prompt v1\n",
            )

            # 删除备份
            deleted = client.delete(f"/api/app-backup/{backup_id}")
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(deleted.json()["deleted"], backup_id)

            # 配置自动备份计划
            sched = client.put(
                "/api/app-backup/schedule",
                json={"enabled": True, "interval_hours": 12, "scope": "config", "include_archives": False, "max_keep": 5},
            )
            self.assertEqual(sched.status_code, 200)
            self.assertTrue(sched.json()["schedule"]["enabled"])
            self.assertEqual(sched.json()["schedule"]["interval_hours"], 12)
            self.assertEqual(sched.json()["schedule"]["max_keep"], 5)

    def test_auto_backup_schedule_and_retention_pruning(self):
        # 手动备份不应被自动清理
        manual = create_backup(self.workspace, label="手动保留", scope="config", trigger="manual")
        save_schedule(self.workspace, {"enabled": True, "interval_hours": 6, "scope": "config", "max_keep": 2})

        t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        first = maybe_run_auto_backup(self.workspace, now=t0)
        self.assertIsNotNone(first)
        self.assertEqual(first["trigger"], "auto")

        # 未到间隔时间，不应重复触发
        self.assertIsNone(maybe_run_auto_backup(self.workspace, now=t0 + timedelta(hours=2)))

        # 连续触发第 2 次与第 3 次（每次超过 6 小时）
        # 将 schedule.last_auto_at 设为过去时间来模拟间隔到期
        cfg = load_schedule(self.workspace)
        cfg["last_auto_at"] = (t0 - timedelta(hours=10)).isoformat()
        save_schedule(self.workspace, cfg)
        second = maybe_run_auto_backup(self.workspace, now=t0 + timedelta(hours=7))
        self.assertIsNotNone(second)

        cfg = load_schedule(self.workspace)
        cfg["last_auto_at"] = (t0 - timedelta(hours=10)).isoformat()
        save_schedule(self.workspace, cfg)
        third = maybe_run_auto_backup(self.workspace, now=t0 + timedelta(hours=14))
        self.assertIsNotNone(third)

        all_items = list_backups(self.workspace)
        auto_items = [item for item in all_items if item["trigger"] == "auto"]
        manual_items = [item for item in all_items if item["id"] == manual["id"]]
        self.assertEqual(len(auto_items), 2)
        self.assertEqual(len(manual_items), 1)


if __name__ == "__main__":
    unittest.main()
