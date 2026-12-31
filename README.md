# Paper Buddy

> 一个运行在本机的论文阅读助手：一屏一篇地刷 arXiv 新论文，用 AI 翻译、解读并评估实验数据是否可靠。
> 单用户、无账号、无云服务，数据全部留在本地。

视觉风格参考 claude.ai 网页：暖米色背景、陶土橙强调色、衬线标题、等宽代码字体。

---

## 功能

- **滚动推送**：一屏一篇，无限下滑；每张卡片含论文配图、标题、摘要、元信息与「为何推荐」理由。
  在页面间切换不重载，只有滑到底部或点「刷新」才拉取新论文。
- **多来源在线获取**：arXiv（按分类）与 ICLR / NeurIPS / ICML / CVPR / ACL / EMNLP 等顶会顶刊；
  论文在线获取，本地只保存你关心过的（喜欢 / 收藏 / 文件夹 / 笔记 / AI 结果）。
- **内置 PDF 阅读**：卡片上点「PDF 阅读」直接在应用内看全文（pdf.js，连续滚动、缩放、翻页），不跳转浏览器。
- **AI 能力**（OpenAI 兼容协议，默认 DeepSeek，按需点击触发）
  - 摘要翻译（中英切换，结果缓存）
  - 结构化解读：解决的问题 / 思路 / 结果 / 贡献 / 局限性
  - 实验可靠性分析：读取全文 PDF，从数据规模、基线公平性、指标、消融、显著性、可复现性等维度打分
  - 流式输出 + Markdown 渲染 + LaTeX 公式（KaTeX）
- **搜索**：在线搜索（arXiv + 顶会顶刊）或只搜个人库；分页加载，每批最多 20 篇。
- **个人库**：喜欢 / 收藏 / 不感兴趣 / 笔记 / 自定义文件夹（多对多），支持导出 BibTeX、Markdown、JSON。
- **推荐**：基于关注分类、时间窗口、行为偏好与随机探索，每条附带推荐理由；已看过的论文不重复出现。
- **设置页**：AI 配置（API Key / 模型，保存即生效）、论文源（arXiv 分类、顶会顶刊、时间窗口、缓存）、
  数据目录（支持迁移现有数据）、缓存清理、退出应用。
- **平台**：Web（浏览器）与桌面 App（独立窗口 + 系统托盘，macOS / Windows）。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python + FastAPI + SQLAlchemy + SQLite（FTS5） |
| 在线源 | arXiv API、OpenAlex（顶会顶刊）、ACL Anthology、OpenReview；PyMuPDF 解析 PDF，BeautifulSoup 抓配图 |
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
uv run python ../desktop/paperbuddy_desktop.py
```

推送与搜索走在线源（arXiv + 顶会顶刊），无需先抓取入库；本地库只保存你操作过的论文。

### 打包桌面应用

```bash
# macOS
./desktop/build_macos.sh      # 产出 release/PaperBuddy-macOS-<arch>.zip（内含 Paper Buddy.app）

# Windows（PowerShell）
.\desktop\build_windows.ps1   # 产出 release\PaperBuddy-Windows-x64.zip
```

打包产物自带 Python 运行时、后端、前端与全部依赖，**使用者下载解压即可运行，无需安装 Python / Node 等任何依赖**。

## 发布与分发

> ⚠️ 不要把打包好的 zip 提交进 Git 仓库：GitHub 单文件限制 100 MB，且二进制不应进版本库
> （`release/`、`backend/dist/`、`backend/build/` 已在 `.gitignore` 中）。
> 发布用「GitHub Release 附件」：Release 附件单文件上限 2 GB。

1. **自动发布（推荐）**：推送 `v*` 标签（如 `git tag v0.1.0 && git push origin v0.1.0`）时，
   `.github/workflows/release.yml` 会自动在 macOS 与 Windows runner 上构建，并把两个 zip 挂到该 tag 的 GitHub Release。
2. **手动发布**（本地构建后，用 GitHub CLI 上传附件；网页上传对大文件不稳定）：
   ```bash
   ./desktop/build_macos.sh            # 产出 release/PaperBuddy-macOS-arm64.zip（约 55 MB）
   gh release create v0.1.0 release/PaperBuddy-macOS-arm64.zip \
     --title "Paper Buddy v0.1.0" --notes "首个发布版本"
   # 之后补传其它平台产物：
   gh release upload v0.1.0 release/PaperBuddy-Windows-x64.zip
   ```
3. 使用者说明：
   - **macOS**：解压得到 `Paper Buddy.app`，拖入「应用程序」。应用未做 Apple 公证，首次打开请**右键 → 打开**
     （或执行 `xattr -dr com.apple.quarantine "/Applications/Paper Buddy.app"`）。
   - **Windows**：解压后运行 `Paper Buddy.exe`；SmartScreen 提示时点「更多信息 → 仍要运行」。
   - 首次启动会在用户数据目录生成 `data/` 与 `.env`
     （macOS：`~/Library/Application Support/Paper Buddy/`，Windows：`%APPDATA%\Paper Buddy\`）。
   - 打开应用后在「设置」页填入自己的 LLM API Key（默认 DeepSeek，也支持任意 OpenAI 兼容接口），保存即生效；
     数据目录、论文源等也都在「设置」页修改。

## 配置

所有配置在项目根目录 `.env`（完整示例见 `.env.example`）：

| 变量 | 说明 |
|---|---|
| `HOST` / `PORT` | 本地服务地址，默认 `127.0.0.1:8000` |
| `DATA_DIR` | 数据目录（SQLite、配图、PDF 缓存） |
| `ARXIV_CATEGORIES` | 关注的 arXiv 分类 |
| `VENUES` | 关注的顶会顶刊（iclr, neurips, icml, cvpr, acl, emnlp…） |
| `FEED_WINDOW_DAYS` | arXiv 推送候选的时间窗口（天） |
| `SOURCE_CACHE_MINUTES` | 在线源结果内存缓存时长 |
| `OPENALEX_API_KEY` | 可选，提高 OpenAlex 配额 |
| `LLM_BASE_URL` / `LLM_API_KEY` | OpenAI 兼容接口地址与密钥（也可在应用「设置」页填写，设置保存在数据库，优先于 .env） |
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
│   │   ├── crawlers/          # 在线源客户端（arXiv / OpenAlex / ACL Anthology / OpenReview / venues）
│   │   ├── services/          # 业务编排（sources / library / search / feed / serializers / analyze / translate / llm / pdf / figures / export）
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
- 抓取遵守各源限速（arXiv 每次请求间隔 ≥ 3 秒）；在线源结果有内存缓存，避免频繁请求。
