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

## 3. 数据源与抓取

**支持来源**
- 第一优先（MVP）：**arXiv**（官方 API：`http://export.arxiv.org/api/query`，Atom XML，按分类分页抓取，≥3s 间隔，礼貌限速）。
- 后续扩展：**ACL Anthology**（解析 HTML）、**ICML/NeurIPS(PMLR)**、**ICLR(OpenReview API)**。
  - 会议论文若存在 arXiv 版本，优先使用 arXiv 版本的数据与链接。
  - 也可借助 **OpenAlex** 按 venue 检索会议论文（参考仓库做法，成本低、覆盖广）。

**抓取内容（元数据）**
- 标题、作者列表、摘要（原始英文 + LaTeX 清理后的纯文本）、arXiv id / DOI、发布时间、更新时间、
  主分类与交叉分类、原文链接、PDF 链接、comment（页码/图表数/录用信息）。

**抓取策略**
- 按 `.env` 中配置的 arXiv 分类抓取（默认 `cs.AI, cs.LG, cs.CL, cs.CV, cs.IR, cs.RO`）。
- 每页 200 条，按发布时间倒序翻页，直到超出时间窗口；保留滚动窗口（默认 90 天，可配置）。
- 论文新版本（v2+）覆盖旧记录；若文本变化则使旧翻译/分析缓存失效。
- 手动「立即同步」按钮 + 定时任务（`SYNC_TIMES`）；首次启动库为空时自动抓取一次。
- 全文检索索引（FTS5）随时保持同步：新论文入库即写入，启动时若发现不一致自动重建。

**数据量级**：几千～几万篇（参考：5 万篇约 0.6 GB，SQLite 足够）。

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
- 卡片操作：喜欢 / 收藏 / 不感兴趣 / 加入文件夹 / 笔记 / 复制链接 / 打开 arXiv / 打开 PDF / AI 解读 / 实验可靠性。
- 快捷键盘操作（`j/k` 或 `↑/↓` 翻页，`l` 喜欢，`s` 收藏，`h` 隐藏，`r` 刷新）。
- **已展示过的论文默认不再重复出现在推送流**（「重置已看」可恢复）。
- 新批次为空时给出原因（未抓取 / 已刷完）。
- 推送流排序（MVP）：关注分类 + 时间窗口内按发布时间倒序为主，掺入随机探索；已看/已隐藏排除；
  同一主分类有数量上限保证多样性。

### 4.2 搜索
- **在线搜索 arXiv（默认开启）**：直接调用 arXiv 官方 API（`sortBy=relevance`，关键词间 AND，支持引号短语），
  结果同时写入本地库与 FTS 索引；失败时自动退回本地搜索并提示。
- **本地搜索**：标题/摘要/作者，SQLite FTS5 全文索引（BM25 排序），无 FTS 时回退 LIKE。
- **分页**：每批**最多 20 篇**（`limit` 上限 20）；页面滑到底部自动加载下一批；显示「共 X 篇，已加载 Y 篇」与「已到底」。
  在线搜索的 `offset` 透传给 arXiv API（total 上限 2000）。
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
| 存储 | **SQLite**（SQLAlchemy 2.x），全文检索用 FTS5；向量初期内存 numpy（后续） |
| 定时任务 | APScheduler |
| LLM | `openai` SDK（OpenAI 兼容协议 → DeepSeek），流式 SSE |
| Web 前端 | **Vue 3 + Vite + TypeScript**（Vue Router；样式手写 CSS 变量），`marked` + `katex` 渲染 |
| 桌面 App | pywebview（WebView 窗口 + 托盘）+ PyInstaller 打包，macOS / Windows |
| 配置 | `.env` + `pydantic-settings` |

---

## 6. 数据模型

- `papers`：id(arXiv id)、title、abstract、abstract_clean、authors(JSON)、source、categories(JSON)、primary_category、
  comment、published_at、updated_at、url、pdf_url、created_at
- `folders`：id、name、created_at
- `folder_papers`：folder_id、paper_id（多对多）
- `interactions`：paper_id、liked、saved、hidden、note、updated_at
- `events`：paper_id、kind（shown/skip/like/unlike/save/unsave/hide/unhide/open/ai）、created_at
- `translations`：paper_id、field、target_lang、text、model、created_at
- `analyses`：paper_id、kind（glance / credibility）、result、model、created_at
- `papers_fts`：FTS5 虚拟表（paper_id, title, abstract_clean, authors_text）
- `tags`（可选，第二阶段）

---

## 7. API

```
GET  /api/feed?n=6                 # 下一批推送卡片（排除已看/已隐藏），附带推荐理由
POST /api/events                   # 上报行为：shown / skip / like / unlike / save / unsave / hide / unhide / open / ai
POST /api/seen/reset               # 重置已看记录
GET  /api/papers/{id}              # 论文详情（含已缓存的 AI 结果）
GET  /api/figure/{id}              # 论文配图（按需生成并缓存）
POST /api/papers/{id}/note         # 设置笔记
GET  /api/search?q=&limit=&offset=&online=true|false  # 搜索（在线 arXiv 或本地 FTS），limit 上限 20，返回 {cards, total, has_more, source}
POST /api/ai/translate             # {paper_id | text, lang}
POST /api/ai/analyze               # {paper_id, kind: glance|credibility}（非流式，命中缓存）
POST /api/ai/analyze/stream        # 同上，SSE 流式：status / delta / done / error
POST /api/ai/ask                   # 可选：论文问答（后续）
GET/POST/DELETE /api/folders       # 文件夹管理
POST /api/folders/{id}/papers      # 添加论文到文件夹
DELETE /api/folders/{id}/papers/{paper_id}
GET  /api/library?kind=all|liked|saved|note|hidden|folder:{id}
GET  /api/export?kind=&format=bibtex|markdown|json
POST /api/sync                     # 立即抓取
GET  /api/status                   # 抓取进度、库规模、AI 配置状态
GET  /api/settings                 # 当前配置（不含密钥）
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

# 抓取
ARXIV_CATEGORIES=cs.AI,cs.LG,cs.CL,cs.CV,cs.IR,cs.RO
SYNC_WINDOW_DAYS=90
SYNC_TIMES=12:35,23:30
SYNC_ON_START=true

# LLM（OpenAI 兼容协议，DeepSeek）
LLM_BASE_URL=https://api.deepseek.com
LLM_API_KEY=sk-xxxx
LLM_MODEL=deepseek-chat                # 翻译 / 解读默认
LLM_MODEL_REASONING=deepseek-reasoner  # 真实性分析（可选）

# 功能开关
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

**剩余待定（不阻塞当前版本，可后续再定）**
- AI 辅助搜索的具体形态（关键词扩充 / 语义检索 / 结果总结）。
- 第二阶段推荐模型细节（嵌入模型选择、权重）。
- 深色主题、自动标签等远期功能是否重启。
