"""从各业务模块只读投影导航索引，不缓存正文和配置。"""

import re
from urllib.parse import quote

from fastapi import HTTPException

from .client_formats import CLIENTS

SOURCES = {
    "core": "Core", "skill": "Skills", "tool": "Tools", "project": "Projects",
    "workflow": "Workflows", "adapter": "Adapters",
}
REPO = re.compile(r"[\w.-]+/[\w.-]+")
PRIVATE = re.compile(r"[a-z]:[\\/]|\\\\|(?:^|\s)/(?:[^ /]+/)|(?:https?://|bearer\s|sk-[\w-]{16})", re.I)


def label(value, fallback=""):
    return value[:160] if isinstance(value, str) and not PRIVATE.search(value) else fallback


def mapping(value):
    return value if isinstance(value, dict) else {}


def navigation_graph(registry, workflows, library, sync, sources, records, shared, installations):
    errors = set()

    def read(key, action):
        try:
            return action()
        except (HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
            errors.add(key)
            return {}

    catalog = read("Registry", lambda: registry(tolerate_catalog=True))
    errors.update(catalog.get("errors", []))
    flows = read("Workflows", lambda: workflows(include_errors=True))
    if flows.get("invalid"):
        errors.add("Workflows")
    state = read("Adapters", lambda: sync(graph=True))
    if state.get("unreadable"):
        errors.add("MCP")
    lib = mapping(read("Library", library))
    index = read("Skills", records)
    roots = {row["id"]: row["label"] for row in read("Sources", sources) if not row["preset"]}
    nodes, edges = {}, {}
    assets = {item["id"]: item for item in catalog.get("assets", [])}
    for key, item in assets.items():
        kind = item["kind"]
        versions = item["versions"]
        node = {
            "id": key, "kind": kind, "name": label(item["name"], key),
            "link": item["link"] or "/registry?asset=" + quote(key, safe=""),
            "registered": bool(item["revision"]),
            "version": versions[-1]["version"] if versions else "",
        }
        if kind == "adapter":
            client = key.split("/", 1)[1]
            node["bound"] = client in state.get("bound", []) if "bound" in state else None
            if client in state.get("unreadable", []):
                node["mcpUnknown"] = True
        nodes[key] = node

    def edge(source, target, kind, version=None):
        if source not in nodes:
            return
        issue = ""
        if target not in nodes:
            module = SOURCES.get(target.split("/")[0])
            if target.startswith("skill/") and target.count("/") == 2:
                module = "Projects"
            issue = "unknown" if module in errors or "Registry" in errors else "missing"
        elif kind == "requires" and version and not any(
            v["version"] == version for v in assets[target]["versions"]
        ):
            issue = "version"
        edges[source, target, kind] = {"source": source, "target": target, "kind": kind,
                                       "issue": issue, "version": version}

    for key, item in assets.items():
        for dep in item["requires"]:
            edge(key, dep["id"], "requires", dep.get("version"))
        if key.startswith("skill/") and key.count("/") == 2 and item["link"]:
            edge("project/" + key.split("/")[1], key, "project")
    for flow in flows.get("items", []):
        for step in flow["steps"]:
            for ref in step["references"]:
                edge("workflow/" + flow["id"], ref["kind"] + "/" + ref["id"], "step")

    for name, record in index.items():
        key = "skill/" + name
        if key not in nodes:
            continue
        node = nodes[key]
        note = mapping(mapping(lib.get("notes")).get(name))
        package = mapping(mapping(lib.get("packages")).get(name))
        repo = label(package.get("repo")).lower()
        root = roots.get(record.source_id)
        project = note.get("project") or mapping(lib.get("projects")).get(name)
        if not project and root:
            project = root
        count = mapping(mapping(lib.get("usage")).get(name)).get("count", 0)
        node.update(
            mine=bool(note.get("mine")), category=label(note.get("category")),
            subcategory=label(note.get("subcategory")), project=label(project),
            uses=count if isinstance(count, int) else 0,
            update=bool(mapping(lib.get("updates")).get(name)), alias=label(record.display_name),
        )
        if REPO.fullmatch(repo) and not {"..", "."}.intersection(repo.split("/")):
            node["repo"] = repo
            repo_id = "repo/" + repo
            group = nodes.setdefault(repo_id, {"id": repo_id, "kind": "repo", "name": repo,
                                               "count": 0, "pending": 0, "link": "/skills?repo=" + quote(repo, safe="")})
            group["count"] += 1
            group["pending"] += int(node["update"])
            edge(repo_id, key, "source")
            if not node["version"]:
                node["version"] = label(package.get("version"))
            node["branch"] = label(package.get("branch"))
        # 与技能页保持相同优先级，显式关闭优先于已安装目录。
        copies = installations.get(name, {})
        for client in CLIENTS:
            shared_item = shared.get(name, {}).get("clients", {}).get(client)
            copy = copies.get(client)
            if shared_item is not None:
                enabled = shared_item.get("enabled")
            elif copy and copy.get("enabled") is not None:
                enabled = copy["enabled"]
            else:
                enabled = name in state.get("skills", {}).get(client, []) or bool(copy)
            if enabled:
                edge("adapter/" + client, key, "enabled")
            if (shared_item or {}).get("status") in ("conflict", "ambiguous") or (copy or {}).get("status") == "different":
                node["conflict"] = True

    for client, services in state.get("mcp", {}).items():
        for service in services:
            edge("adapter/" + client, "tool/" + service, "enabled")
    for client, entry in state.get("instructions", {}).items():
        template = mapping(entry).get("template")
        if isinstance(template, str) and re.fullmatch(r"[\w.-]+", template):
            version = entry.get("version")
            edge("adapter/" + client, "core/" + template, "applied", version if isinstance(version, int) else None)

    nodes["module/registry"] = {"id": "module/registry", "kind": "module", "name": "Registry",
                                "count": len(assets), "link": "/registry"}
    for kind in SOURCES:
        group = "module/" + kind
        members = [key for key, item in assets.items() if item["kind"] == kind]
        nodes[group] = {"id": group, "kind": "module", "name": SOURCES[kind], "count": len(members),
                        "link": "/" + SOURCES[kind].lower()}
        edge("module/registry", group, "member")
        for key in members:
            edge(group, key, "member")
    for key, node in nodes.items():
        if node["kind"] == "repo":
            edge("module/skill", key, "member")
    issues = {e["source"] for e in edges.values() if e["issue"] in ("missing", "version")}
    issues.update(node["id"] for node in nodes.values() if node.get("conflict"))
    stats = {"assets": len(assets), "relations": sum(e["kind"] != "member" for e in edges.values()),
             "issues": len(issues), "updates": sum(bool(n.get("update")) for n in nodes.values())}
    return {"nodes": list(nodes.values()), "edges": list(edges.values()), "errors": sorted(errors), "stats": stats}
