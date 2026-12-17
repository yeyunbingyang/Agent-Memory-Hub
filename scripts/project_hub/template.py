"""Zero-CDN self-contained offline HTML template for Offline Project Hub."""
from __future__ import annotations

import html
import json
from typing import Any


def _safe_json_for_script(data: dict[str, Any]) -> str:
    raw = json.dumps(data, ensure_ascii=False)
    # Prevent any embedded </script> or HTML tag sequence from breaking out of JSON script block
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2064%2064%22%20fill%3D%22none%22%3E%3Crect%20x%3D%224%22%20y%3D%224%22%20width%3D%2256%22%20height%3D%2256%22%20rx%3D%2215%22%20fill%3D%22%232c266e%22%2F%3E%3Cpath%20d%3D%22M32%2012L49%2021.8V42.2L32%2052L15%2042.2V21.8Z%22%20stroke%3D%22%23b9c2ff%22%20stroke-width%3D%223.2%22%20stroke-linejoin%3D%22round%22%2F%3E%3Cpath%20d%3D%22M32%2019L45%2032L32%2045L19%2032Z%22%20fill%3D%22%236254d8%22%20fill-opacity%3D%220.45%22%20stroke%3D%22%23c8bfff%22%20stroke-width%3D%221.8%22%20stroke-linejoin%3D%22round%22%2F%3E%3Cpath%20d%3D%22M32%2020.5L35.2%2028.8L43.5%2032L35.2%2035.2L32%2043.5L28.8%2035.2L20.5%2032L28.8%2028.8Z%22%20fill%3D%22%23ffe592%22%2F%3E%3Ccircle%20cx%3D%2232%22%20cy%3D%2212%22%20r%3D%222.8%22%20fill%3D%22%23ffe592%22%2F%3E%3Ccircle%20cx%3D%2249%22%20cy%3D%2242.2%22%20r%3D%222.6%22%20fill%3D%22%2393c5fd%22%2F%3E%3Ccircle%20cx%3D%2215%22%20cy%3D%2242.2%22%20r%3D%222.6%22%20fill%3D%22%2386efac%22%2F%3E%3C%2Fsvg%3E">
<title>__TITLE__ — 离线项目中枢</title>
<style>
:root {
  --bg: #f6f7f9;
  --surface: #ffffff;
  --surface-2: #f0f2f6;
  --border: #dfe3eb;
  --text: #18202c;
  --muted: #5c687a;
  --accent: #2563eb;
  --accent-soft: #eff6ff;
  --ok: #15803d;
  --ok-bg: #dcfce7;
  --warn: #b45309;
  --warn-bg: #fef3c7;
  --err: #b91c1c;
  --err-bg: #fee2e2;
  --p1: #2563eb; --p1-bg: #eff6ff;
  --p2: #7c3aed; --p2-bg: #f5f3ff;
  --p3: #059669; --p3-bg: #ecfdf5;
  --p4: #d97706; --p4-bg: #fffbeb;
  --p5: #db2777; --p5-bg: #fdf2f8;
  --radius: 10px;
  --shadow: 0 1px 3px rgba(15,23,42,.06);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

/* Top Health & Search Header */
.topbar { background: var(--surface); border-bottom: 1px solid var(--border); padding: 10px 16px; display: flex; flex-direction: column; gap: 8px; z-index: 10; }
.topbar-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.brand { display: flex; align-items: center; gap: 10px; }
.brand-badge { background: var(--accent); color: #fff; font-weight: 700; font-size: 12px; padding: 4px 8px; border-radius: 6px; letter-spacing: .5px; }
.brand-title { font-size: 16px; font-weight: 700; }
.brand-sub { font-size: 12px; color: var(--muted); }
.health-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pill { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 999px; border: 1px solid var(--border); background: var(--surface-2); cursor: pointer; transition: .15s; }
.pill:hover { border-color: var(--accent); }
.pill.ok { background: var(--ok-bg); color: var(--ok); border-color: #bbf7d0; }
.pill.warn { background: var(--warn-bg); color: var(--warn); border-color: #fde68a; }
.pill.err { background: var(--err-bg); color: var(--err); border-color: #fecaca; }
.mode-actions { display: flex; align-items: center; gap: 8px; }
.btn { border: 1px solid var(--border); background: var(--surface); color: var(--text); font-size: 12px; font-weight: 600; padding: 6px 12px; border-radius: 7px; cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.btn:hover { background: var(--surface-2); border-color: #cbd5e1; }
.btn.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
.btn.primary:hover { filter: brightness(0.95); }

/* Global Filter Bar */
.filter-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.filter-bar input[type="search"] { flex: 1; min-width: 220px; padding: 6px 10px; border: 1px solid var(--border); border-radius: 7px; font-size: 13px; background: var(--bg); color: var(--text); }
.filter-bar select { padding: 6px 8px; border: 1px solid var(--border); border-radius: 7px; font-size: 12px; background: var(--surface); color: var(--text); }

/* Main Workspace */
.workspace { flex: 1; display: grid; grid-template-columns: 270px 1fr; min-height: 0; }
.sidebar { background: var(--surface); border-right: 1px solid var(--border); overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 14px; }
.nav-group-title { font-size: 11px; font-weight: 700; color: var(--muted); text-transform: uppercase; letter-spacing: .6px; margin: 0 0 6px 6px; }
.nav-list { display: flex; flex-direction: column; gap: 3px; }
.nav-item { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 10px; border-radius: 7px; font-size: 13px; cursor: pointer; color: var(--text); border: 1px solid transparent; }
.nav-item:hover { background: var(--surface-2); }
.nav-item.active { background: var(--accent-soft); color: var(--accent); font-weight: 600; border-color: #bfdbfe; }
.nav-item.missing { color: var(--err); }
.nav-item.dim { color: var(--muted); opacity: .75; }
.dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.dot.ok { background: var(--ok); }
.dot.err { background: var(--err); }
.dot.warn { background: var(--warn); }
.dot.dim { background: #cbd5e1; }
.toc-list { margin: 4px 0 6px 14px; border-left: 2px solid var(--border); padding-left: 8px; display: flex; flex-direction: column; gap: 4px; }
.toc-link { font-size: 12px; color: var(--muted); cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.toc-link:hover { color: var(--accent); }

/* Main Content */
.main { overflow-y: auto; padding: 20px 26px 48px; }
.panel { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); box-shadow: var(--shadow); padding: 20px 24px; margin-bottom: 18px; }
.panel-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 16px; flex-wrap: wrap; }
.panel-title { font-size: 20px; font-weight: 700; margin: 0; }
.panel-meta { font-size: 12px; color: var(--muted); margin-top: 4px; }
.tag { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 999px; background: var(--surface-2); color: var(--muted); border: 1px solid var(--border); margin-right: 4px; }

/* Markdown Typography */
.md-body { line-height: 1.72; font-size: 14px; color: var(--text); }
.md-body h1, .md-body h2, .md-body h3, .md-body h4 { margin: 1.3em 0 .6em; line-height: 1.35; }
.md-body h1 { font-size: 22px; border-bottom: 1px solid var(--border); padding-bottom: 6px; }
.md-body h2 { font-size: 17px; border-bottom: 1px solid #edf0f5; padding-bottom: 4px; }
.md-body h3 { font-size: 15px; }
.md-body code { background: var(--surface-2); padding: 2px 5px; border-radius: 4px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12.5px; }
.md-body pre { background: #1e293b; color: #f8fafc; padding: 14px; border-radius: 8px; overflow-x: auto; font-size: 12.5px; line-height: 1.55; }
.md-body pre code { background: transparent; padding: 0; color: inherit; }
.md-body blockquote { margin: 12px 0; padding: 10px 14px; border-left: 4px solid var(--accent); background: var(--accent-soft); border-radius: 0 8px 8px 0; }
.md-body table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 13px; }
.md-body th, .md-body td { border: 1px solid var(--border); padding: 8px 10px; text-align: left; vertical-align: top; }
.md-body th { background: var(--surface-2); font-weight: 600; }
.md-body img { max-width: 100%; border-radius: 8px; border: 1px solid var(--border); margin: 8px 0; }

/* Cards / Timeline / Glossary / Triad */
.grid-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.card { border: 1px solid var(--border); border-radius: 9px; padding: 14px; background: var(--surface); display: flex; flex-direction: column; gap: 6px; }
.card-title { font-size: 14px; font-weight: 700; display: flex; justify-content: space-between; gap: 8px; }
.card-desc { font-size: 13px; color: var(--muted); line-height: 1.55; }
.timeline { border-left: 3px solid var(--accent); padding-left: 18px; display: flex; flex-direction: column; gap: 16px; }
.tl-item { position: relative; background: var(--surface-2); border-radius: 9px; padding: 12px 16px; border: 1px solid var(--border); }
.tl-item::before { content: ""; position: absolute; left: -26px; top: 16px; width: 11px; height: 11px; border-radius: 50%; background: var(--accent); border: 2px solid #fff; }
.tl-date { font-size: 12px; font-weight: 700; color: var(--accent); }
.tl-title { font-size: 15px; font-weight: 700; margin: 2px 0 6px; }

/* Prototype Preview */
.proto-tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
.proto-frame-wrap { border: 1px solid var(--border); border-radius: 10px; overflow: hidden; background: #fff; }
.proto-toolbar { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; background: var(--surface-2); border-bottom: 1px solid var(--border); gap: 8px; flex-wrap: wrap; }
.proto-iframe { width: 100%; height: 640px; border: 0; display: block; margin: 0 auto; background: #fff; transition: width .2s; }

/* Swimlane Workflow Canvas */
.wf-layout { display: grid; grid-template-columns: 1fr 310px; gap: 14px; align-items: start; }
.wf-stage-wrap { border: 1px solid var(--border); border-radius: 10px; background: #fafbfd; overflow: auto; max-height: 680px; position: relative; }
.wf-stage { position: relative; transform-origin: 0 0; }
.wf-lane { position: absolute; border-radius: 12px; border: 1.5px dashed #cbd5e1; padding: 10px 14px; }
.wf-lane-head { display: flex; align-items: baseline; gap: 8px; }
.wf-lane-tag { font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 5px; color: #fff; }
.wf-lane-title { font-size: 14px; font-weight: 700; }
.wf-lane-sub { font-size: 11.5px; color: var(--muted); }
.wf-node { position: absolute; width: 220px; background: #fff; border: 1.5px solid var(--border); border-radius: 10px; padding: 10px 12px; cursor: pointer; box-shadow: 0 2px 6px rgba(15,23,42,.06); transition: .15s; }
.wf-node:hover, .wf-node.selected { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(37,99,235,.14); }
.wf-node-title { font-size: 13px; font-weight: 700; margin-bottom: 4px; }
.wf-node-note { font-size: 11.5px; color: var(--muted); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.wf-inspector { border: 1px solid var(--border); border-radius: 10px; padding: 14px; background: var(--surface); position: sticky; top: 0; }
.wf-svg { position: absolute; inset: 0; pointer-events: none; }

/* Search Results */
.search-results { display: flex; flex-direction: column; gap: 8px; }
.sr-item { border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; cursor: pointer; background: var(--surface); }
.sr-item:hover { border-color: var(--accent); background: var(--accent-soft); }
.hidden { display: none !important; }
@media (max-width: 960px) {
  .workspace { grid-template-columns: 1fr; }
  .sidebar { max-height: 220px; border-right: 0; border-bottom: 1px solid var(--border); }
  .wf-layout { grid-template-columns: 1fr; }
}
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-row">
    <div class="brand">
      <span class="brand-badge">PROJECT HUB</span>
      <div>
        <div class="brand-title" id="proj-name"></div>
        <div class="brand-sub" id="proj-sub"></div>
      </div>
    </div>
    <div class="health-bar" id="health-bar"></div>
    <div class="mode-actions">
      <span class="brand-sub" id="mode-label"></span>
      <label class="btn primary" for="dir-picker">选择本地目录刷新</label>
      <input id="dir-picker" type="file" webkitdirectory directory multiple class="hidden">
    </div>
  </div>
  <div class="filter-bar">
    <input id="search-input" type="search" placeholder="全局全文检索：文档标题、正文、术语、工作流步骤...">
    <select id="filter-section"><option value="all">全部板块</option></select>
    <select id="filter-status">
      <option value="all">全部状态</option>
      <option value="required">必选骨架</option>
      <option value="recommended">推荐板块</option>
      <option value="extra">动态扩展</option>
      <option value="orphan">游离文件</option>
    </select>
    <select id="filter-type">
      <option value="all">全部类型</option>
      <option value=".md">Markdown</option>
      <option value=".html">HTML 原型</option>
      <option value="workflow">泳道工作流</option>
      <option value="image">图片 / SVG</option>
      <option value=".pdf">PDF</option>
    </select>
    <button class="btn" id="clear-filter-btn">重置</button>
  </div>
</header>

<div class="workspace">
  <aside class="sidebar" id="sidebar"></aside>
  <main class="main" id="main-view"></main>
</div>

<script type="application/json" id="hub-snapshot">__SNAPSHOT_JSON__</script>
<script>
(function() {
  let state = JSON.parse(document.getElementById("hub-snapshot").textContent);
  let activeView = { kind: "doc", id: (state.documents[0] && state.documents[0].id) || "audit" };
  let wfZoom = 0.72;
  let selectedWfNodeId = null;
  let activeProtoIdx = 0;
  let showArchivedProtos = false;
  let protoWidth = "100%";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function safeUrl(raw, allowDataImage) {
    const val = String(raw || "").trim();
    const low = val.replace(/[\u0000-\u0020]+/g, "").toLowerCase();
    if (/^(javascript|vbscript):/i.test(low)) return "#";
    if (/^data:/i.test(low) && !(allowDataImage && /^data:image\//i.test(low))) return "#";
    return val;
  }

  function renderInline(text) {
    let out = esc(text);
    out = out.replace(/!\[([^\]]*)\]\(([^)]+)\)/g, function(_, alt, src) {
      return '<img alt="' + alt + '" src="' + safeUrl(src, true) + '">';
    });
    out = out.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function(_, label, href) {
      const clean = safeUrl(href, false);
      if (clean === "#") return '<span title="已拦截不安全链接">' + label + '</span>';
      if (/^(https?:|mailto:)/i.test(clean)) {
        return '<a href="' + clean + '" target="_blank" rel="noopener">' + label + '</a>';
      }
      return '<a href="' + clean + '" data-doc-link="' + clean + '">' + label + '</a>';
    });
    out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    return out;
  }

  function renderMarkdown(md) {
    const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
    const toc = [];
    let htmlOut = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*```/.test(line)) {
        const lang = line.trim().slice(3).trim();
        let code = [];
        i++;
        while (i < lines.length && !/^\s*```/.test(lines[i])) {
          code.push(lines[i]);
          i++;
        }
        htmlOut.push('<pre><code data-lang="' + esc(lang) + '">' + esc(code.join("\n")) + "</code></pre>");
        i++;
        continue;
      }
      const hm = line.match(/^(#{1,4})\s+(.+)$/);
      if (hm) {
        const lvl = hm[1].length;
        const txt = hm[2].trim();
        const hid = "h-" + toc.length + "-" + txt.toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/g, "-");
        if (lvl === 2 || lvl === 3) toc.push({ id: hid, level: lvl, text: txt });
        htmlOut.push("<h" + lvl + ' id="' + hid + '">' + renderInline(txt) + "</h" + lvl + ">");
        i++;
        continue;
      }
      if (/^---+$/.test(line.trim())) {
        htmlOut.push("<hr>");
        i++;
        continue;
      }
      if (line.trim().startsWith(">")) {
        let bq = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          bq.push(lines[i].trim().replace(/^>\s?/, ""));
          i++;
        }
        htmlOut.push("<blockquote>" + bq.map(renderInline).join("<br>") + "</blockquote>");
        continue;
      }
      if (line.includes("|") && i + 1 < lines.length && /^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$/.test(lines[i + 1])) {
        const splitRow = (r) => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
        const headers = splitRow(line);
        i += 2;
        let rows = [];
        while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        htmlOut.push(
          "<table><thead><tr>" + headers.map((h) => "<th>" + renderInline(h) + "</th>").join("") +
          "</tr></thead><tbody>" +
          rows.map((r) => "<tr>" + r.map((c) => "<td>" + renderInline(c) + "</td>").join("") + "</tr>").join("") +
          "</tbody></table>"
        );
        continue;
      }
      if (/^\s*[-*+]\s+/.test(line)) {
        let items = [];
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
          i++;
        }
        htmlOut.push("<ul>" + items.map((it) => "<li>" + renderInline(it) + "</li>").join("") + "</ul>");
        continue;
      }
      if (!line.trim()) {
        i++;
        continue;
      }
      let para = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|---+$|>|\s*[-*+]\s)/.test(lines[i])) {
        para.push(lines[i]);
        i++;
      }
      htmlOut.push("<p>" + para.map(renderInline).join("<br>") + "</p>");
    }
    return { html: htmlOut.join("\n"), toc };
  }

  function renderHeader() {
    const proj = state.project || {};
    document.getElementById("proj-name").textContent = proj.name || proj.id || "Offline Project Hub";
    document.getElementById("proj-sub").textContent = proj.summary || "";
    document.getElementById("mode-label").textContent =
      state.mode === "live" ? "本地实时目录模式" : "离线快照 · " + (state.generatedAt || "");

    const s = (state.audit && state.audit.summary) || {};
    const hb = document.getElementById("health-bar");
    const reqCls = (s.requiredPresent >= s.requiredTotal) ? "ok" : "err";
    const orpCls = (s.orphanCount || 0) > 0 ? "warn" : "ok";
    const brkCls = (s.brokenLinkCount || 0) > 0 ? "warn" : "ok";
    hb.innerHTML =
      '<span class="pill ' + reqCls + '" data-jump="audit">必选骨架 ' + (s.requiredPresent || 0) + '/' + (s.requiredTotal || 5) + '</span>' +
      '<span class="pill" data-jump="audit">推荐板块 ' + (s.recommendedPresent || 0) + '/' + (s.recommendedTotal || 5) + '</span>' +
      '<span class="pill ' + orpCls + '" data-jump="audit">游离文件 ' + (s.orphanCount || 0) + '</span>' +
      '<span class="pill ' + brkCls + '" data-jump="audit">死链告警 ' + (s.brokenLinkCount || 0) + '</span>' +
      '<span class="pill" data-jump="glossary">术语词条 ' + (s.glossaryTermCount || 0) + '</span>';
    hb.querySelectorAll("[data-jump]").forEach((el) => {
      el.onclick = () => {
        const target = el.getAttribute("data-jump");
        if (target === "glossary") {
          const g = state.documents.find((d) => d.section === "glossary");
          activeView = g ? { kind: "doc", id: g.id } : { kind: "audit" };
        } else {
          activeView = { kind: "audit" };
        }
        renderAll();
      };
    });

    const secSel = document.getElementById("filter-section");
    const existingVal = secSel.value;
    const seen = new Map();
    state.documents.forEach((d) => seen.set(d.section, d.sectionLabel));
    secSel.innerHTML = '<option value="all">全部板块</option>' +
      Array.from(seen.entries()).map(([k, v]) => '<option value="' + esc(k) + '">' + esc(v) + '</option>').join("") +
      '<option value="workflows">泳道工作流</option><option value="prototypes">前端原型三件套</option><option value="extra">动态扩展槽</option>';
    secSel.value = existingVal || "all";
  }

  function renderSidebar() {
    const sb = document.getElementById("sidebar");
    const groups = new Map();
    state.documents.forEach((d) => {
      if (!groups.has(d.sectionLabel)) groups.set(d.sectionLabel, []);
      groups.get(d.sectionLabel).push(d);
    });

    let htmlParts = [];
    groups.forEach((docs, label) => {
      htmlParts.push('<div><div class="nav-group-title">' + esc(label) + '</div><div class="nav-list">');
      docs.forEach((d) => {
        const isAct = activeView.kind === "doc" && activeView.id === d.id;
        const dotCls = d.exists ? "ok" : (d.required ? "err" : "dim");
        const itemCls = "nav-item" + (isAct ? " active" : "") + (!d.exists ? (d.required ? " missing" : " dim") : "");
        htmlParts.push(
          '<div class="' + itemCls + '" data-kind="doc" data-id="' + esc(d.id) + '">' +
          '<span>' + esc(d.title) + '</span><span class="dot ' + dotCls + '"></span></div>'
        );
        if (isAct && d.exists) {
          const parsed = renderMarkdown(d.content);
          if (parsed.toc.length) {
            htmlParts.push('<div class="toc-list">' +
              parsed.toc.slice(0, 16).map((t) => '<a class="toc-link" href="#' + esc(t.id) + '">' + esc(t.text) + '</a>').join("") +
              '</div>');
          }
        }
      });
      htmlParts.push("</div></div>");
    });

    if (state.workflows && state.workflows.length) {
      htmlParts.push('<div><div class="nav-group-title">泳道工作流画布</div><div class="nav-list">');
      state.workflows.forEach((wf) => {
        const isAct = activeView.kind === "workflow" && activeView.id === wf.id;
        htmlParts.push(
          '<div class="nav-item' + (isAct ? " active" : "") + '" data-kind="workflow" data-id="' + esc(wf.id) + '">' +
          '<span>' + esc(wf.title) + '</span><span class="dot ' + (wf.exists ? "ok" : "warn") + '"></span></div>'
        );
      });
      htmlParts.push("</div></div>");
    }

    if (state.prototypes && state.prototypes.length) {
      const isAct = activeView.kind === "prototypes";
      htmlParts.push(
        '<div><div class="nav-group-title">前端设计三件套</div><div class="nav-list">' +
        '<div class="nav-item' + (isAct ? " active" : "") + '" data-kind="prototypes" data-id="prototypes">' +
        '<span>风格样张与原始原型 (' + state.prototypes.length + ')</span><span class="dot ok"></span></div>' +
        '</div></div>'
      );
    }

    if (state.extras && state.extras.length) {
      htmlParts.push('<div><div class="nav-group-title">动态扩展槽 (' + state.extras.length + ')</div><div class="nav-list">');
      state.extras.forEach((ex) => {
        const isAct = activeView.kind === "extra" && activeView.id === ex.path;
        htmlParts.push(
          '<div class="nav-item' + (isAct ? " active" : "") + '" data-kind="extra" data-id="' + esc(ex.path) + '">' +
          '<span>' + esc(ex.title) + '</span><span class="tag">' + esc(ex.group) + '</span></div>'
        );
      });
      htmlParts.push("</div></div>");
    }

    const isAudit = activeView.kind === "audit";
    const errCount = (state.audit && state.audit.summary && state.audit.summary.errorCount) || 0;
    htmlParts.push(
      '<div><div class="nav-group-title">治理与体检</div><div class="nav-list">' +
      '<div class="nav-item' + (isAudit ? " active" : "") + '" data-kind="audit" data-id="audit">' +
      '<span>合规体检报告</span><span class="dot ' + (errCount ? "err" : "ok") + '"></span></div>' +
      '</div></div>'
    );

    sb.innerHTML = htmlParts.join("");
    sb.querySelectorAll(".nav-item").forEach((el) => {
      el.onclick = () => {
        activeView = { kind: el.getAttribute("data-kind"), id: el.getAttribute("data-id") };
        selectedWfNodeId = null;
        renderAll();
      };
    });
  }

  function hasActiveFilter() {
    return (
      document.getElementById("search-input").value.trim() !== "" ||
      document.getElementById("filter-section").value !== "all" ||
      document.getElementById("filter-status").value !== "all" ||
      document.getElementById("filter-type").value !== "all"
    );
  }

  function renderSearchResults() {
    const q = document.getElementById("search-input").value.trim().toLowerCase();
    const sec = document.getElementById("filter-section").value;
    const status = document.getElementById("filter-status").value;
    const ftype = document.getElementById("filter-type").value;

    const pool = [];
    state.documents.forEach((d) => pool.push({
      kind: "doc", id: d.id, title: d.title, path: d.path, section: d.section, status: d.status,
      type: d.ext, text: d.content || "", badge: d.sectionLabel,
    }));
    (state.workflows || []).forEach((w) => pool.push({
      kind: "workflow", id: w.id, title: w.title, path: w.path, section: "workflows", status: "recommended",
      type: "workflow", text: JSON.stringify(w.parsed && w.parsed.data ? w.parsed.data.steps : []), badge: "泳道工作流",
    }));
    (state.prototypes || []).forEach((p, idx) => pool.push({
      kind: "prototypes", id: String(idx), title: p.title, path: p.path, section: "prototypes", status: "recommended",
      type: /\.(png|jpg|jpeg|webp|svg)$/i.test(p.ext) ? "image" : p.ext, text: (p.tags || []).join(" "), badge: p.role,
    }));
    (state.extras || []).forEach((ex) => pool.push({
      kind: "extra", id: ex.path, title: ex.title, path: ex.path, section: "extra", status: "extra",
      type: /\.(png|jpg|jpeg|webp|svg)$/i.test(ex.ext) ? "image" : ex.ext, text: ex.inlineText || "", badge: ex.group,
    }));
    ((state.audit && state.audit.orphanFiles) || []).forEach((o) => pool.push({
      kind: "audit", id: "audit", title: o.path, path: o.path, section: "audit", status: "orphan",
      type: /\.(png|jpg|jpeg|webp|svg)$/i.test(o.ext) ? "image" : o.ext, text: o.suggestion || "", badge: "游离文件",
    }));

    const hits = pool.filter((item) => {
      if (sec !== "all" && item.section !== sec) return false;
      if (status !== "all" && item.status !== status) return false;
      if (ftype !== "all" && item.type !== ftype) return false;
      if (q) {
        const hay = (item.title + " " + item.path + " " + item.text).toLowerCase();
        return hay.includes(q);
      }
      return true;
    });

    const main = document.getElementById("main-view");
    main.innerHTML =
      '<div class="panel"><div class="panel-header"><div><h2 class="panel-title">全局筛选结果 (' + hits.length + ')</h2>' +
      '<div class="panel-meta">点击任意条目立即跳转至对应文档、原型、工作流或体检位置</div></div></div>' +
      '<div class="search-results">' +
      (hits.length ? hits.map((h) =>
        '<div class="sr-item" data-kind="' + esc(h.kind) + '" data-id="' + esc(h.id) + '">' +
        '<div><strong>' + esc(h.title) + '</strong> <span class="tag">' + esc(h.badge) + '</span> <span class="tag">' + esc(h.status) + '</span></div>' +
        '<div class="panel-meta">' + esc(h.path) + '</div></div>'
      ).join("") : '<p class="panel-meta">未找到匹配的文档或资源。</p>') +
      '</div></div>';

    main.querySelectorAll(".sr-item").forEach((el) => {
      el.onclick = () => {
        const k = el.getAttribute("data-kind");
        const id = el.getAttribute("data-id");
        if (k === "prototypes") activeProtoIdx = Number(id) || 0;
        activeView = { kind: k, id };
        document.getElementById("search-input").value = "";
        document.getElementById("filter-section").value = "all";
        document.getElementById("filter-status").value = "all";
        document.getElementById("filter-type").value = "all";
        renderAll();
      };
    });
  }

  function renderWorkflowView(wf) {
    const main = document.getElementById("main-view");
    if (!wf || !wf.exists || !wf.parsed || !wf.parsed.valid) {
      main.innerHTML = '<div class="panel"><h2 class="panel-title">' + esc(wf ? wf.title : "工作流") +
        '</h2><p class="panel-meta">' + esc((wf && wf.parsed && wf.parsed.error) || "工作流文件不存在") + '</p></div>';
      return;
    }
    const data = wf.parsed.data;
    const graph = data.graph || { nodes: [], edges: [] };
    const lanes = (graph.nodes || []).filter((n) => n.type === "lane");
    const stepNodes = (graph.nodes || []).filter((n) => n.type !== "lane");
    const edges = graph.edges || [];

    if (!selectedWfNodeId && stepNodes.length) selectedWfNodeId = stepNodes[0].id;
    const selectedNode = stepNodes.find((n) => n.id === selectedWfNodeId) || stepNodes[0] || null;

    let maxX = 1100, maxY = 560;
    lanes.forEach((l) => {
      const w = (l.data && l.data.width) || 960;
      const h = (l.data && l.data.height) || 210;
      maxX = Math.max(maxX, (l.x || 0) + w + 40);
      maxY = Math.max(maxY, (l.y || 0) + h + 40);
    });
    stepNodes.forEach((n) => {
      maxX = Math.max(maxX, (n.x || 0) + 260);
      maxY = Math.max(maxY, (n.y || 0) + 140);
    });

    const nodeCenter = (id) => {
      const n = stepNodes.find((x) => x.id === id);
      if (!n) return null;
      return { x: (n.x || 0) + 110, y: (n.y || 0) + 46 };
    };

    const toneColor = (t) => ({ p1: "var(--p1)", p2: "var(--p2)", p3: "var(--p3)", p4: "var(--p4)", p5: "var(--p5)" }[t] || "var(--accent)");
    const toneBg = (t) => ({ p1: "var(--p1-bg)", p2: "var(--p2-bg)", p3: "var(--p3-bg)", p4: "var(--p4-bg)", p5: "var(--p5-bg)" }[t] || "var(--surface-2)");

    const svgEdges = edges.map((e) => {
      const a = nodeCenter(e.source);
      const b = nodeCenter(e.target);
      if (!a || !b) return "";
      const mx = (a.x + b.x) / 2;
      const my = (a.y + b.y) / 2;
      return (
        '<path d="M ' + a.x + ' ' + a.y + ' C ' + mx + ' ' + a.y + ', ' + mx + ' ' + b.y + ', ' + b.x + ' ' + b.y + '" ' +
        'fill="none" stroke="#64748b" stroke-width="2" marker-end="url(#wf-arrow)" />' +
        (e.label ? '<text x="' + mx + '" y="' + (my - 6) + '" font-size="11" fill="#334155" text-anchor="middle">' + esc(e.label) + '</text>' : "")
      );
    }).join("");

    const lanesHtml = lanes.map((l) => {
      const d = l.data || {};
      return (
        '<div class="wf-lane" style="left:' + (l.x || 0) + 'px;top:' + (l.y || 0) + 'px;width:' + (d.width || 960) + 'px;height:' + (d.height || 210) + 'px;background:' + toneBg(d.tone) + ';border-color:' + toneColor(d.tone) + ';">' +
        '<div class="wf-lane-head">' +
        '<span class="wf-lane-tag" style="background:' + toneColor(d.tone) + ';">' + esc(d.tag || l.id) + '</span>' +
        '<span class="wf-lane-title">' + esc(d.label || l.label) + '</span>' +
        '<span class="wf-lane-sub">' + esc(d.subtitle || "") + '</span></div></div>'
      );
    }).join("");

    const nodesHtml = stepNodes.map((n) => {
      const d = n.data || {};
      const sel = selectedNode && selectedNode.id === n.id ? " selected" : "";
      return (
        '<div class="wf-node' + sel + '" data-wf-node="' + esc(n.id) + '" style="left:' + (n.x || 0) + 'px;top:' + (n.y || 0) + 'px;">' +
        '<div class="wf-node-title">' + esc(d.label || n.label) + '</div>' +
        '<div class="wf-node-note">' + esc(d.note || "") + '</div></div>'
      );
    }).join("");

    const inspectorHtml = selectedNode ? (
      '<div class="wf-inspector">' +
      '<div class="tag">' + esc((selectedNode.data && selectedNode.data.phase) || "步骤节点") + '</div>' +
      '<h3 style="margin:8px 0 6px;">' + esc((selectedNode.data && selectedNode.data.label) || selectedNode.label) + '</h3>' +
      '<p style="font-size:13px;line-height:1.65;color:var(--text);">' + esc((selectedNode.data && selectedNode.data.note) || "暂无说明") + '</p>' +
      ((selectedNode.data && selectedNode.data.refs && selectedNode.data.refs.length)
        ? '<div style="margin-top:10px;"><div class="panel-meta" style="margin-bottom:4px;">关联引用</div>' +
          selectedNode.data.refs.map((r) => '<span class="tag">' + esc(r) + '</span>').join("") + '</div>'
        : "") +
      '</div>'
    ) : "";

    main.innerHTML =
      '<div class="panel">' +
      '<div class="panel-header"><div><h2 class="panel-title">' + esc(wf.title) + '</h2>' +
      '<div class="panel-meta">' + esc(data.description || wf.path) + '</div></div>' +
      '<div style="display:flex;gap:6px;align-items:center;">' +
      '<button class="btn" id="wf-zoom-out">-</button>' +
      '<span class="panel-meta">' + Math.round(wfZoom * 100) + '%</span>' +
      '<button class="btn" id="wf-zoom-in">+</button>' +
      (wf.companionDoc ? '<button class="btn" id="wf-open-doc">查看配套红线文档</button>' : "") +
      '</div></div>' +
      '<div class="wf-layout">' +
      '<div class="wf-stage-wrap"><div class="wf-stage" style="width:' + maxX + 'px;height:' + maxY + 'px;transform:scale(' + wfZoom + ');">' +
      lanesHtml +
      '<svg class="wf-svg" width="' + maxX + '" height="' + maxY + '"><defs><marker id="wf-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b"/></marker></defs>' + svgEdges + '</svg>' +
      nodesHtml +
      '</div></div>' +
      inspectorHtml +
      '</div></div>';

    document.getElementById("wf-zoom-out").onclick = () => { wfZoom = Math.max(0.4, +(wfZoom - 0.1).toFixed(2)); renderWorkflowView(wf); };
    document.getElementById("wf-zoom-in").onclick = () => { wfZoom = Math.min(1.2, +(wfZoom + 0.1).toFixed(2)); renderWorkflowView(wf); };
    const docBtn = document.getElementById("wf-open-doc");
    if (docBtn) {
      docBtn.onclick = () => {
        const target = state.documents.find((d) => d.path === wf.companionDoc);
        if (target) { activeView = { kind: "doc", id: target.id }; renderAll(); }
      };
    }
    main.querySelectorAll("[data-wf-node]").forEach((el) => {
      el.onclick = () => { selectedWfNodeId = el.getAttribute("data-wf-node"); renderWorkflowView(wf); };
    });
  }

  function renderPrototypesView() {
    const main = document.getElementById("main-view");
    const all = state.prototypes || [];
    const visible = all.filter((p) => showArchivedProtos || p.role !== "prototype-archive");
    const list = visible.length ? visible : all;
    if (activeProtoIdx >= list.length) activeProtoIdx = 0;
    const cur = list[activeProtoIdx];
    const archivedCount = all.filter((p) => p.role === "prototype-archive").length;

    const roleLabel = (r) => ({ "style-specimen": "风格样张", "prototype-active": "活跃原型", "prototype-archive": "历史归档" }[r] || r);

    let previewHtml = '<p class="panel-meta">暂无已登记原型。</p>';
    if (cur) {
      if (cur.ext === ".html" || cur.ext === ".htm") {
        const frameBody = cur.inlineHtml
          ? '<iframe class="proto-iframe" style="width:' + protoWidth + ';" sandbox="allow-scripts allow-forms allow-popups" srcdoc="' + esc(cur.inlineHtml) + '"></iframe>'
          : '<iframe class="proto-iframe" style="width:' + protoWidth + ';" sandbox="allow-scripts allow-forms allow-popups" src="' + esc(cur.href) + '"></iframe>';
        previewHtml =
          '<div class="proto-frame-wrap"><div class="proto-toolbar">' +
          '<div><strong>' + esc(cur.title) + '</strong> <span class="tag">' + esc(roleLabel(cur.role)) + '</span>' +
          (cur.externalOnly ? ' <span class="tag">超过内联阈值，使用相对路径预览</span>' : "") + '</div>' +
          '<div style="display:flex;gap:6px;">' +
          '<button class="btn" data-vw="100%">桌面</button><button class="btn" data-vw="820px">平板</button><button class="btn" data-vw="390px">手机</button>' +
          '<a class="btn" href="' + esc(cur.href) + '" target="_blank" rel="noopener">新窗口打开</a></div></div>' +
          frameBody + '</div>';
      } else {
        const src = cur.dataUri || cur.href;
        previewHtml = '<div class="panel"><img src="' + esc(src) + '" alt="' + esc(cur.title) + '" style="max-width:100%;border-radius:8px;"></div>';
      }
    }

    main.innerHTML =
      '<div class="panel"><div class="panel-header"><div><h2 class="panel-title">前端设计三件套 · 风格样张与原始原型</h2>' +
      '<div class="panel-meta">风格（美观）与交互（功能组件）分离预览；所有 HTML 均在 sandbox iframe 内安全隔离</div></div>' +
      (archivedCount ? '<button class="btn" id="toggle-archive">' + (showArchivedProtos ? "折叠历史归档" : "展开历史归档 (" + archivedCount + ")") + '</button>' : "") +
      '</div><div class="proto-tabs">' +
      list.map((p, idx) =>
        '<button class="btn' + (idx === activeProtoIdx ? " primary" : "") + '" data-pidx="' + idx + '">' +
        esc(p.title) + ' · ' + esc(roleLabel(p.role)) + '</button>'
      ).join("") + '</div>' + previewHtml + '</div>';

    const tbtn = document.getElementById("toggle-archive");
    if (tbtn) tbtn.onclick = () => { showArchivedProtos = !showArchivedProtos; activeProtoIdx = 0; renderPrototypesView(); };
    main.querySelectorAll("[data-pidx]").forEach((b) => {
      b.onclick = () => { activeProtoIdx = Number(b.getAttribute("data-pidx")); renderPrototypesView(); };
    });
    main.querySelectorAll("[data-vw]").forEach((b) => {
      b.onclick = () => { protoWidth = b.getAttribute("data-vw"); renderPrototypesView(); };
    });
  }

  function renderDocView(doc) {
    const main = document.getElementById("main-view");
    if (!doc) { renderAuditView(); return; }
    if (!doc.exists) {
      main.innerHTML = '<div class="panel"><h2 class="panel-title">' + esc(doc.title) + '</h2>' +
        '<p class="panel-meta">规范路径：<code>' + esc(doc.path) + '</code>（当前尚未创建）</p></div>';
      return;
    }

    let extraHtml = "";
    if (doc.section === "glossary" && state.structured && state.structured.glossary && !state.structured.glossary.fallback) {
      const entries = state.structured.glossary.entries;
      extraHtml =
        '<div class="panel"><div class="panel-header"><div><h3 class="panel-title" style="font-size:16px;">术语卡片词典 (' + entries.length + ')</h3></div>' +
        '<input id="glossary-filter" type="search" placeholder="筛选术语或定义..." style="padding:6px 10px;border:1px solid var(--border);border-radius:7px;"></div>' +
        '<div class="grid-cards" id="glossary-cards">' +
        entries.map((e) =>
          '<div class="card" data-gtext="' + esc((e.term + " " + e.alias + " " + e.definition + " " + e.category).toLowerCase()) + '">' +
          '<div class="card-title"><span>' + esc(e.term) + '</span><span class="tag">' + esc(e.category) + '</span></div>' +
          (e.alias ? '<div class="panel-meta">' + esc(e.alias) + '</div>' : "") +
          '<div class="card-desc">' + esc(e.definition) + '</div></div>'
        ).join("") + '</div></div>';
    } else if (doc.section === "buildLog" && state.structured && state.structured.buildLog && !state.structured.buildLog.fallback) {
      const entries = state.structured.buildLog.entries;
      extraHtml =
        '<div class="panel"><h3 class="panel-title" style="font-size:16px;margin-bottom:14px;">制作上下文时间轴</h3><div class="timeline">' +
        entries.map((e) =>
          '<div class="tl-item"><div class="tl-date">' + esc(e.date) + '</div><div class="tl-title">' + esc(e.title) + '</div>' +
          (e.summary ? '<div class="card-desc">' + esc(e.summary) + '</div>' : "") +
          (e.items && e.items.length ? '<ul>' + e.items.map((it) => '<li>' + renderInline(it) + '</li>').join("") + '</ul>' : "") +
          '</div>'
        ).join("") + '</div></div>';
    } else if (doc.section === "techRoadmap" && state.structured && state.structured.techRoadmap && !state.structured.techRoadmap.fallback) {
      const rm = state.structured.techRoadmap;
      extraHtml =
        '<div class="panel"><h3 class="panel-title" style="font-size:16px;margin-bottom:12px;">技术栈与演进视图</h3>' +
        (rm.stack.length ? '<div class="grid-cards" style="margin-bottom:14px;">' + rm.stack.map((st) =>
          '<div class="card"><div class="card-title"><span>' + esc(st.tech) + '</span><span class="tag">' + esc(st.status) + '</span></div>' +
          '<div class="panel-meta">' + esc(st.layer) + '</div><div class="card-desc">' + esc(st.purpose) + '</div></div>'
        ).join("") + '</div>' : "") +
        (rm.milestones.length ? '<div class="grid-cards">' + rm.milestones.map((m) =>
          '<div class="card"><div class="card-title">' + esc(m.stage) + '</div><ul>' + m.items.map((it) => '<li>' + renderInline(it) + '</li>').join("") + '</ul></div>'
        ).join("") + '</div>' : "") +
        '</div>';
    } else if (doc.section === "agents") {
      const declared = state.declaredSkills || [];
      const locals = state.localSkills || [];
      if (declared.length || locals.length) {
        extraHtml =
          '<div class="panel"><h3 class="panel-title" style="font-size:16px;margin-bottom:12px;">项目依赖技能与本地 Skills 来源</h3>' +
          (declared.length ? '<div class="grid-cards" style="margin-bottom:12px;">' + declared.map((sk) =>
            '<div class="card"><div class="card-title"><span>' + esc(sk.name) + '</span><span class="tag">' + esc(sk.library || "技能库") + '</span></div>' +
            '<div class="card-desc">' + esc(sk.purpose || "") + '</div></div>'
          ).join("") + '</div>' : "") +
          (locals.length ? '<div class="panel-meta" style="margin-bottom:6px;">仓库内置 Skills</div><div class="grid-cards">' + locals.map((sk) =>
            '<div class="card"><div class="card-title"><span>' + esc(sk.name) + '</span><span class="tag">local</span></div>' +
            '<div class="panel-meta">' + esc(sk.path) + '</div><div class="card-desc">' + esc(sk.description || "") + '</div></div>'
          ).join("") + '</div>' : "") +
          '</div>';
      }
    }

    const parsed = renderMarkdown(doc.content);
    main.innerHTML =
      extraHtml +
      '<div class="panel"><div class="panel-header"><div><h2 class="panel-title">' + esc(doc.title) + '</h2>' +
      '<div class="panel-meta">' + esc(doc.path) + ' · ' + esc(doc.sectionLabel) + '</div></div></div>' +
      '<div class="md-body">' + parsed.html + '</div></div>';

    const gf = document.getElementById("glossary-filter");
    if (gf) {
      gf.oninput = () => {
        const kw = gf.value.trim().toLowerCase();
        document.querySelectorAll("#glossary-cards .card").forEach((c) => {
          c.classList.toggle("hidden", kw !== "" && !c.getAttribute("data-gtext").includes(kw));
        });
      };
    }
    main.querySelectorAll("[data-doc-link]").forEach((a) => {
      a.onclick = (ev) => {
        const raw = a.getAttribute("data-doc-link").split("#")[0].replace(/^\.\//, "");
        const hit = state.documents.find((d) => d.path === raw || d.path.endsWith("/" + raw));
        if (hit) {
          ev.preventDefault();
          activeView = { kind: "doc", id: hit.id };
          renderAll();
        }
      };
    });
  }

  function renderExtraView(path) {
    const main = document.getElementById("main-view");
    const ex = (state.extras || []).find((x) => x.path === path);
    if (!ex) { renderAuditView(); return; }
    let body = "";
    if (ex.ext === ".md") {
      body = '<div class="md-body">' + renderMarkdown(ex.inlineText || "").html + '</div>';
    } else if (ex.ext === ".html" || ex.ext === ".htm") {
      body = ex.inlineHtml
        ? '<iframe class="proto-iframe" sandbox="allow-scripts allow-forms allow-popups" srcdoc="' + esc(ex.inlineHtml) + '"></iframe>'
        : '<iframe class="proto-iframe" sandbox="allow-scripts allow-forms allow-popups" src="' + esc(ex.href) + '"></iframe>';
    } else if (ex.dataUri) {
      body = '<img src="' + esc(ex.dataUri) + '" style="max-width:100%;border-radius:8px;">';
    } else {
      body = '<p class="panel-meta">外部/大文件资源：<a href="' + esc(ex.href) + '" target="_blank">' + esc(ex.path) + '</a></p>';
    }
    main.innerHTML = '<div class="panel"><div class="panel-header"><div><h2 class="panel-title">' + esc(ex.title) + '</h2>' +
      '<div class="panel-meta">' + esc(ex.path) + ' · ' + esc(ex.group) + '</div></div></div>' + body + '</div>';
  }

  function renderAuditView() {
    const main = document.getElementById("main-view");
    const a = state.audit || {};
    main.innerHTML =
      '<div class="panel"><div class="panel-header"><div><h2 class="panel-title">项目文档合规体检报告</h2>' +
      '<div class="panel-meta">自动检查必选 5 件套、未归档游离文件、Markdown 相对路径死链与结构化格式建议</div></div></div>' +
      '<h3>1. 缺失必选骨架 (' + (a.missingRequired || []).length + ')</h3>' +
      ((a.missingRequired || []).length
        ? '<ul>' + a.missingRequired.map((m) => '<li><strong style="color:var(--err);">' + esc(m.path) + '</strong> — ' + esc(m.description) + '（' + esc(m.reason) + '）</li>').join("") + '</ul>'
        : '<p class="panel-meta">必选 5 件套全部齐全。</p>') +
      '<h3>2. 未归档游离文件 (' + (a.orphanFiles || []).length + ')</h3>' +
      ((a.orphanFiles || []).length
        ? '<ul>' + a.orphanFiles.map((o) => '<li><code>' + esc(o.path) + '</code> — ' + esc(o.suggestion) + '</li>').join("") + '</ul>'
        : '<p class="panel-meta">无游离未归档文件。</p>') +
      '<h3>3. 文档相对路径死链 (' + (a.brokenLinks || []).length + ')</h3>' +
      ((a.brokenLinks || []).length
        ? '<ul>' + a.brokenLinks.map((b) => '<li><code>' + esc(b.source) + ':' + b.line + '</code> → <code>' + esc(b.target) + '</code></li>').join("") + '</ul>'
        : '<p class="panel-meta">未检测到相对路径死链。</p>') +
      '</div>';
  }

  function renderAll() {
    renderHeader();
    renderSidebar();
    if (hasActiveFilter()) {
      renderSearchResults();
      return;
    }
    if (activeView.kind === "doc") {
      renderDocView(state.documents.find((d) => d.id === activeView.id));
    } else if (activeView.kind === "workflow") {
      renderWorkflowView((state.workflows || []).find((w) => w.id === activeView.id));
    } else if (activeView.kind === "prototypes") {
      renderPrototypesView();
    } else if (activeView.kind === "extra") {
      renderExtraView(activeView.id);
    } else {
      renderAuditView();
    }
  }

  // Live directory reload via webkitdirectory (file:// compatible)
  document.getElementById("dir-picker").addEventListener("change", async function(ev) {
    const files = Array.from(ev.target.files || []);
    if (!files.length) return;
    const byRel = new Map();
    for (const f of files) {
      const parts = (f.webkitRelativePath || f.name).replace(/\\/g, "/").split("/");
      const rel = parts.length > 1 ? parts.slice(1).join("/") : parts[0];
      byRel.set(rel, f);
    }
    const updatedDocs = await Promise.all(state.documents.map(async (d) => {
      const f = byRel.get(d.path);
      if (!f) return Object.assign({}, d, { exists: false, content: "" });
      const text = await f.text();
      return Object.assign({}, d, { exists: true, content: text, size: f.size });
    }));
    state = Object.assign({}, state, { mode: "live", documents: updatedDocs });
    renderAll();
  });

  ["search-input", "filter-section", "filter-status", "filter-type"].forEach((id) => {
    document.getElementById(id).addEventListener("input", renderAll);
    document.getElementById(id).addEventListener("change", renderAll);
  });
  document.getElementById("clear-filter-btn").onclick = () => {
    document.getElementById("search-input").value = "";
    document.getElementById("filter-section").value = "all";
    document.getElementById("filter-status").value = "all";
    document.getElementById("filter-type").value = "all";
    renderAll();
  };

  renderAll();
})();
</script>
</body>
</html>
"""


def render_offline_html(snapshot: dict[str, Any]) -> str:
    """Render the self-contained zero-CDN offline Project Hub HTML string."""
    title = html.escape(str((snapshot.get("project") or {}).get("name") or "Project Hub"))
    payload = _safe_json_for_script(snapshot)
    return HTML_TEMPLATE.replace("__TITLE__", title).replace("__SNAPSHOT_JSON__", payload)
