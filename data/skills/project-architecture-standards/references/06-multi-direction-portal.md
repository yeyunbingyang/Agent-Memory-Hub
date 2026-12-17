# 06. 多方向模板库 / 多 Web 门户规范

适用于以 `code-to-visual-media` 为代表的**多方向创意/模板仓库 + 统一多 Web 工作台门户**架构。

---

## 1. 标准目录骨架

```text
<portal-repo>/
├── README.md
├── AGENTS.md
├── .project-spec.json              # 声明 architecture: "multi-direction-portal" 与集中端口表
├── index.html                      # 根目录统一可视化门户首页
├── start.bat                       # 一键拉起统一门户服务
├── docs/
│   ├── map/                        # 门户元数据、模板技术地图与 Portal 服务脚本
│   └── schemas/                    # 模板 manifest 与中间表示 Schema
├── <direction-a>/                  # 如 images/、interactive-web/、video/、models/
│   ├── README.md                   # 方向索引
│   ├── docs/                       # 方向级方法论与调研
│   ├── assets/                     # 跨模板大体积共享素材（.gitignore 忽略大二进制，仅提交说明与样例）
│   └── templates/                  # 可独立运行的模板工程
│       └── <template-slug>/        # 必须英文 kebab-case 命名，内含 template.manifest.json
├── scripts/                        # 跨方向同步、校验、统一停服脚本
└── runtime/                        # 【绝不入 Git】门户运行日志、临时预览缓存
```

---

## 2. 核心工程红线

1. **模板目录严格 `kebab-case` 命名**：所有新增模板目录统一小写英文与连字符（如 `papercraft-diorama`），禁止空格与大小写混排（存量目录通过 `.project-spec.json` 渐进整改或豁免）。
2. **集中端口登记与统一停服**：门户主端口与各方向工作台端口必须集中登记在 `.project-spec.json` 的 `ports` 字段中，避免端口散落在散乱文档里冲突；提供统一停服入口清理所有由门户拉起的子 Web 进程。
3. **派生作品与大缓存强制输出到仓库之外**：
   - 基于模板创建的实际作品工程、视频成片、截帧、GIF、上游大体积素材库/引擎缓存，**一律输出到本模板仓库之外的非 C 盘目录**；
   - 模板仓库自身保持轻量，只留可复现代码、轻量化示例图、文档与离线说明。
4. **模板自解释与离线可复现**：每个模板内含自包含运行配置与清单（`template.manifest.json`），结构或参数变更时同步更新门户地图数据。
