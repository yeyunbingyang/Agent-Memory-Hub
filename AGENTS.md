# Agent Memory Hub 项目约定

- 文档入口见 [README.md](README.md)，功能边界见 [PRD](docs/PRD.md)，目录职责见 [架构文档](docs/ARCHITECTURE.md)，项目画像与豁免见 [.project-spec.json](.project-spec.json)。
- 维护文档放 `docs/`（界面说明用 `design.md`，其余主题用大写英文文件名），UTF-8，仓库内用相对路径。
- 记忆按用途归档于 `data/`：[全局](data/global/INDEX.md)、[Agent](data/agents/README.md)、[项目](data/projects/README.md)、[共享](data/shared/README.md)；凭据和个人数据留在本机授权存储，文档/测试/原型只用虚构数据。
- 根目录保留 `agent-hub.cmd` 供外部客户端与 MCP 调用；行为、接口、界面或命令变化时同步文档并记入 [CHANGELOG](docs/CHANGELOG.md)「未发布」节。验收见 [TESTING](docs/TESTING.md)。
