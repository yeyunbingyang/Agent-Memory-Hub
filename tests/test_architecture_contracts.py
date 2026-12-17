"""Tests for project-architecture-standards boundary contracts in Agent Memory Hub."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app
from amh.paths import resolve_runtime_paths, validate_bulk_output_dir, workspace_root


class ArchitectureContractsTest(unittest.TestCase):
    def test_workspace_root_and_paths_priority(self):
        root = workspace_root()
        self.assertTrue((root / ".project-spec.json").is_file())
        self.assertTrue((root / "app" / "backend" / "amh" / "paths.py").is_file())

        with tempfile.TemporaryDirectory(prefix="测试 空间_") as tmp:
            base = Path(tmp)
            os.environ.pop("AMH_RUNTIME_DIR", None)
            os.environ.pop("AMH_DATA_DIR", None)

            rp_dev = resolve_runtime_paths(project_or_exe_dir=base, packaged=False)
            self.assertEqual(rp_dev.mode, "local-dev")
            self.assertEqual(rp_dev.root, (base / "runtime").resolve())

            (base / "portable.flag").write_text("", encoding="utf-8")
            rp_port = resolve_runtime_paths(project_or_exe_dir=base, packaged=True)
            self.assertEqual(rp_port.mode, "portable")

            env_rt = base / "env_rt"
            os.environ["AMH_RUNTIME_DIR"] = str(env_rt)
            try:
                rp_env = resolve_runtime_paths(project_or_exe_dir=base, packaged=True)
                self.assertEqual(rp_env.mode, "env")
                self.assertEqual(rp_env.root, env_rt.resolve())

                cli_rt = base / "cli_rt"
                rp_cli = resolve_runtime_paths(project_or_exe_dir=base, cli_runtime_dir=cli_rt, packaged=True)
                self.assertEqual(rp_cli.mode, "cli")
                self.assertEqual(rp_cli.root, cli_rt.resolve())
            finally:
                os.environ.pop("AMH_RUNTIME_DIR", None)

    def test_c_drive_guardrail(self):
        with self.assertRaises(ValueError):
            validate_bulk_output_dir(Path(r"C:\Temp\downloads"))
        with self.assertRaises(ValueError):
            validate_bulk_output_dir(Path(r"\\?\C:\Temp\downloads"))
        validate_bulk_output_dir(Path(r"X:\Agent Memory Hub\runtime\outputs"))

    def test_health_and_shutdown_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            (ws / "registry").mkdir()
            (ws / "runtime").mkdir()
            called = {"flag": False}
            app = create_app(workspace=ws, home=ws, shutdown_handler=lambda: called.__setitem__("flag", True))

            with TestClient(app, base_url="http://127.0.0.1") as client:
                r1 = client.get("/api/health")
                self.assertEqual(r1.status_code, 200)
                self.assertEqual(r1.json()["status"], "ok")

                r2 = client.post("/api/shutdown")
                self.assertEqual(r2.status_code, 200)
                self.assertEqual(r2.json()["status"], "shutting_down")


if __name__ == "__main__":
    unittest.main()
