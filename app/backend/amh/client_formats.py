"""CC Switch 三个管理面板使用的客户端格式。"""

import json
import re
from dataclasses import dataclass
from typing import Literal

import tomlkit
import yaml

Client = Literal["claude", "codex", "gemini", "grokbuild", "opencode", "hermes", "pi", "mcode",
                 "kimi", "dsh", "agy", "omp", "copilot", "workbuddy", "codebuddy", "zcode", "qoder"]


@dataclass(frozen=True)
class ClientFormat:
    label: str
    prompt: str = "AGENTS.md"
    mcp_files: tuple[str, ...] = ("mcp.json",)
    mcp_key: str = "mcpServers"
    syntax: str = "json"


CLIENTS = {
    "claude": ClientFormat("Claude Code", "CLAUDE.md", (".claude.json",)),
    "codex": ClientFormat("Codex", mcp_files=("config.toml",), mcp_key="mcp_servers", syntax="toml"),
    "gemini": ClientFormat("Gemini CLI", "GEMINI.md", ("settings.json",)),
    "grokbuild": ClientFormat("Grok Build", mcp_files=("config.toml",), mcp_key="mcp_servers", syntax="toml"),
    "opencode": ClientFormat("OpenCode", mcp_files=("opencode.json", "opencode.jsonc"), mcp_key="mcp", syntax="jsonc"),
    "hermes": ClientFormat("Hermes", "SOUL.md", ("config.yaml",), "mcp_servers", "yaml"),
    "pi": ClientFormat("Pi"),
    "mcode": ClientFormat("MiniMax Code"),
    "kimi": ClientFormat("Kimi Code"),
    "dsh": ClientFormat("DeepSeek Harness", mcp_files=("cordis.patch.yml",), syntax="dsh"),
    "agy": ClientFormat("Antigravity", mcp_files=("mcp_config.json",)),
    "omp": ClientFormat("Oh My Pi"),
    "copilot": ClientFormat("GitHub Copilot CLI", "copilot-instructions.md", ("mcp-config.json",), syntax="jsonc"),
    "workbuddy": ClientFormat("WorkBuddy", mcp_files=("mcp.json", ".mcp.json")),
    "codebuddy": ClientFormat("CodeBuddy Code", "CODEBUDDY.md", (".mcp.json", "mcp.json"), syntax="jsonc"),
    "zcode": ClientFormat("ZCode", mcp_files=("cli/config.json",), mcp_key="servers"),
    "qoder": ClientFormat("Qoder CLI", mcp_files=("settings.json",), syntax="jsonc"),
}
DSH_PLUGIN = "@deepseek-ai/dsh-mcp-client"
NO_SSE = {"codex", "grokbuild", "pi", "omp", "dsh", "opencode"}
SOFT_DISABLE = {"pi", "mcode", "omp", "agy"}
JSONC_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/')
JSONC_COMMA = re.compile(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])')


def read_document(body, syntax):
    if syntax == "toml":
        return tomlkit.parse(body)
    if syntax in ("yaml", "dsh"):
        value = yaml.safe_load(body)
        return value if value is not None else ([] if syntax == "dsh" else {})
    if syntax == "jsonc":
        body = JSONC_TOKEN.sub(lambda item: item[0] if item[0].startswith('"') else " ", body)
        body = JSONC_COMMA.sub(lambda item: item[0] if item[0].startswith('"') else "", body)
    return json.loads(body or "{}")


