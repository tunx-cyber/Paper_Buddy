# Paper Buddy

> 一个运行在本机的论文阅读助手：一屏一篇地刷 arXiv 新论文，用 AI 翻译、解读并评估实验数据是否可靠。
> 单用户、无账号、无云服务，数据全部留在本地。

视觉风格参考 claude.ai 网页：暖米色背景、陶土橙强调色、衬线标题、等宽代码字体。

---

## 功能

- **滚动推送**：一屏一篇，无限下滑；每张卡片含论文配图、标题、摘要、元信息与「为何推荐」理由。
  在页面间切换不重载，只有滑到底部或点「刷新」才拉取新论文。
- **AI 能力**（OpenAI 兼容协议，默认 DeepSeek，按需点击触发）
  - 摘要翻译（中英切换，结果缓存）
  - 结构化解读：解决的问题 / 思路 / 结果 / 贡献 / 局限性
  - 实验可靠性分析：读取全文 PDF，从数据规模、基线公平性、指标、消融、显著性、可复现性等维度打分
  - 流式输出 + Markdown 渲染 + LaTeX 公式（KaTeX）
- **搜索**：标题 / 摘要 / 作者全文检索（SQLite FTS5），分页加载，每批最多 20 篇。
- **个人库**：喜欢 / 收藏 / 不感兴趣 / 笔记 / 自定义文件夹（多对多），支持导出 BibTeX、Markdown、JSON。
- **推荐**：基于关注分类、时间窗口、行为偏好与随机探索，每条附带推荐理由；已看过的论文不重复出现。
- **平台**：Web（浏览器）与桌面 App（独立窗口 + 系统托盘，macOS / Windows）。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python + FastAPI + SQLAlchemy + SQLite（FTS5） |
| 抓取 | arXiv 官方 API（Atom），PyMuPDF 解析 PDF，BeautifulSoup 抓配图 |
| AI | DeepSeek / 任意 OpenAI 兼容接口，SSE 流式输出 |
| 前端 | Vue 3 + Vite + TypeScript，marked + KaTeX |
| 桌面端 | pywebview + pystray + PyInstaller |
| 依赖管理 | 后端 `uv`，前端 `npm` |

## 快速开始

```bash
# 1. 配置（填入你的 LLM API key）
cp .env.example .env

# 2. 后端
cd backend
uv sync
uv run python run.py          # 打开 http://127.0.0.1:8000

# 3. 前端（已构建产物可直接用；改前端时）
cd ../web
npm install
npm run build                 # 生成 web/dist，由后端托管
npm run dev                   # 或开发模式 http://localhost:5173

# 4. 桌面端
cd ../backend
uv run python ../desktop/app.py
```

首次启动若论文库为空会自动抓取一次 arXiv（默认 90 天、6 个分类，受 arXiv 限速影响需要几分钟到十几分钟）。

### 打包桌面应用

```bash
# macOS
./desktop/build_macos.sh      # 产出 backend/dist/Paper Buddy.app

# Windows（PowerShell）
.\desktop\build_windows.ps1   # 产出 backend\dist\Paper Buddy\Paper Buddy.exe
```

## 配置

所有配置在项目根目录 `.env`（完整示例见 `.env.example`）：

| 变量 | 说明 |
|---|---|
| `HOST` / `PORT` | 本地服务地址，默认 `127.0.0.1:8000` |
| `DATA_DIR` | 数据目录（SQLite、配图、PDF 缓存） |
| `ARXIV_CATEGORIES` | 关注的 arXiv 分类 |
| `SYNC_WINDOW_DAYS` | 保留的论文时间窗口（天） |
| `SYNC_TIMES` / `SYNC_ON_START` | 定时抓取时间 / 启动时是否抓取 |
| `LLM_BASE_URL` / `LLM_API_KEY` | OpenAI 兼容接口地址与密钥 |
| `LLM_MODEL` / `LLM_MODEL_REASONING` | 默认模型 / 深度分析模型 |
| `AI_ENABLED` | 是否启用 AI 功能 |

## 项目结构

```
paper_reader/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI 入口 + 静态托管
│   │   ├── config.py          # .env 配置
│   │   ├── db.py / models.py / schemas.py
│   │   ├── api/               # HTTP 接口（按域拆分为 system/feed/papers/search/ai/folders/library）
│   │   ├── repositories/      # 数据访问（papers / library / cache）
│   │   ├── crawlers/arxiv.py  # arXiv API 客户端（纯请求与解析）
│   │   ├── services/          # 业务编排（sync / search / feed / serializers / analyze / translate / llm / pdf / figures / export）
│   │   └── scheduler.py       # 定时任务
│   ├── run.py                 # 本地启动入口
│   └── pyproject.toml
├── web/                       # Vue 3 前端（推送流 / 搜索 / 库 / 状态）
├── desktop/                   # 桌面壳与打包脚本
├── docs/                      # 需求文档、架构文档
├── .env.example
└── data/                      # 运行时生成：数据库、配图、PDF 缓存
```

## 文档

- [需求文档](docs/requirements.md)
- [架构与代码结构](docs/architecture.md)

## 说明

- 数据全部保存在本机 `data/` 目录；删除该目录即可重置。
- AI 评估（尤其是「实验可靠性」）是基于论文全文的模型推断，仅供参考，不等同于事实结论。
- 抓取遵守 arXiv API 限速（每次请求间隔 ≥ 3 秒）。
