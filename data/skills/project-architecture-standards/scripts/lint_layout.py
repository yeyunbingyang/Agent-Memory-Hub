#!/usr/bin/env python3
"""Zero-dependency layout & contract linter for project-architecture-standards.

External Interface:
    lint_repo(repo: Path, spec_arg: str | None = None, strict: bool = False) -> list[Finding]
    CLI: python scripts/lint_layout.py --repo "<dir>" [--spec "<file>"] [--strict] [--json]

Internal Seam:
    RepoContext (parsed once) -> RULES: tuple[RuleFn, ...] where each rule is pure & testable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable


VALID_ARCHITECTURES = {
    "fullstack-dual-mode",
    "ai-agent",
    "browser-extension",
    "multi-direction-portal",
    "nested-plugin",
}
VALID_CAPABILITIES = {
    "project-hub",
    "file-visualizer",
    "domain-glossary",
    "media-store",
    "tab-auto-shutdown",
    "system-tray",
}
CORE_SCRIPT_ACTIONS = (
    "start",
    "start-webui",
    "check-env",
    "install-env",
    "stop-webui",
    "build-exe",
)
KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+([+-].+)?$")
C_DRIVE_LITERAL_RE = re.compile(r"""(?<![A-Za-z0-9_])['"`]([Cc]:[\\/][^'"`\r\n]+)['"`]""")
SCAN_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".mjs", ".java", ".rs",
    ".ps1", ".bat", ".cmd", ".yaml", ".yml", ".toml", ".ini",
}
SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "target",
    "__pycache__", "runtime", ".runtime", "dist", "build",
}
CANONICAL_ROOT_DIRS = {"app", "assets", "data", "docs", "runtime", "scripts", "tests", "bin"}


@dataclass(frozen=True)
class Finding:
    severity: str  # ERROR | WARN
    rule: str
    path: str
    message: str


@dataclass(frozen=True)
class RepoContext:
    repo: Path
    strict: bool
    spec: dict[str, Any] = field(default_factory=dict)
    gitignore_lines: tuple[str, ...] = ()

    @property
    def exceptions(self) -> dict[str, Any]:
        exc = self.spec.get("exceptions")
        return exc if isinstance(exc, dict) else {}

    @property
    def runtime_dirs(self) -> list[str]:
        return list(self.exceptions.get("runtime_dirs", ["runtime"]))

    @property
    def scripts_dir(self) -> str:
        return str(self.exceptions.get("scripts_dir", "scripts"))

    @property
    def allow_root_dirs(self) -> set[str]:
        return set(self.exceptions.get("allow_root_dirs", []))

    @property
    def allow_nested_git(self) -> set[str]:
        return set(self.exceptions.get("allow_nested_git", []))

    @property
    def allow_hardcoded_c(self) -> set[str]:
        return set(self.exceptions.get("allow_hardcoded_c_files", []))

    @property
    def allow_missing_icons(self) -> bool:
        return bool(self.exceptions.get("allow_missing_icons", False))

    @property
    def check_template_kebab(self) -> bool:
        return bool(
            self.exceptions.get("check_template_kebab", self.spec.get("architecture") == "multi-direction-portal")
        )


RuleFn = Callable[[RepoContext], list[Finding]]


def _read_gitignore_lines(repo: Path) -> tuple[str, ...]:
    gi = repo / ".gitignore"
    if not gi.exists():
        return ()
    return tuple(
        line.strip()
        for line in gi.read_text(encoding="utf-8", errors="ignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    )


def _gitignore_coverage(lines: tuple[str, ...], folder: str) -> str:
    blanket = {
        folder, f"{folder}/", f"/{folder}", f"/{folder}/",
        f"{folder}/*", f"/{folder}/*", f"**/{folder}/",
    }
    if any(line in blanket for line in lines):
        return "blanket"
    prefixes = (f"{folder}/", f"/{folder}/")
    if any(line.startswith(prefixes) for line in lines):
        return "partial"
    return "none"


def _load_spec(repo: Path, spec_arg: str | None) -> tuple[dict[str, Any], list[Finding]]:
    findings: list[Finding] = []
    spec_path = Path(spec_arg) if spec_arg else (repo / ".project-spec.json")
    if not spec_path.exists():
        if spec_arg:
            findings.append(Finding("ERROR", "SPEC_NOT_FOUND", str(spec_path), f"Specified spec file not found: {spec_path}"))
        return {}, findings
    try:
        data = json.loads(spec_path.read_text(encoding="utf-8"))
    except Exception as exc:
        findings.append(Finding("ERROR", "SPEC_INVALID_JSON", spec_path.name, f"Invalid JSON in spec file: {exc}"))
        return {}, findings
    if not isinstance(data, dict):
        findings.append(Finding("ERROR", "SPEC_INVALID_TYPE", spec_path.name, "Project spec root must be a JSON object"))
        return {}, findings

    arch = data.get("architecture")
    if arch is not None and arch not in VALID_ARCHITECTURES:
        findings.append(Finding("ERROR", "SPEC_INVALID_ARCH", spec_path.name, f"Unsupported architecture '{arch}'"))
    caps = data.get("capabilities", [])
    if isinstance(caps, list):
        for cap in caps:
            if cap not in VALID_CAPABILITIES:
                findings.append(Finding("ERROR", "SPEC_INVALID_CAPABILITY", spec_path.name, f"Unknown capability '{cap}'"))
    return data, findings


# --- Individual Composable Rules (Internal Seam) ---

def rule_root_required_files(ctx: RepoContext) -> list[Finding]:
    return [
        Finding("ERROR", "ROOT_REQUIRED_FILE", req, f"Missing required root file: {req}")
        for req in ("README.md", "AGENTS.md", ".gitignore")
        if not (ctx.repo / req).exists()
    ]


def rule_gitignore_runtime(ctx: RepoContext) -> list[Finding]:
    out: list[Finding] = []
    for rd in ctx.runtime_dirs:
        cov = _gitignore_coverage(ctx.gitignore_lines, rd)
        if cov == "none":
            out.append(Finding("ERROR", "GITIGNORE_RUNTIME", ".gitignore", f".gitignore does not ignore '{rd}/'"))
        elif cov == "partial":
            out.append(
                Finding(
                    "WARN",
                    "GITIGNORE_RUNTIME",
                    ".gitignore",
                    f".gitignore only ignores individual files inside '{rd}/'; prefer blanket '{rd}/*' + '!{rd}/README.md'",
                )
            )
    return out


def rule_root_stray_artifacts(ctx: RepoContext) -> list[Finding]:
    return [
        Finding("WARN", "ROOT_STRAY_ARTIFACT", stray, f"'{stray}/' exists at repo root instead of inside runtime/")
        for stray in ("dist", "build", "node-compile-cache")
        if (ctx.repo / stray).exists() and stray not in ctx.allow_root_dirs
    ]


def rule_scripts_layout(ctx: RepoContext) -> list[Finding]:
    sdir = ctx.repo / ctx.scripts_dir
    if not sdir.is_dir():
        return []
    out: list[Finding] = []
    has_runner = (sdir / "runner.ps1").exists()
    for act in CORE_SCRIPT_ACTIONS:
        bat = sdir / f"{act}.bat"
        ps1 = sdir / f"{act}.ps1"
        if has_runner:
            if ps1.exists() and not bat.exists():
                out.append(Finding("WARN", "SCRIPT_RUNNER_OR_PAIR", f"{ctx.scripts_dir}/{act}", f"Found {act}.ps1 without thin {act}.bat wrapper"))
        elif bat.exists() != ps1.exists():
            out.append(Finding("WARN", "SCRIPT_RUNNER_OR_PAIR", f"{ctx.scripts_dir}/{act}", f"Unpaired script entry (no runner.ps1): .bat={bat.exists()}, .ps1={ps1.exists()}"))
    return out


def rule_nested_git(ctx: RepoContext) -> list[Finding]:
    out: list[Finding] = []
    for p in ctx.repo.rglob(".git"):
        if p == ctx.repo / ".git":
            continue
        rel = p.parent.relative_to(ctx.repo).as_posix()
        if rel.count("/") <= 3 and rel not in ctx.allow_nested_git:
            out.append(Finding("WARN", "NESTED_GIT_DIR", rel, f"Nested .git at '{rel}' (potential gitlink hazard; declare in exceptions.allow_nested_git if intentional)"))
    return out


def rule_hardcoded_c_drive(ctx: RepoContext) -> list[Finding]:
    out: list[Finding] = []
    for item in ctx.repo.rglob("*"):
        if not item.is_file():
            continue
        if any(part in SKIP_DIRS for part in item.relative_to(ctx.repo).parts):
            continue
        if item.suffix.lower() not in SCAN_EXTENSIONS:
            continue
        rel_posix = item.relative_to(ctx.repo).as_posix()
        if rel_posix in ctx.allow_hardcoded_c:
            continue
        try:
            content = item.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            if line.lstrip().startswith(("#", "//", "REM ", "rem ", "::", "/*", "*")):
                continue
            m = C_DRIVE_LITERAL_RE.search(line)
            if m:
                out.append(Finding("WARN", "HARDCODED_C_DRIVE", f"{rel_posix}:{lineno}", f"Possible hardcoded C: drive path '{m.group(1)}' (use Path Resolver and reject C: for bulk outputs)"))
                break
    return out


def rule_template_kebab(ctx: RepoContext) -> list[Finding]:
    if not ctx.check_template_kebab:
        return []
    out: list[Finding] = []
    for child in ctx.repo.iterdir():
        if not child.is_dir() or child.name in SKIP_DIRS:
            continue
        tdir = child / "templates"
        if tdir.is_dir():
            for tmpl in tdir.iterdir():
                if tmpl.is_dir() and not KEBAB_RE.match(tmpl.name):
                    out.append(Finding("WARN", "TEMPLATE_NAMING_KEBAB", tmpl.relative_to(ctx.repo).as_posix(), f"Template directory '{tmpl.name}' violates kebab-case naming"))
    return out


def rule_plugin_manifest(ctx: RepoContext) -> list[Finding]:
    manifest_path = ctx.repo / "manifest.json"
    if not manifest_path.exists():
        return []
    out: list[Finding] = []
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [Finding("ERROR", "MANIFEST_SCHEMA", "manifest.json", f"Invalid JSON in manifest.json: {exc}")]
    if not isinstance(data, dict):
        return [Finding("ERROR", "MANIFEST_SCHEMA", "manifest.json", "manifest.json root must be an object")]
    for key in ("id", "name", "version", "kind", "entrypoints"):
        if key not in data or not data[key]:
            out.append(Finding("ERROR", "MANIFEST_SCHEMA", "manifest.json", f"Missing required field '{key}' in manifest.json"))
    if isinstance(data.get("id"), str) and not KEBAB_RE.match(data["id"]):
        out.append(Finding("ERROR", "MANIFEST_SCHEMA", "manifest.json", f"manifest.json id '{data['id']}' must be kebab-case"))
    if isinstance(data.get("version"), str) and not SEMVER_RE.match(data["version"]):
        out.append(Finding("ERROR", "MANIFEST_SCHEMA", "manifest.json", f"manifest.json version '{data['version']}' must be semver"))
    return out


def rule_capabilities(ctx: RepoContext) -> list[Finding]:
    caps = ctx.spec.get("capabilities", [])
    if not isinstance(caps, list) or not caps:
        return []
    out: list[Finding] = []
    if "project-hub" in caps:
        hub_ctx = ctx.repo / ".project-hub" / "CONTEXT.md"
        hub_cfg = ctx.repo / ".project-hub" / "config.json"
        if not hub_ctx.exists() or not hub_ctx.read_text(encoding="utf-8", errors="ignore").strip():
            out.append(Finding("ERROR", "CAP_PROJECT_HUB", ".project-hub/CONTEXT.md", "Capability 'project-hub' requires non-empty .project-hub/CONTEXT.md"))
        if not hub_cfg.exists():
            out.append(Finding("ERROR", "CAP_PROJECT_HUB", ".project-hub/config.json", "Capability 'project-hub' requires .project-hub/config.json"))
        else:
            try:
                json.loads(hub_cfg.read_text(encoding="utf-8"))
            except Exception as exc:
                out.append(Finding("ERROR", "CAP_PROJECT_HUB", ".project-hub/config.json", f"Invalid JSON in .project-hub/config.json: {exc}"))
    if "file-visualizer" in caps:
        vis = ctx.repo / "docs" / "map" / "manifest.json"
        if not vis.exists():
            out.append(Finding("ERROR", "CAP_FILE_VISUALIZER", "docs/map/manifest.json", "Capability 'file-visualizer' requires docs/map/manifest.json"))
        else:
            try:
                vdata = json.loads(vis.read_text(encoding="utf-8"))
                entries = vdata.get("entries", []) if isinstance(vdata, dict) else []
                for entry in entries:
                    if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                        if not (ctx.repo / entry["path"]).exists():
                            out.append(Finding("ERROR", "CAP_FILE_VISUALIZER", "docs/map/manifest.json", f"Dead link in visualizer manifest: '{entry['path']}' does not exist"))
            except Exception as exc:
                out.append(Finding("ERROR", "CAP_FILE_VISUALIZER", "docs/map/manifest.json", f"Invalid JSON: {exc}"))
    if "domain-glossary" in caps:
        gl = ctx.repo / "docs" / "GLOSSARY.md"
        if not gl.exists() or not gl.read_text(encoding="utf-8", errors="ignore").strip():
            out.append(Finding("ERROR", "CAP_DOMAIN_GLOSSARY", "docs/GLOSSARY.md", "Capability 'domain-glossary' requires non-empty docs/GLOSSARY.md"))
        agents = ctx.repo / "AGENTS.md"
        if agents.exists() and "GLOSSARY.md" not in agents.read_text(encoding="utf-8", errors="ignore"):
            out.append(Finding("WARN", "CAP_DOMAIN_GLOSSARY", "AGENTS.md", "AGENTS.md should link to docs/GLOSSARY.md when 'domain-glossary' is enabled"))
    return out


def rule_bat_utf8_chcp(ctx: RepoContext) -> list[Finding]:
    out: list[Finding] = []
    candidates = list(ctx.repo.glob("*.bat"))
    sdir = ctx.repo / ctx.scripts_dir
    if sdir.is_dir():
        candidates.extend(sdir.glob("*.bat"))
    for bat in candidates:
        if not bat.is_file():
            continue
        head = "\n".join(bat.read_text(encoding="utf-8", errors="ignore").splitlines()[:3]).lower()
        if "chcp 65001" not in head:
            out.append(Finding("WARN", "BAT_UTF8_CHCP", bat.relative_to(ctx.repo).as_posix(), "Add 'chcp 65001 >nul' near the top of .bat scripts to avoid Windows GBK garbling"))
    return out


def rule_vbs_encoding(ctx: RepoContext) -> list[Finding]:
    out: list[Finding] = []
    for vbs in ctx.repo.rglob("*.vbs"):
        if any(part in SKIP_DIRS for part in vbs.relative_to(ctx.repo).parts):
            continue
        raw = vbs.read_bytes()
        if not raw.startswith((b"\xff\xfe", b"\xfe\xff")) and any(b >= 0x80 for b in raw):
            out.append(Finding("ERROR", "VBS_ENCODING_UTF8_NOBOM", vbs.relative_to(ctx.repo).as_posix(), ".vbs contains non-ASCII bytes without UTF-16 BOM (causes WSH 800A0408 error); use pure ASCII"))
    return out


def rule_runner_write_output(ctx: RepoContext) -> list[Finding]:
    runner_ps1 = ctx.repo / ctx.scripts_dir / "runner.ps1"
    if not runner_ps1.is_file():
        return []
    rtext = runner_ps1.read_text(encoding="utf-8", errors="ignore")
    m_log = re.search(r"function\s+Write-Log\b[^{]*\{([^}]*)\}", rtext, flags=re.IGNORECASE | re.DOTALL)
    if m_log and re.search(r"\bWrite-Output\b", m_log.group(1), flags=re.IGNORECASE):
        return [Finding("WARN", "RUNNER_WRITE_OUTPUT_POLLUTION", f"{ctx.scripts_dir}/runner.ps1", "Write-Log uses Write-Output, which pollutes PowerShell function return pipelines; use Write-Host instead")]
    return []


def rule_brand_and_web_icons(ctx: RepoContext) -> list[Finding]:
    if ctx.allow_missing_icons:
        return []
    out: list[Finding] = []
    frontend_dir = ctx.repo / "app" / "frontend"
    has_frontend = frontend_dir.is_dir() and ctx.spec.get("frontend") != "none"
    has_desktop = ctx.spec.get("desktopShell") not in (None, "", "none")
    needs_brand_icons = has_frontend or has_desktop or ctx.spec.get("architecture") in (
        "fullstack-dual-mode",
        "multi-direction-portal",
    )
    sev = "ERROR" if ctx.strict else "WARN"
    if needs_brand_icons:
        if not (ctx.repo / "assets" / "icon.svg").is_file():
            out.append(Finding(sev, "BRAND_ICON_ASSETS", "assets/icon.svg", "Missing brand vector source icon 'assets/icon.svg'"))
        if not (ctx.repo / "assets" / "icon.ico").is_file():
            out.append(Finding(sev, "BRAND_ICON_ASSETS", "assets/icon.ico", "Missing multi-resolution Windows icon 'assets/icon.ico'"))

    index_html = frontend_dir / "index.html"
    if has_frontend and index_html.is_file():
        html_text = index_html.read_text(encoding="utf-8", errors="ignore")
        if re.search(r"""href\s*=\s*['"]data:,['"]""", html_text, flags=re.IGNORECASE):
            out.append(Finding("ERROR", "WEB_FAVICON_PLACEHOLDER", "app/frontend/index.html", "index.html uses empty placeholder favicon href='data:,'; replace with real /favicon.svg & /favicon.ico"))
        elif not re.search(r"""rel\s*=\s*['"][^'"]*\bicon\b[^'"]*['"]""", html_text, flags=re.IGNORECASE):
            out.append(Finding("ERROR", "WEB_FAVICON_MISSING", "app/frontend/index.html", "index.html is missing a <link rel=\"icon\" ...> declaration"))

        pub = frontend_dir / "public"
        dist = frontend_dir / "dist"
        has_svg_or_ico = any((d / name).is_file() for d in (pub, dist) for name in ("favicon.svg", "favicon.ico"))
        if not has_svg_or_ico:
            out.append(Finding(sev, "WEB_FAVICON_FILES", "app/frontend/public", "Missing web favicon files (favicon.svg / favicon.ico) in app/frontend/public/"))
    return out


def rule_tauri_prereqs(ctx: RepoContext) -> list[Finding]:
    if ctx.spec.get("desktopShell") != "tauri":
        return []
    backend_dir = ctx.repo / "app" / "backend"
    cargo_toml = backend_dir / "Cargo.toml"
    if not cargo_toml.is_file():
        return []
    out: list[Finding] = []
    if "custom-protocol" not in cargo_toml.read_text(encoding="utf-8", errors="ignore"):
        out.append(Finding("WARN", "TAURI_BUILD_PREREQS", "app/backend/Cargo.toml", "Tauri Cargo.toml should define 'custom-protocol' feature so cargo release builds embed frontendDist"))
    if not (backend_dir / "icons" / "icon.ico").is_file():
        out.append(Finding("WARN", "TAURI_BUILD_PREREQS", "app/backend/icons/icon.ico", "Missing app/backend/icons/icon.ico required by tauri-build on Windows"))
    return out


def rule_strict_skeleton(ctx: RepoContext) -> list[Finding]:
    if not ctx.strict:
        return []
    out: list[Finding] = []
    if not (ctx.repo / ".env.example").exists():
        out.append(Finding("ERROR", "STRICT_ENV_EXAMPLE", ".env.example", "Strict mode requires .env.example at repo root"))
    if not (ctx.repo / ctx.scripts_dir / "runner.ps1").exists():
        out.append(Finding("ERROR", "STRICT_RUNNER_KERNEL", f"{ctx.scripts_dir}/runner.ps1", f"Strict mode requires unified {ctx.scripts_dir}/runner.ps1"))
    if not any(p.is_file() for p in ctx.repo.glob("*.bat")):
        out.append(Finding("ERROR", "STRICT_ROOT_MENU_BAT", "<project>.bat", "Strict mode requires a root comprehensive menu .bat launcher"))
    if ctx.spec.get("architecture") == "fullstack-dual-mode":
        if ctx.spec.get("frontend", "react-vite") != "none" and not (ctx.repo / "app" / "frontend").is_dir():
            out.append(Finding("ERROR", "STRICT_APP_SPLIT", "app/frontend", "Strict fullstack-dual-mode requires app/frontend/"))
        if ctx.spec.get("backend", "python") != "none" and not (ctx.repo / "app" / "backend").is_dir():
            out.append(Finding("ERROR", "STRICT_APP_SPLIT", "app/backend", "Strict fullstack-dual-mode requires app/backend/"))
    launcher = ctx.spec.get("launcher")
    if not isinstance(launcher, dict) or not launcher.get("runner") or not launcher.get("actions"):
        out.append(Finding("ERROR", "STRICT_LAUNCHER_CONTRACT", ".project-spec.json", "Strict mode requires 'launcher' contract (runner + actions) for standalone Tauri Launch & Git Manager"))
    elif not (ctx.repo / str(launcher["runner"])).is_file():
        out.append(Finding("ERROR", "STRICT_LAUNCHER_CONTRACT", str(launcher["runner"]), f"Declared launcher.runner '{launcher['runner']}' does not exist"))
    git_cfg = ctx.spec.get("git")
    if not isinstance(git_cfg, dict) or not git_cfg.get("defaultBranch"):
        out.append(Finding("WARN", "STRICT_GIT_CONTRACT", ".project-spec.json", "Strict mode recommends 'git.defaultBranch' in .project-spec.json for quick Git management"))

    allowed_roots = CANONICAL_ROOT_DIRS | ctx.allow_root_dirs
    for child in ctx.repo.iterdir():
        if child.is_dir() and not child.name.startswith(".") and child.name not in allowed_roots:
            out.append(Finding("ERROR", "STRICT_ROOT_CLUTTER", child.name, f"Non-skeleton root directory '{child.name}/' found; consolidate business data under 'data/' or explicitly allow in exceptions.allow_root_dirs"))
    return out


RULES: tuple[RuleFn, ...] = (
    rule_root_required_files,
    rule_gitignore_runtime,
    rule_root_stray_artifacts,
    rule_scripts_layout,
    rule_nested_git,
    rule_hardcoded_c_drive,
    rule_template_kebab,
    rule_plugin_manifest,
    rule_capabilities,
    rule_bat_utf8_chcp,
    rule_vbs_encoding,
    rule_runner_write_output,
    rule_brand_and_web_icons,
    rule_tauri_prereqs,
    rule_strict_skeleton,
)


def lint_repo(repo: Path, spec_arg: str | None = None, strict: bool = False) -> list[Finding]:
    if not repo.exists() or not repo.is_dir():
        return [Finding("ERROR", "REPO_NOT_FOUND", str(repo), f"Target repo directory does not exist: {repo}")]

    spec, findings = _load_spec(repo, spec_arg)
    ctx = RepoContext(
        repo=repo,
        strict=strict,
        spec=spec,
        gitignore_lines=_read_gitignore_lines(repo),
    )
    for rule in RULES:
        findings.extend(rule(ctx))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint project layout against project-architecture-standards.")
    parser.add_argument("--repo", required=True, help="Path to target project root directory")
    parser.add_argument("--spec", default=None, help="Optional path to .project-spec.json override")
    parser.add_argument("--strict", action="store_true", help="Enforce strict universal-skeleton alignment")
    parser.add_argument("--json", action="store_true", help="Output findings as JSON")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    findings = lint_repo(repo, args.spec, strict=args.strict)
    errors = sum(1 for f in findings if f.severity == "ERROR")
    warns = sum(1 for f in findings if f.severity == "WARN")

    if args.json:
        print(json.dumps({"repo": str(repo), "errors": errors, "warnings": warns, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        print(f"Lint {repo}: {errors} error(s), {warns} warning(s)")
        for f in findings:
            print(f"  [{f.severity}] {f.rule}: {f.path} -- {f.message}")

    return 1 if errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