def dump_document(document, syntax):
    if syntax == "toml":
        return tomlkit.dumps(document).encode("utf-8")
    if syntax in ("yaml", "dsh"):
        return yaml.safe_dump(document, allow_unicode=True, sort_keys=False).encode("utf-8")
    return (json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def dsh_plugins(document):
    """遍历直接声明的插件和 insert 组中的插件。"""
    if not isinstance(document, list):
        raise ValueError("DeepSeek Harness 配置应为列表。")
    for group in document:
        if not isinstance(group, dict):
            continue
        candidates = group.get("insert")
        nested = [(candidates, row) for row in candidates] if isinstance(candidates, list) else []
        for collection, plugin in [(document, group), *nested]:
            if not isinstance(plugin, dict) or plugin.get("name") != DSH_PLUGIN:
                continue
            config = plugin.get("config")
            if not isinstance(config, dict) or not isinstance(config.get("serverName"), str):
                raise ValueError("DeepSeek Harness MCP 缺少服务器标识。")
            yield collection, plugin, config


def dsh_servers(document):
    servers = {}
    for _, plugin, config in dsh_plugins(document):
        id = config["serverName"]
        if id in servers:
            raise ValueError("DeepSeek Harness MCP 存在同名服务器。")
        servers[id] = dict(config, disabled=plugin.get("disabled", False))
    return servers


def change_dsh(document, id, value):
    for collection, plugin, config in dsh_plugins(document):
        if config["serverName"] != id:
            continue
        if value is None:
            collection.remove(plugin)
        else:
            plugin.pop("disabled", None)
            plugin["config"] = dict(value, serverName=id)
        return
    if value is not None:
        plugin_id = f"amh-mcp-{id}"
        if any(isinstance(row, dict) and row.get("id") == plugin_id for row in document):
            raise ValueError("DeepSeek Harness 已存在同名插件标识。")
        document.append({"id": plugin_id, "name": DSH_PLUGIN, "config": dict(value, serverName=id)})


def canonical_spec(config, native):
    """把客户端连接字段转换为库内通用格式，保留其余选项。"""
    config = dict(config)
    kind = config.get("type")
    if native == "opencode" and kind in ("local", "remote"):
        if kind == "local" and isinstance(config.get("command"), list) and config["command"]:
            config["command"], *config["args"] = config["command"]
            if "environment" in config:
                config["env"] = config.pop("environment")
        config["type"] = "stdio" if kind == "local" else "http"
    if native == "gemini" and "httpUrl" in config:
        config.update(url=config.pop("httpUrl"), type="http")
    elif native == "gemini" and "url" in config and not kind:
        config["type"] = "sse"
    if native == "agy" and "serverUrl" in config:
        config.update(url=config.pop("serverUrl"), type="http")
    if native in ("hermes", "dsh", "kimi") and "transport" in config:
        config["type"] = config.pop("transport")
    if "http_headers" in config:
        config["headers"] = config.pop("http_headers")
    if native == "dsh":
        config.pop("serverName", None)
    if config.get("type") == "streamable-http":
        config["type"] = "http"
    return config


def comparable_spec(config, native):
    if not isinstance(config, dict):
        return config
    normalized = canonical_spec(config, native)
    normalized.setdefault("type", "stdio" if "command" in normalized else "http")
    if normalized.get("args") == []:
        normalized.pop("args")
    for flag in ("enabled", "disabled"):
        normalized.pop(flag, None)
    return normalized


def encode_spec(config, target):
    config = dict(config)
    local = "command" in config
    kind = config.get("type") or ("stdio" if local else "http")
    if target in NO_SSE and kind == "sse":
        raise ValueError(f"{CLIENTS[target].label} 不支持 SSE，请使用 Streamable HTTP。")
    if target in ("codex", "grokbuild"):
        config.pop("type", None)
        if "headers" in config:
            config["http_headers"] = config.pop("headers")
    elif target == "gemini":
        config.pop("type", None)
        if not local and kind == "http":
            config["httpUrl"] = config.pop("url")
    elif target == "opencode":
        config["type"] = "local" if local else "remote"
        if local:
            config["command"] = [config["command"], *config.pop("args", [])]
            if "env" in config:
                config["environment"] = config.pop("env")
    elif target == "agy":
        config.pop("type", None)
    elif target in ("hermes", "dsh", "kimi"):
        config.pop("type", None)
        if target == "dsh" or (target == "kimi" and not local) or kind == "sse":
            config["transport"] = "streamable-http" if kind == "http" else kind
    elif target in ("claude", "codebuddy", "copilot", "zcode", "qoder", "mcode", "pi", "omp") or not local:
        config["type"] = kind
    return config
