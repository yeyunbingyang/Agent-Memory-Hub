"""生成本机实时数据快照供无脱敏原型（--live）构建使用。

读取当前数据库：提示词全量（我的提示词、通用指令与历史范本、Agent 指令预设与生效状态、各客户端当前正文）
与技能（我的技能全量、收藏的仓库地址、收藏技能），输出到被 .gitignore 忽略的
``runtime/prototype-snapshot.local.json``；不会写入任何真实数据，也不会把个人内容带进公开仓库。
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "runtime" / "prototype-snapshot.local.json"


def _client():
    sys.path.insert(0, str(ROOT / "app" / "backend"))
    from fastapi.testclient import TestClient
    from amh.app import create_app

    # 不进入 lifespan：只读调用接口，不启动后台发现扫描。
    return TestClient(create_app(ROOT), base_url="http://127.0.0.1:8765")


def build_snapshot() -> dict:
    client = _client()

    def get(path: str):
        response = client.get(path)
        if response.status_code != 200:
            raise RuntimeError(f"读取 {path} 失败（HTTP {response.status_code}）：{response.text[:200]}")
        return response.json()

    core = get("/api/core-prompts")
    personal = get("/api/core-prompts/personal")
    sync = get("/api/asset-sync")
    all_skills = get("/api/skills")
    library = get("/api/skill-library")
    sources = get("/api/skill-sources")

    notes = library.get("notes") or {}
    mine = {name for name, note in notes.items() if note.get("mine")}
    favorites = set((library.get("favorites") or {}).get("skills") or [])
    selected = mine | favorites
    rows = [row for row in all_skills if row.get("name") in selected]

    skill_markdown = {}
    for row in rows:
        payload = get(f"/api/skill-library/notes/{quote(row['name'], safe='')}")
        skill_markdown[row["name"]] = payload.get("markdown", "")

    prompts_current = {}
    for name in sync.get("bindings") or {}:
        prompts_current[name] = get(f"/api/asset-sync/prompts/{quote(name, safe='')}/current")

    pinned = set((library.get("ui_preferences") or {}).get("pinned_repos") or [])
    packages = library.get("packages") or {}
    filtered_library = {
        "storage": library.get("storage"),
        "method": library.get("method"),
        # 收藏的仓库：只保留收藏仓库的远程地址（含分支/子路径），不携带仓库内技能包详情。
        "repositories": [row for row in library.get("repositories") or [] if row.get("repo") in pinned],
        "packages": {name: value for name, value in packages.items() if name in selected},
        "updates": {name: value for name, value in (library.get("updates") or {}).items() if name in selected},
        "checked_at": library.get("checked_at"),
        "notes": {name: note for name, note in notes.items() if name in selected},
        "dirty": {name: value for name, value in (library.get("dirty") or {}).items() if name in selected},
        "favorites": library.get("favorites") or {"skills": [], "references": []},
        "usage": {name: value for name, value in (library.get("usage") or {}).items() if name in selected},
        "ui_preferences": library.get("ui_preferences") or {},
        "github_auth": library.get("github_auth"),
        "supports_skill_editor": library.get("supports_skill_editor"),
    }

    asset_sync = {key: sync.get(key) for key in (
        "visibleAgents", "skillActivationMode", "mcpActivationMode", "bindings",
        "prompts", "prompt_applied", "global_prompts", "skills",
    )}

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": {
            "prompts": "full",
            "skills": {"mine": "full", "repositories": "pinned-addresses-only"},
        },
        "core": core,
        "personal": personal,
        "assetSync": asset_sync,
        "promptsCurrent": prompts_current,
        "skills": rows,
        "skillMarkdown": skill_markdown,
        "sources": sources,
        "library": filtered_library,
        "counts": {
            "mineSkills": len(mine),
            "favoriteSkills": len(favorites),
            "includedSkills": len(rows),
            "prompts": len(sync.get("prompts") or {}),
            "personalPrompts": len((personal or {}).get("prompts") or {}),
            "repositories": len(filtered_library["repositories"]),
        },
    }


def main() -> int:
    snapshot = build_snapshot()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    counts = snapshot["counts"]
    print(f"[prototype-snapshot] 已写入 {OUTPUT.relative_to(ROOT)}（我的技能 {counts['mineSkills']}、"
          f"收藏技能 {counts['favoriteSkills']}、提示词 {counts['prompts']}、个人提示词 {counts['personalPrompts']}、"
          f"收藏仓库 {counts['repositories']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
