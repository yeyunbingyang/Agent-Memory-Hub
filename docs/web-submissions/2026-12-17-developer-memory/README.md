# 网页端开发记忆工作流 · 待项目整合

状态：**待整合 / 草稿**。来源：网页 ChatGPT 会话，2026-12-17，Developer Memory Bootstrap V1.1。此处仅文件暂存，无数据库、无自动导入和自动下发，不改正式前端或已有开发工作流。

## 完整流程

```mermaid
flowchart TD
 A[识别客户端及记忆来源] --> B{首次初始化或恢复不足?}
 B -- 是 --> C[复制完整初始化提示词]
 B -- 否 --> D[复制快速唤醒提示词]
 C --> E[独立新会话九问测试]
 D --> E
 E --> F{人工核对: 内容完整?}
 F -- 否 --> C
 F -- 是 --> G{用户明确开始开发?}
 G -- 否 --> H[记忆恢复结束]
 G -- 是 --> I[PHASE 01 需求理解]
 I --> J[PHASE 02 任务规划]
 J --> K[PHASE 03 执行验证]
 K --> L{证据通过?}
 L -- 否且返修未超限 --> K
 L -- 超限 --> M[BLOCKED]
 L -- 是 --> N[PHASE 04 按需交接]
 N --> O{重复错误≥2次或要求复盘?}
 O -- 是 --> P[PHASE 05 进化菜单]
 O -- 否 --> Q[交付]
 P --> Q
```

## 文件索引

| 文件 | 用途 |
|---|---|
| [PROMPT-BOOTSTRAP.md](PROMPT-BOOTSTRAP.md) | 新账号完整记忆初始化（包含全局约束、五阶段和每个 Skill 的 URL） |
| [PROMPT-WAKE.md](PROMPT-WAKE.md) | 已有记忆快速恢复 |
| [PROMPT-MEMORY-CHECK.md](PROMPT-MEMORY-CHECK.md) | 九问完整性测试，可单独复制 |
| [MEMORY-CHECK-KEY.md](MEMORY-CHECK-KEY.md) | 维护者人工验收参考，不与测试同发 |
| [WORKFLOW.md](WORKFLOW.md) | 完整开发工作流、来源和分支规则 |
| [workflow.json](workflow.json) | 兼容现有步骤导入结构的候选草稿 |
| [SKILL-SOURCES.json](SKILL-SOURCES.json) | 21 个唯一技能来源映射，供后续项目整合 |
| [MANIFEST.json](MANIFEST.json) | 提交来源、版本、状态、整合目标 |
| [INTEGRATION.md](INTEGRATION.md) | 完整需求和本地合并验收清单 |

## 使用顺序

首次账号复制初始化；已有账号复制唤醒。随后独立会话只复制九问测试。由维护者核对参考答案，缺失则重新初始化；无法确认账号记忆来源时标为未验证。用户确认开始开发才进入原五阶段，Phase 1/4/5 只展示菜单。此目录不声称写入 ChatGPT 记忆，也不会自动安装 Skill。
