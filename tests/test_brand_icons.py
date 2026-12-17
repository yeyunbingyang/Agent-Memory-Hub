"""验证品牌与网页端图标资产、HTML 引用及后端静态路由。"""
from __future__ import annotations

import importlib.util
import shutil
import struct
import sys
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from amh.app import create_app

ROOT = Path(__file__).resolve().parents[1]


def _load_lint_layout():
    script = ROOT / "data" / "skills" / "project-architecture-standards" / "scripts" / "lint_layout.py"
    spec = importlib.util.spec_from_file_location("project_arch_lint_layout", script)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class BrandIconsTest(unittest.TestCase):
    def test_project_icon_assets_exist_and_valid(self):
        svg = ROOT / "assets" / "icon.svg"
        ico = ROOT / "assets" / "icon.ico"
        png256 = ROOT / "assets" / "icon-256.png"
        png512 = ROOT / "assets" / "icon-512.png"

        self.assertTrue(svg.is_file(), "缺少 assets/icon.svg")
        self.assertIn("<svg", svg.read_text(encoding="utf-8"))
        self.assertTrue(ico.is_file(), "缺少 assets/icon.ico")
        reserved, icon_type, count = struct.unpack("<HHH", ico.read_bytes()[:6])
        self.assertEqual((reserved, icon_type), (0, 1))
        self.assertGreaterEqual(count, 6, "assets/icon.ico 应包含多分辨率图像")
        self.assertEqual(png256.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(png512.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_frontend_index_and_topbar_use_brand_icon(self):
        index_html = (ROOT / "app" / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('href="data:,"', index_html)
        self.assertIn('href="/favicon.svg"', index_html)
        self.assertIn('href="/favicon.ico"', index_html)
        self.assertIn('href="/apple-touch-icon.png"', index_html)
        self.assertIn('href="/site.webmanifest"', index_html)

        app_vue = (ROOT / "app" / "frontend" / "src" / "App.vue").read_text(encoding="utf-8")
        self.assertIn("amh-brand-bg", app_vue)

    def test_offline_project_hub_template_has_inline_favicon(self):
        template_py = (ROOT / "scripts" / "project_hub" / "template.py").read_text(encoding="utf-8")
        self.assertIn('rel="icon" type="image/svg+xml" href="data:image/svg+xml,', template_py)

    def test_backend_serves_web_icon_routes(self):
        client = TestClient(create_app(ROOT), base_url="http://127.0.0.1")
        routes = [
            ("/favicon.svg", "image/svg+xml"),
            ("/favicon.ico", "icon"),
            ("/favicon-32x32.png", "image/png"),
            ("/apple-touch-icon.png", "image/png"),
            ("/icon-192.png", "image/png"),
            ("/icon-512.png", "image/png"),
            ("/site.webmanifest", "manifest"),
        ]
        for route, expected_ct in routes:
            res = client.get(route)
            self.assertEqual(res.status_code, 200, f"{route} 应返回 200，实际 {res.status_code}")
            self.assertIn(expected_ct, res.headers.get("content-type", "").lower(), f"{route} Content-Type 异常")
            self.assertGreater(len(res.content), 64, f"{route} 返回内容过短")

    def test_lint_layout_enforces_brand_and_web_icons(self):
        lint = _load_lint_layout()
        # 1. 本仓在 strict 模式下应无任何图标违规
        self_findings = [
            f for f in lint.lint_repo(ROOT, strict=True)
            if f.rule in ("BRAND_ICON_ASSETS", "WEB_FAVICON_PLACEHOLDER", "WEB_FAVICON_MISSING", "WEB_FAVICON_FILES")
        ]
        self.assertEqual(self_findings, [], f"本仓不应触发图标告警：{self_findings}")

        # 2. 旧错拦截证明：缺少 assets/icon.* 且 index.html 使用 href="data:," 必须被拦截
        tmp_repo = ROOT / "runtime" / "test-tmp" / f"icon-lint-{uuid4().hex[:8]}"
        try:
            (tmp_repo / "app" / "frontend").mkdir(parents=True)
            (tmp_repo / "app" / "frontend" / "index.html").write_text(
                '<!doctype html><html><head><link rel="icon" href="data:,"></head><body></body></html>',
                encoding="utf-8",
            )
            (tmp_repo / ".project-spec.json").write_text(
                '{"schemaVersion":"1.0","id":"demo","name":"Demo","architecture":"fullstack-dual-mode","frontend":"vue-vite"}',
                encoding="utf-8",
            )
            bad_rules = {f.rule for f in lint.lint_repo(tmp_repo, strict=True)}
            self.assertIn("BRAND_ICON_ASSETS", bad_rules)
            self.assertIn("WEB_FAVICON_PLACEHOLDER", bad_rules)
            self.assertIn("WEB_FAVICON_FILES", bad_rules)
        finally:
            shutil.rmtree(tmp_repo, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
