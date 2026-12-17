# 04. AI / Agent 项目扩展规范

在基础通用契约与主力架构之上，AI / Agent 项目必须将 **Prompt、Tools、Memory、Evals 与运行产物** 五者解耦。

---

## 1. 标准扩展目录

```text
<agent-project>/
├── prompts/                        # 【入 Git】版本化 Prompt 模板（.md / .jinja2 / .yaml）
│   ├── system/                     # 角色/系统提示词
│   └── few_shot/                   # 路由或结构化输出样例
├── config/                         # 模型路由、超时、重试、编排配置（YAML/JSON，不含密钥）
├── app/
│   ├── frontend/                   # 可选：React 调试/对话/产物审查 WebUI
│   └── backend/src/<pkg>/
│       ├── agents/                 # 状态图 / 节点 / 编排路由（如 LangGraph）
│       ├── tools/                  # 工具定义（必须带严格输入/输出 Schema 校验）
│       ├── memory/                 # 短期 State / 情景记忆 / 语义知识抽象
│       └── paths.py                # 统一 Path Resolver
├── tests/
│   ├── unit/                       # 确定性单测（Mock LLM）
│   └── evals/                      # 轨迹断言、工具调用 Schema 评测、LLM-as-a-Judge
├── assets/fixtures/                # 【入 Git】评测与调试用轻量化样例输入
└── runtime/                        # 【绝不入 Git】
    ├── inputs/                     # 待处理文档、抓取素材
    ├── outputs/<run_id>/           # 每次运行的产物、补丁、媒体、Trace 日志（按批次隔离）
    ├── state/                      # Checkpointer SQLite、记忆库、向量索引
    └── cache/                      # LLM 响应缓存、Embedding 缓存、HF_HUB_CACHE 模型缓存
```

---

## 2. 核心工程红线

1. **禁止硬编码长 Prompt**：所有核心提示词必须外置到 `prompts/` 并随 Git 版本化，便于 diff 与回归对比。
2. **模型缓存与业务状态分离**：本地模型权重/HuggingFace 缓存通过环境变量（如 `HF_HUB_CACHE`）指向 `runtime/cache/models/`（或外挂非 C 盘公共模型库），严禁混入 `runtime/state/` 或默认落 C 盘用户目录。
3. **产物按 `run_id` 隔离**：每次 Agent 执行生成的中间文件、代码补丁、媒体与 Trace 落入 `runtime/outputs/YYYYMMDD_<run_id>/`，避免覆盖上次结果，支持一键复现与清理。
4. **单测与 Evals 分层**：普通单测必须可离线确定性运行（不依赖真实 LLM API）；真实模型评测独立放在 `tests/evals/` 并支持单独触发。
