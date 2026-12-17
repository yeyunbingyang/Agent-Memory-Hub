#!/usr/bin/env python3
"""Zero-dependency CLI for Offline Project Hub compliance auditing and HTML building."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from project_hub.auditor import audit_project  # noqa: E402
from project_hub.builder import build_project_hub  # noqa: E402
from project_hub.cleaner import clean_orphans  # noqa: E402


def _print_audit_human(report: dict) -> None:
    s = report["summary"]
    proj = report["project"]
    print(f"[Project Hub Audit] {proj.get('name') or proj.get('id')}")
    print(
        f"  必选骨架: {s['requiredPresent']}/{s['requiredTotal']} | "
        f"推荐板块: {s['recommendedPresent']}/{s['recommendedTotal']} | "
        f"扩展文件: {s['extraCount']} | 游离文件: {s['orphanCount']} | "
        f"死链告警: {s['brokenLinkCount']} | 术语词条: {s['glossaryTermCount']}"
    )
    if report["missingRequired"]:
        print("  [ERROR] 缺失必选骨架:")
        for item in report["missingRequired"]:
            print(f"    - {item['path']} ({item['description']}): {item['reason']}")
    if report["orphanFiles"]:
        print(f"  [WARN] 游离未归档文件 ({len(report['orphanFiles'])}):")
        for item in report["orphanFiles"][:20]:
            print(f"    - {item['path']}")
    if report["brokenLinks"]:
        print(f"  [WARN] 文档相对路径死链 ({len(report['brokenLinks'])}):")
        for item in report["brokenLinks"][:20]:
            print(f"    - {item['source']}:{item['line']} -> {item['target']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline Project Hub CLI (audit / build)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="Run project documentation compliance audit")
    p_audit.add_argument("--root", default=".", help="Project root directory")
    p_audit.add_argument("--json", action="store_true", dest="as_json", help="Output JSON report")

    p_build = sub.add_parser("build", help="Audit and build single-file offline project-hub.html")
    p_build.add_argument("--root", default=".", help="Project root directory")
    p_build.add_argument("--out", default=None, help="Output relative HTML path (default from manifest)")

    p_clean = sub.add_parser("clean", help="Preview or clean orphan files (dry-run by default)")
    p_clean.add_argument("--root", default=".", help="Project root directory")
    p_clean.add_argument("--delete", action="store_true", help="Delete orphans instead of archiving into docs/extra/archived/")
    p_clean.add_argument("--apply", action="store_true", help="Actually execute the planned cleanup actions")
    p_clean.add_argument("--json", action="store_true", dest="as_json", help="Output JSON result")

    args = parser.parse_args(argv)
    if args.command == "audit":
        report = audit_project(Path(args.root))
        if args.as_json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _print_audit_human(report)
        return 0 if report["summary"]["passed"] else 1

    if args.command == "build":
        res = build_project_hub(Path(args.root), out_path=args.out)
        _print_audit_human(res["audit"])
        print(f"  [BUILD] 已生成离线项目中枢: {res['outputPath']} ({res['sizeBytes']} bytes)")
        return 0

    if args.command == "clean":
        mode = "delete" if args.delete else "archive"
        res = clean_orphans(Path(args.root), apply=args.apply, mode=mode)
        if args.as_json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            tag = "PREVIEW / DRY-RUN" if res["dryRun"] else "APPLIED"
            print(f"[Project Hub Clean · {tag}] mode={mode}, actions={len(res['actions'])}, brokenLinks={res['brokenLinkTotal']}")
            for act in res["actions"]:
                arrow = f" -> {act['target']}" if act["target"] else ""
                print(f"  - [{act['action']}] {act['source']}{arrow}")
            if res["dryRun"] and res["actions"]:
                print("  提示：确认清单无误后追加 --apply 执行清理。")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
