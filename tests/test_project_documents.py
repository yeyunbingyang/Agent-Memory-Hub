"""验证项目文档仅从已登记的文件读取，并即时反映改动。"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from amh.app import create_app


class ProjectDocumentsTest(unittest.TestCase):
    def test_catalog_and_current_document_content(self):
        with tempfile.TemporaryDirectory() as folder:
            workspace = Path(folder)
            document = workspace / "README.md"
            document.write_text("# 项目总览", encoding="utf-8")
            (workspace / "private.md").write_text("内部样例", encoding="utf-8")
            with TestClient(create_app(workspace), base_url="http://127.0.0.1") as client:
                catalog = client.get("/api/project-documents").json()
                self.assertIn({"id": "readme", "title": "项目总览", "path": "README.md"}, catalog)
                self.assertNotIn("private.md", {item["path"] for item in catalog})
                response = client.get("/api/project-documents/readme")
                self.assertEqual(response.json(), {"markdown": "# 项目总览"})
                self.assertEqual(response.headers["cache-control"], "no-store")

                document.write_text("# 新版项目总览", encoding="utf-8")
                self.assertEqual(client.get("/api/project-documents/readme").json(),
                                 {"markdown": "# 新版项目总览"})
                self.assertEqual(client.get("/api/project-documents/private.md").status_code, 404)
                self.assertEqual(client.get("/api/project-documents/prd").status_code, 404)

    def test_document_link_outside_workspace_is_not_served(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            workspace = base / "workspace"
            workspace.mkdir()
            outside = base / "outside"
            outside.mkdir()
            (outside / "PRD.md").write_text("内部样例", encoding="utf-8")
            link = workspace / "docs"
            if os.name == "nt":
                subprocess.run(
                    ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                    check=True, capture_output=True,
                )
            else:
                link.symlink_to(outside, target_is_directory=True)
            with TestClient(create_app(workspace), base_url="http://127.0.0.1") as client:
                self.assertEqual(client.get("/api/project-documents/prd").status_code, 404)
