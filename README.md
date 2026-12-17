# Agent Memory Hub · 在线展示

通过星图或普通导航浏览提示词、技能、项目、MCP、适配器和项目档案。站点使用脱敏示例和维护者选择公开的资料，支持搜索、筛选和查看详情。主要写入按钮禁用，次要写入操作隐藏。站点无需后端，不能修改本机数据。

**🌐 在线预览：[https://yeyunbingyang.github.io/Agent-Memory-Hub/](https://yeyunbingyang.github.io/Agent-Memory-Hub/)**

[查看自动部署](https://github.com/yeyunbingyang/Agent-Memory-Hub/actions/workflows/pages.yml)

## 选择公开项目

编辑仓库中的 `app/frontend/pages.json`。默认配置为 `{"allow":[],"catalog":[]}`，项目列表为空。以下为虚构示例。

```json
{
  "allow": ["item-1001"],
  "catalog": [
    {"id":"item-1001","label":"项目A","prompt":"先列出验收条件。","document":"# 技术文档\n\n项目说明。"}
  ]
}
```

标识仅允许小写英文字母、数字、下划线和连字符，首字符须为字母或数字。请同时维护两处列表。公开仓库和历史提交均可读取，所有已提交资料都会公开。只提交允许公开的条目和字段，切勿放入个人记录、凭据、机器路径或未选项目。撤下项目时同时从两处删除，历史提交仍然存在。

## 构建与发布

进入 `app/frontend`，使用 Node.js 22.12 或更新版本执行以下命令。

```sh
npm ci
npm run test:pages
npm run build:pages
```

打开 `dist-pages/index.html` 即可预览。向本展示仓库的 `main` 分支推送提交后，GitHub Actions 自动测试、构建并发布该目录。也可在 Actions 中手动运行“发布静态展示”。仓库 Settings → Pages 的来源选择 GitHub Actions。检查失败时不会执行部署。
