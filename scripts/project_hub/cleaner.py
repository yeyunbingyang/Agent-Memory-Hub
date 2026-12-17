"""Safe, confirmation-gated cleaner for orphan files detected by the Project Hub auditor."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .auditor import audit_project
from .manifest import norm_rel, resolve_in_root


def clean_orphans(
    root: Path | str,
    *,
    apply: bool = False,
    mode: str = "archive",
    archive_subdir: str = "docs/extra/archived",
) -> dict[str, Any]:
    """Preview or execute cleanup of orphan files reported by audit_project.

    - apply=False (default): dry-run only; returns planned actions without touching disk.
    - mode="archive": move orphan files into docs/extra/archived/ preserving relative name safely.
    - mode="delete": remove orphan files (only when explicitly requested with apply=True).
    """
    if mode not in ("archive", "delete"):
        raise ValueError(f"Unsupported clean mode: {mode}")

    root_path = Path(root).resolve()
    report = audit_project(root_path)
    orphans = report.get("orphanFiles") or []
    archive_root = resolve_in_root(root_path, archive_subdir)
    if mode == "archive" and archive_root is None:
        raise ValueError(f"Invalid archive directory outside root: {archive_subdir}")

    actions: list[dict[str, Any]] = []
    for item in orphans:
        rel = norm_rel(item["path"])
        src = resolve_in_root(root_path, rel)
        if src is None or not src.is_file():
            continue
        if mode == "archive":
            assert archive_root is not None
            # Keep sub-structure under docs/ if inside docs/, otherwise place directly under archive_root
            sub_rel = rel[5:] if rel.startswith("docs/") else rel
            dest = (archive_root / sub_rel).resolve()
            if not dest.is_relative_to(root_path):
                continue
            action = {
                "action": "archive",
                "source": rel,
                "target": norm_rel(dest.relative_to(root_path)),
                "applied": False,
            }
            if apply:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dest))
                action["applied"] = True
            actions.append(action)
        else:
            action = {
                "action": "delete",
                "source": rel,
                "target": "",
                "applied": False,
            }
            if apply:
                src.unlink()
                action["applied"] = True
            actions.append(action)

    return {
        "dryRun": not apply,
        "mode": mode,
        "orphanTotal": len(orphans),
        "brokenLinkTotal": report["summary"]["brokenLinkCount"],
        "actions": actions,
    }
