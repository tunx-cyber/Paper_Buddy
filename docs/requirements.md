# Paper Buddy — 需求文档（v1）

> 一个运行在**本机**的论文阅读助手：定时抓取计算机领域论文 → 以「一屏一篇、无限下滑」的方式推送 →
> 支持 AI 翻译、AI 结构化解读（流式 + 公式渲染）、AI 评估实验可靠性 → 喜欢/收藏/文件夹管理 → 基于兴趣与阅读历史的推荐。
> 单用户、无账号、无云服务，数据全部留在本地。视觉风格参考 claude.ai 网页（暖米色 + 陶土橙 + 衬线标题 + 等宽代码）。
>
> 需求整理自初始需求，并参考了 [paperscroll](https://github.com/yanggoumao2/paperscroll) 的交互与架构思路。
> 标注 ❓ 的条目为待后续迭代确认项；其余为已确认决策（见 §11）。

---

## 1. 目标与非目标

**目标**
- 用最低的阅读成本跟上 arXiv / 顶会新论文：打开就能刷，几秒判断一篇是否值得读。
- 用 LLM（OpenAI 兼容协议，当前 DeepSeek）降低阅读门槛：翻译摘要、提炼「问题 / 思路 / 结果」、判断实验数据是否可靠。
- 提供收藏、分类、笔记、推荐，形成个人论文库。
- 同时支持 **Web（浏览器）** 和 **桌面 App（独立窗口 + 托盘常驻）**。

**非目标（本阶段不做）**
- 多用户、注册登录、任何云端同步/服务器部署。
- 手机端 App、局域网互联、扫码配对、Tailscale 外网访问。
- 论文全文精读器（HTML/PDF 排版阅读）、图表抽取、引文网络分析（可作为远期规划）。

---

## 2. 运行形态与部署

| 项 | 约定 |
|---|---|
| 用户 | 单用户，仅本机使用 |
| 网络 | 仅本机访问（`127.0.0.1`），不对外网/局域网开放 |
| Web | 浏览器访问 `http://127.0.0.1:<port>`，前端为 Vue 3 SPA，由 FastAPI 同进程托管静态文件 |
| 桌面 App | 独立窗口（WebView）+ 系统托盘常驻 + 后台定时同步；本质是本地启动后端并加载同一套 Vue 前端 |
| 后台任务 | 定时增量抓取（每天 1~2 次）、按需 AI 调用（后台线程/任务） |
| 配置 | 全部在项目根 `.env`（见 §9） |
| 数据目录 | SQLite 数据库 + 配图 / PDF 缓存，放在本地数据目录（默认 `./data/`，可配置） |

**桌面壳选型（已定）**：`pywebview` + `PyInstaller`。
理由：后端已是 Python，无需再引入 Node/Electron 或 Rust/Tauri 工具链；Windows 用 WebView2、macOS 用 WKWebView。
目标平台：**macOS 与 Windows 都要支持**（Python 侧用 `uv` 管理虚拟环境与依赖）。
桌面相关依赖（pywebview / pystray / pillow）直接放在主依赖中，`uv sync` 即可安装。

---

## 3. 数据源与本地存储策略

**核心策略：论文在线获取，本地只保存用户需要的论文。**

- 浏览推送 / 搜索 / 查看卡片时，论文数据来自在线源，**不写入数据库**（仅在内存中缓存，默认 30 分钟）。
- 只有当你**喜欢 / 收藏 / 不感兴趣 / 记笔记 / 加入文件夹 / 触发 AI 翻译或分析**时，该论文才写入本地库 `papers` 表。
- 启动时会自动清理本地库中未被关心的论文（prune），保持数据库精简。
- 推送流「已看过不重复」只记录论文 id（`events` 表 `shown`），不保存论文内容。

**在线数据源（可插拔爬取接口）**

| 源 | 覆盖 | 实现 |
|---|---|---|
| arXiv 官方 API | `ARXIV_CATEGORIES` 指定分类的最新论文 + 相关性搜索 | Atom API，≥3s 限速；多分类合并为一次请求 |
| OpenAlex | 顶会顶刊：ICLR / NeurIPS / ICML / CVPR / ACL / EMNLP / TPAMI 等（按 source id 过滤）+ 跨会议搜索 | `crawlers/openalex.py`，带摘要与开放 PDF 链接 |
| ACL Anthology | ACL / EMNLP / NAACL / EACL / COLING 论文集（解析卷 BibTeX，摘要按需抓取） | `crawlers/acl_anthology.py`（OpenAlex 失败时兜底） |
| OpenReview | ICLR / NeurIPS / ICML 官方 API | `crawlers/openreview.py`（遇到人机验证 403 时自动跳过，降级 OpenAlex） |

源列表由 `.env` 配置：`ARXIV_CATEGORIES`、`VENUES`；场馆与数据源标识映射见 `crawlers/venues.py`。
多源结果按标题去重合并；抓取失败自动降级，不影响其它源。

---

## 4. 核心功能

### 4.1 滚动推送（Feed）— 最高优先级
- **一屏一篇**，可**无限下滑**（滚轮 / 触摸板 / `↑↓` / `j k`）；滑到底部自动加载下一批。
- **刷新策略**：
  - 在「推送 / 搜索 / 库 / 状态」之间切换页面**不重新拉取**，保留已加载列表与滚动位置；
  - 只有**滑到最底部**或**点击右下角「↻ 刷新」按钮 / 按 `r`** 时才拉取新论文（刷新 = 换一批并回到顶部）；
  - 右上角「同步」按钮只抓取新论文并更新数量，不整页刷新。
- 每张卡片展示：
  - **配图**：论文关键图（优先从 arXiv HTML 版本取 Figure 1，失败时从 PDF 首页渲染），按需生成并缓存到本地，无图时显示占位
  - 标题（原文），可选中文译文
  - 摘要（原文；可切换显示中文译文）
  - 元信息：作者（截断）、发布日期、分类/来源、arXiv 链接
  - **推荐理由**（如：你常看的 cs.CL / 最新 / 随机探索）
  - 状态标记：已喜欢 / 已收藏
- 卡片操作：喜欢 / 收藏 / 不感兴趣 / 加入文件夹 / 笔记 / 复制链接 / 打开原文 / **内置 PDF 阅读** / AI 解读 / 实验可靠性。
- **内置 PDF 阅读器**（`PdfReader.vue`，pdf.js）：全屏浮层，连续滚动懒加载渲染，支持翻页、缩放（+/-/0/Esc 快捷键）、
  页码指示、新标签打开；PDF 由后端 `/api/pdf/{id}` 代理并缓存到本地，不跳转浏览器。
- 快捷键盘操作（`j/k` 或 `↑/↓` 翻页，`l` 喜欢，`s` 收藏，`h` 隐藏，`r` 刷新）。
- **已展示过的论文默认不再重复出现在推送流**（「重置已看」可恢复）。
- 推送候选来自在线源缓存池（arXiv 最新 + 各顶会顶刊近期论文）；池子耗尽时自动请求下一页。
- 新批次为空时给出原因并可点「刷新」。
- 推送流排序（MVP）：在线候选按时间衰减 + 关注场馆/分类偏好 + 随机探索打分；已看/已隐藏排除；
  同一分类/场馆有数量上限保证多样性。

### 4.2 搜索
- **在线搜索（默认开启）**：同时查询 arXiv API（`sortBy=relevance`）与 OpenAlex（限 `VENUES` 中的顶会顶刊），
  按标题去重后交错合并；不写入本地库。
- **个人库搜索**：关闭在线开关后只搜索本地库（SQLite FTS5，BM25），即你关心过的论文。
- **分页**：每批**最多 20 篇**（`limit` 上限 20）；页面滑到底部自动加载下一批；显示「共 X 篇，已加载 Y 篇」与「已到底」。
- **AI 辅助搜索**（第二阶段）：
  - 将自然语言查询转成结构化检索条件 + 关键词（如"最近三个月关于扩散模型做机器人控制的论文"）。
  - 可选：语义向量召回 + LLM 重排 + 一句话理由；对搜索结果做总结/对比。

### 4.3 AI 能力（OpenAI 兼容协议 / DeepSeek）
统一在 `services/llm.py` 封装，可配置 `base_url`、`api_key`、`model`；支持流式输出（SSE）。
- **触发原则**：全部**按需点击触发**，不自动批量调用，节省 token；结果缓存到数据库，重复请求不重复计费。
- **翻译**
  - 摘要 → 中文，结果缓存到数据库；原文/译文可切换。
  - 任意选中文本/段落按需翻译。
- **结构化解读（glance）**：解决什么问题、思路/方法、结果与结论、贡献点、局限性 +「一句话总结」。
  - 默认基于摘要 + 全文 PDF；PDF 解析失败时自动退回摘要。
- **真实性分析（credibility，实验数据是否可靠）** — **需要读全文**：下载并解析 arXiv PDF（PyMuPDF）后送 LLM 评估。
  - 评估维度：数据来源与规模、基线/对照组是否公平、指标是否合理、是否有消融实验、统计显著性与方差、
    是否有开源代码/复现细节、结论是否被过度外推、可疑点/缺失信息。
  - 输出：每项 1~5 分 + 理由 + 总体可信度 + 「可疑点 / 缺失信息」清单。
  - **强制声明**：AI 基于全文的推断，仅供参考，不等同于事实指控；缺少的信息明确标为「正文未提供」。
- **流式输出与渲染**：
  - `POST /api/ai/analyze/stream`（SSE）：`status`（阶段提示）→ `delta`（逐字输出）→ `done`（含 `cached`）/ `error`。
  - 前端边收边渲染 Markdown（marked），并支持 **KaTeX 渲染 LaTeX 公式**（`$...$`、`$$...$$`、`\(...\)`、`\[...\]`）；
  - 再次点击按钮可中断生成；已生成结果写入缓存表。
- **失败与限流**：超时/报错有明确提示；未配置 key 时隐藏 AI 按钮。
- **论文问答**（可选/后续）：围绕单篇论文多轮对话。

### 4.4 收藏、喜欢与文件夹
- **喜欢**（like）与 **不感兴趣**（hide）：二态，可撤销。
- **收藏**（save）：进入个人库。
- **笔记**：每篇一条 Markdown 备注。
- **文件夹**：自定义创建/删除，论文可属于多个文件夹（多对多）；文件夹内可浏览、移除、导出。
- 个人库视图：全部 / 喜欢 / 收藏 / 有笔记 / 不感兴趣 / 各文件夹；支持导出 BibTeX / Markdown / JSON。
- AI 自动打标签/自动归档（第二阶段）。

### 4.5 推荐
- **不做首次引导**：用户直接进入信息流，从行为（喜欢、收藏、隐藏、跳过）中学习兴趣。
- **MVP**：规则版——按 `.env` 中的分类 + 时间窗口 + 发布时间衰减 + 分类偏好 + 随机探索；
  排除已看/已隐藏；每张卡必须展示**「为何推荐」理由**。
- **第二阶段**：本地嵌入（fastembed + 多语言 MiniLM，CPU）+ 相似度 + 时间衰减 + 质量加成 + 随机探索；
  参考 paperscroll 的 Rocchio / 多兴趣聚类 / 汤普森采样。**不使用停留时长作为兴趣信号**。
  推荐理由升级为命中关键词 / 相似主题。

### 4.6 展示风格（claude.ai 视觉体系）
- 色彩 token（参考 claude.ai 网页）：
  - 页面底色 `#FAF9F5`（暖米白）/ 次级底 `#F5F4EF`
  - 主文字 `#141413`，次级 `#3D3D3A`，弱化 `#5C5C57`，边框 `#E8E6DC`
  - 主强调色 陶土橙 `#D97757`（hover `#C6613F`），链接同色系
- 字体：标题衬线体（Newsreader 等替代 Claude 的 Copernicus），正文无衬线（Inter 等替代 Styrene），
  代码与元信息等宽（IBM Plex Mono）。
- 版式：大留白、细边框、圆角、卡片式；终端感元素（`>` 前缀、流式光标、等宽块）用于 AI 输出区。
- **仅浅色主题**（不做深色主题）。
- 界面语言：简体中文（论文原文保留英文）。

---

## 5. 技术栈（已定）

| 层 | 选型 |
|---|---|
| 后端 | **Python 3.12+ + FastAPI**（Uvicorn），虚拟环境用 **`uv`**，抓取 `httpx` + `feedparser` + `beautifulsoup4`，PDF 解析 `PyMuPDF` |
| 存储 | **SQLite**（SQLAlchemy 2.x）只存用户关心的论文；全文检索 FTS5；在线源结果仅内存缓存 |
| 在线源 | arXiv API、OpenAlex、ACL Anthology、OpenReview（`crawlers/`） |
| LLM | `openai` SDK（OpenAI 兼容协议 → DeepSeek），流式 SSE |
| Web 前端 | **Vue 3 + Vite + TypeScript**（Vue Router；样式手写 CSS 变量），`marked` + `katex` 渲染 |
| 桌面 App | pywebview（WebView 窗口 + 托盘）+ PyInstaller 打包，macOS / Windows |
| 配置 | `.env` + `pydantic-settings` |

---

## 6. 数据模型

本地库只保存用户关心过的论文及派生数据：

- `papers`：id、source、venue、title、abstract、abstract_clean、authors(JSON)、categories(JSON)、primary_category、
  comment、published_at、updated_at、url、pdf_url、created_at（**在线浏览的论文不写入**）
- `interactions`：paper_id、liked、saved、hidden、note、updated_at
- `folder_papers` / `folders`：文件夹（多对多）
- `events`：paper_id、kind（shown / like / save / hide / ai…）、created_at（`shown` 只记 id，用于避免重复推送）
- `translations`：paper_id、field、target_lang、text、model、created_at
- `analyses`：paper_id、kind（glance / credibility）、result、model、created_at
- `papers_fts`：FTS5（只索引本地库中的论文）
- `app_settings`：key / value(JSON) —— 界面设置（AI 配置、论文源等）

本地磁盘缓存：`data/figs/`（配图）、`data/pdfs/`（PDF）。

---

## 7. API

```
GET  /api/feed?n=6                 # 在线获取下一批推送卡片（含推荐理由，不写库）
POST /api/events                   # 行为事件：like/unlike/save/unsave/hide/unhide/skip/open/ai
                                   #   喜欢/收藏/隐藏需附带 paper 数据以按需落库
POST /api/seen/reset               # 重置已看记录
GET  /api/papers/{id}              # 本地库论文详情（含已缓存 AI 结果）
GET  /api/figure/{id}              # 论文配图（在线卡片也可按需生成并缓存）
GET  /api/pdf/{id}                 # 论文 PDF（本地缓存，不存在则下载），供内置 PDF 阅读器使用
POST /api/papers/{id}/note         # 设置笔记（附带 paper 数据可自动落库）
GET  /api/search?q=&limit=&offset=&online=true|false   # 在线搜索 / 个人库搜索，limit 上限 20
POST /api/ai/translate             # {paper_id, paper?, text?, lang}
POST /api/ai/analyze               # {paper_id, paper?, kind: glance|credibility}
POST /api/ai/analyze/stream        # 同上，SSE 流式：status / delta / done / error
GET/POST/DELETE /api/folders       # 文件夹管理（添加论文需附带 paper 数据）
GET  /api/library?kind=all|liked|saved|note|hidden|folder:{id}
GET  /api/export?kind=&format=bibtex|markdown|json
GET  /api/status                   # 本地库规模、源配置、AI 状态
GET  /api/settings                 # 当前配置（不含密钥）
PUT  /api/settings/llm             # 修改 AI 配置（写入 .env，立即生效）
PUT  /api/settings/sources         # 修改论文源配置（写入 .env，立即生效并清空缓存）
PUT  /api/settings/data-dir        # 修改数据目录（可迁移现有数据，重启后生效）
POST /api/system/clear-cache       # 清理配图 / PDF 缓存
POST /api/system/quit              # 退出桌面应用（仅桌面端）
```

---

## 8. 非功能需求

- **隐私**：除抓取论文与调用 LLM 接口外不产生任何网络请求；API key 只存在本地 `.env`。
- **离线**：除 AI 与抓取外，浏览/搜索/收藏/文件夹完全离线可用。
- **性能**：推送首批卡片 < 1s（本地查询）；AI 输出流式渲染（约 70ms 节流刷新）。
- **礼貌抓取**：遵守 arXiv API 限速与 User-Agent；失败有错误提示，不阻断启动。
- **健壮**：LLM 超时/报错不破坏页面；AI 结果有缓存，重复请求不重复计费；流式生成可中断。
- **可维护**：抓取器、LLM provider、推荐器均为可插拔模块；配置项集中于 `.env`。
- **存储可控**：缓存/旧数据可清理；配图与 PDF 缓存在 `data/` 下。

---

## 9. `.env` 配置

```ini
# 服务
HOST=127.0.0.1
PORT=8000

# 路径（相对仓库根目录）
DATA_DIR=./data

# 在线论文源
ARXIV_CATEGORIES=cs.AI,cs.LG,cs.CL,cs.CV,cs.IR,cs.RO
VENUES=iclr,neurips,icml,cvpr,acl,emnlp
FEED_WINDOW_DAYS=30
SOURCE_CACHE_MINUTES=30
OPENALEX_API_KEY=

# LLM（OpenAI 兼容协议，DeepSeek）
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-xxxx
LLM_MODEL=deepseek-chat
LLM_MODEL_REASONING=deepseek-reasoner
AI_ENABLED=true
```

---

## 10. 里程碑与进度

- **M0 骨架** ✅：FastAPI + SQLite + Vue 前端 + `.env` + 视觉 token（claude.ai 配色字体）。
- **M1（MVP）** ✅：arXiv 抓取入库 → 无限滚动推送（配图 + 标题 + 摘要 + 元信息 + 推荐理由）→
  喜欢/收藏/不感兴趣 → 搜索（分页）→ 摘要翻译 → AI 结构化解读（流式 + Markdown + KaTeX 公式）。
- **M2** 🚧：文件夹、笔记、个人库、导出、**实验可靠性分析（读全文 PDF，rubric 版）** 已完成；
  桌面壳（窗口+托盘+本地服务）已实现，打包脚本待验证。
- **M3** ⬜：本地嵌入推荐（兴趣+行为+理由）、AI 辅助搜索、多会议源（ACL/ICML/ICLR）、深度解读。
- **M4** ⬜：论文问答、趋势/聚类、自动标签等。

---

## 11. 已确认决策 & 剩余待定项

**已确认**
1. 桌面壳：`pywebview` + `PyInstaller`，支持 **macOS 与 Windows**；Python 用 `uv` 管理虚拟环境。
2. 数据源：MVP **只抓 arXiv**（官方 API）；ACL/ICML/ICLR 放 M3。
3. 推送卡片：**要配图**（arXiv HTML Figure 1 / PDF 首页兜底），并展示标题、摘要、元信息、推荐理由。
4. AI 触发：**按需点击**触发，不自动调用；分析结果**流式输出**、Markdown 渲染并支持 LaTeX 公式。
5. 真实性分析：**必须读全文 PDF**（PyMuPDF 解析后送 LLM）。
6. 服务范围：`127.0.0.1` 仅本机。
7. 推荐：**不做首次引导**，从行为学习；每张卡显示「为何推荐」。
8. 主题：**只做浅色**（claude.ai 配色字体），不做深色。
9. 推送流：切页不重载；仅滑到底部或点「刷新」时拉取新论文。
10. 搜索：分页加载，每批最多 20 篇。
11. 数据存储：论文在线获取（arXiv / OpenAlex / ACL Anthology / OpenReview），本地库只保存用户关心的论文；
    不再做本地全量抓取与定时同步。

**剩余待定（不阻塞当前版本，可后续再定）**
- AI 辅助搜索的具体形态（关键词扩充 / 语义检索 / 结果总结）。
- 第二阶段推荐模型细节（嵌入模型选择、权重）。
- 深色主题、自动标签等远期功能是否重启。
