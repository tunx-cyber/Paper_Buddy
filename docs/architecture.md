# 架构与代码结构

本文说明 Paper Buddy 的分层、目录职责与调用关系，便于维护与扩展。

## 后端（`backend/app`）

分层原则：**API 层只处理 HTTP；service 层编排业务；repository 层只做数据读写；crawler 只做外部请求与解析。**

```
backend/app/
├── main.py              # 应用装配：FastAPI 实例、CORS、静态托管、lifespan（后台启动任务）
├── config.py            # .env 配置（pydantic-settings）与派生路径
├── db.py                # SQLAlchemy engine / SessionLocal / init_db（含 FTS5 建表）
├── models.py            # ORM 模型：Paper / Folder / FolderPaper / Interaction / Event / Translation / Analysis
├── schemas.py           # Pydantic 请求体模型
│
├── api/                 # HTTP 层（只做参数校验、依赖注入、调用 service、组装响应）
│   ├── __init__.py      # 汇总子路由，统一前缀 /api
│   ├── deps.py          # 公共依赖：paper_or_404
│   ├── system.py        # GET /status, GET /settings
│   ├── feed.py          # GET /feed, POST /events, POST /seen/reset
│   ├── papers.py        # GET /papers/{id}, GET /figure/{id}, POST /papers/{id}/note
│   ├── search.py        # GET /search
│   ├── ai.py            # POST /ai/translate, /ai/analyze, /ai/analyze/stream (SSE)
│   ├── folders.py       # /folders CRUD 与论文加入/移出
│   └── library.py       # GET /library, GET /export
│
├── repositories/        # 数据访问层（只与 SQLAlchemy/SQLite 打交道，不发起外部请求）
│   ├── papers.py        # 论文入库/清理、FTS 索引/重建/检索、计数
│   ├── library.py       # 交互（喜欢/收藏/隐藏/笔记）、事件、文件夹、库视图查询
│   └── cache.py         # 翻译与 AI 分析结果缓存
│
├── crawlers/            # 在线数据源客户端（纯网络 + 解析，不碰数据库）
│   ├── arxiv.py         # arXiv API：多分类最新论文、相关性搜索
│   ├── openalex.py      # OpenAlex：顶会顶刊（按 source id）近期论文与跨会议搜索
│   ├── acl_anthology.py # ACL Anthology：会议卷 BibTeX 解析 + 摘要按需抓取
│   ├── openreview.py    # OpenReview API（403 时由上层降级）
│   └── venues.py        # 场馆注册表（短名 → 各源标识）
│
└── services/            # 业务编排层
    ├── sync.py          # 抓取编排（crawler + repository）与同步状态
    ├── search.py        # 在线 arXiv / 本地 FTS 搜索编排与降级
    ├── feed.py          # 推送流推荐（规则版）与「为何推荐」理由
    ├── serializers.py   # ORM → 前端卡片结构
    ├── analyze.py       # AI 解读 / 实验可靠性（prompt、非流式、SSE 流式事件生成）
    ├── translate.py     # 摘要/文本翻译（带缓存）
    ├── llm.py           # OpenAI 兼容协议封装（chat / chat_stream），延迟导入 openai
    ├── pdf.py           # arXiv PDF 下载与 PyMuPDF 文本抽取
    ├── figures.py       # 论文配图：arXiv HTML Figure 1 → PDF 首页兜底，本地缓存
    └── export.py        # BibTeX / Markdown / JSON 导出
```

### 依赖方向

```
api ──► services ──► repositories ──► models/db
 │          │
 │          └────► crawlers（仅网络与解析）
 └────► services（serializers / 校验）
```

- 禁止 `repositories` 调用 `services`/`api`；禁止 `crawlers` 依赖数据库。
- 延迟导入重依赖（`openai`、`fitz`、`bs4`、`feedparser`、`httpx`）以保持启动速度。

### 存储策略

- **在线浏览不落库**：`papers` 表只保存用户关心过的论文（喜欢 / 收藏 / 不感兴趣 / 笔记 / 文件夹 / AI 触发）。
- 在线卡片数据在 `services/sources.py` 内存缓存（默认 30 分钟）与最近卡片表（供配图按 id 查找）。
- 启动时 `repositories.papers.prune_unused()` 清理未被关心的论文，保持本地库精简。

### 关键流程

- **推送**：`GET /api/feed` → `services.feed.pick()` → `services.sources.feed_candidates()`（并行抓 arXiv + 各顶会顶刊，合并去重缓存）→ 排除已看/已隐藏，打分并给出理由 → `serializers.paper_card()`（不写 papers 表）。
- **搜索**：`GET /api/search?online=true|false` → `services.search.search()`（在线：arXiv + OpenAlex 交错合并；线下：本地库 FTS5）。
- **落库**：`POST /api/events`（like/save/hide）、文件夹添加、笔记、AI 请求都会携带 `paper` 数据 → `services.library.ensure_from_payload()` 按需入库。
- **AI**：`POST /api/ai/analyze/stream` → 先确保论文入库 → `services.analyze.stream_analyze()` 产出 `status/delta/done/error` → SSE；结果写入 `repositories.cache`。

## 前端（`web/src`）

```
web/src/
├── main.ts / router.ts / App.vue   # 入口、路由（推送/搜索/库/状态）、布局
├── styles.css                       # 全局样式与设计 token（claude.ai 配色/字体）
├── api/
│   ├── types.ts                     # 接口数据类型
│   ├── http.ts                      # request / post / streamSSE 封装
│   └── index.ts                     # 业务 API 定义（按域分组）
├── lib/markdown.ts                  # Markdown + KaTeX 公式渲染
├── stores/
│   ├── feed.ts                      # 推送流模块级状态（切页保留列表与滚动位置）
│   ├── search.ts                    # 搜索页模块级状态（切页保留结果与滚动位置）
│   ├── paperState.ts                # 论文级 AI 流式状态 + 翻译状态（切页不中断）
│   └── reader.ts                    # 内置 PDF 阅读器状态（openPdf / closeReader）
├── components/
│   ├── AppHeader.vue                # 顶栏：导航、论数量、同步按钮
│   ├── PaperCard.vue                # 论文卡片（布局 + 交互）
│   ├── AiPanel.vue                  # AI 输出面板（加载/流式 Markdown/免责声明）
│   ├── FolderMenu.vue               # 文件夹多选菜单
│   └── PdfReader.vue                # 内置 PDF 阅读器（pdf.js，懒加载组件）
└── views/
    ├── FeedView.vue                 # 一屏一篇无限下滑 + 刷新
    ├── SearchView.vue               # 在线/本地搜索 + 分页
    ├── LibraryView.vue              # 喜欢/收藏/笔记/隐藏/文件夹 + 导出
    └── StatusView.vue               # 状态与配置展示
```

## 桌面端（`desktop/paperbuddy_desktop.py`）

- 后台线程启动 uvicorn（仅 `127.0.0.1`），主线程用 pywebview 创建窗口，先显示启动画面，服务就绪后 `load_url` 切换到前端。
- 系统托盘（macOS 用 `run_detached`，其它平台后台线程）提供打开窗口 / 退出。
- `build_macos.sh` / `build_windows.ps1` 使用 PyInstaller 打包（含 `web/dist`）。
