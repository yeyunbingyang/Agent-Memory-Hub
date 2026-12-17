# 项目 Git 提交与推送分支协作规范

本规范与 [.project-spec.json](../.project-spec.json) 中的 Git 约定保持一致：
- **默认主分支**：`main`
- **AI 协作特性分支前缀**：`ai/`
- **拉取同步策略**：`rebase-autostash`
- **交互式泳道流程图数据源**：[git-workflow/workflow.json](../data/workflows/git-workflow/workflow.json)（可在 Agent Hub 工作流画布与离线项目中枢 HTML 中直接交互浏览）

---

## 一、12 步分泳道命令速查表

| 步骤 | 泳道 | 核心动作 | 标准命令 |
| --- | --- | --- | --- |
| 1 | 工作区 | 检查工作区与敏感文件过滤 | `git status -sb` |
| 2 | `main` | 同步最新主干 | `git switch main && git pull --rebase --autostash` |
| 3 | `ai/xxx` | 切出 AI 特性分支 | `git switch -c ai/<任务短名>` |
| 4 | 工作区 | 编码/文档修改并跑全量验证 | 运行项目 `unittest` 与前端构建 |
| 5 | 工作区 | 精准暂存并复核 diff | `git add <目标文件>` && `git diff --cached --stat` |
| 6 | `ai/xxx` | 本地检查点提交 | `git commit -m "feat: <清晰摘要>"` |
| 7 | `ai/xxx` | 推送前变基同步主干 | `git fetch origin && git rebase --autostash origin/main` |
| 8 | 工作区 | 若有冲突则本地解决并重测 | 解决冲突 → `git add` → `git rebase --continue` |
| 9 | `ai/xxx` | 推送特性分支至远端 | `git push -u origin ai/<任务短名>` |
| 10 | `origin` | 发起 PR 并附测试证据 | 贴出 diff 边界与终端验收日志 |
| 11 | `origin` | 审阅验收通过后合入主干 | Squash / Merge 至 `origin/main`（不通过则打回第 4 步） |
| 12 | `main` | 切回主干同步并删除已合入分支 | `git switch main && git pull --rebase --autostash && git branch -d ai/<任务短名>` |

---

## 二、四条保护红线

1. **禁止直推 `main`**：所有 AI 参与的重构、功能与文档改动必须在 `ai/<任务短名>` 分支验证通过后再合入 `main`。
2. **严禁对 `main` 强推**：绝对禁止 `git push --force origin main`；特性分支因 `rebase` 需更新远端时，仅允许使用更安全的 `git push --force-with-lease`。
3. **严禁提交凭据与运行态**：提交前必须核对 `git status`，确保 `runtime/`、`.env`、本地备份与个人令牌未被纳入版本控制。
4. **单提交单主题**：按垂直切片原子提交，保持提交历史清晰、可追溯、可一键回滚。

---

## 三、首次初始化基线（尚无初始提交与远端时）

```powershell
git add .
git status -sb          # 确认 runtime/ 与敏感文件已被 .gitignore 忽略
git commit -m "chore: 初始化项目基线"
git remote add origin <你的远程仓库地址>
git push -u origin main
```
