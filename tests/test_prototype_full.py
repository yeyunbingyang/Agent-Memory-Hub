"""验证无脱敏原型（agent-memory-hub-full.html）与脱敏原型的产物边界。

无脱敏原型应内嵌本仓真实文档、data/skills 真实技能与 data/core 真实提示词范本；
项目示例数据（sample-project、Demo 路径等）继续使用模拟数据；脱敏原型保持占位文案。
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / "docs" / "prototypes" / "agent-memory-hub-full.html"
SANITIZED = ROOT / "docs" / "prototypes" / "agent-memory-hub.html"


def _skill_descriptions() -> list[tuple[str, str]]:
    rows = []
    for file in sorted((ROOT / "data" / "skills").glob("*/SKILL.md")):
        lines = file.read_text(encoding="utf-8").splitlines()
        if not lines or lines[0].strip() != "---":
            continue
        description = ""
        for line in lines[1:]:
            if line.strip() == "---":
                break
            if line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
                break
        rows.append((file.parent.name, description))
    return rows


class PrototypeFullTest(unittest.TestCase):
    def test_full_prototype_embeds_real_documents(self):
        self.assertTrue(FULL.is_file(), "缺少 docs/prototypes/agent-memory-hub-full.html，请先运行 npm run build")
        html = FULL.read_text(encoding="utf-8")
        self.assertIn("<title>Agent Hub · 完整原型</title>", html)
        # 真实 README / AGENTS / design 原文片段（脱敏原型中为占位文案）
        self.assertIn("Agent Hub 是本机运行的 Agent 资产管理、项目知识组织与平台分发工作台。可发现", html)
        self.assertIn("始终用中文思考与回复", html)
        self.assertIn("品牌图标采用", html)

    def test_full_prototype_embeds_real_skills_and_prompts(self):
        html = FULL.read_text(encoding="utf-8")
        skills = _skill_descriptions()
        self.assertGreaterEqual(len(skills), 2)
        for name, description in skills:
            self.assertIn(name, html)
            self.assertIn(description[:24], html)
        templates = json.loads((ROOT / "data" / "core" / "templates" / "prompts.json").read_text(encoding="utf-8"))
        for template_id, entry in templates.items():
            self.assertIn(template_id, html)
            self.assertIn(entry["name"], html)

    def test_full_prototype_keeps_mock_project_data(self):
        html = FULL.read_text(encoding="utf-8")
        # 项目示例、绑定路径等仍为模拟数据，避免把真实项目资料带入静态产物。
        self.assertIn("sample-project", html)
        self.assertIn("Demo", html)

    def test_sanitized_prototype_keeps_placeholder_data(self):
        self.assertTrue(SANITIZED.is_file(), "缺少 docs/prototypes/agent-memory-hub.html")
        html = SANITIZED.read_text(encoding="utf-8")
        self.assertIn("<title>Agent Hub · 脱敏原型</title>", html)
        self.assertIn("用于集中管理 Skills、MCP 和提示词", html)
        self.assertNotIn("Agent Hub 是本机运行的 Agent 资产管理、项目知识组织与平台分发工作台。可发现", html)
        self.assertNotIn("始终用中文思考与回复", html)
        for _, description in _skill_descriptions():
            self.assertNotIn(description[:24], html)
        for template_id in json.loads((ROOT / "data" / "core" / "templates" / "prompts.json").read_text(encoding="utf-8")):
            self.assertNotIn(template_id, html)


if __name__ == "__main__":
    unittest.main()
