# AI赛事·实时更新（CN AI Competition Radar）

中国大陆 AI / AIGC 赛事实时聚合画廊与 **SABCD 多维能力评估系统**，支持 **Vercel / Cloudflare Pages / Netlify** 零构建一键部署，内置 **GitHub Actions 每日自动抓取更新** 与 **Agent-Readable（智能体可读）Skill / CLI 协议**。

---

## 核心特性

- **全品类赛事覆盖**：横跨地方文旅城市宣传、国家卫健委/消防/司法/中科院科普、行业协会微短剧与电影节、商业大厂（阿里/腾讯/可灵/即梦/B站/微博/百度）及高校学科国赛。
- **暗夜弥散极光 × 液态毛玻璃画廊**：默认「策展画册」方格海报墙 + 「策略象限（奖金 × 难度 5×5）」双视图，首批实扒嵌入 19 张真实 16:9 官方高清海报。
- **极简「我能打吗？」实力自检抽屉**：四维雷达 + 能量进度条 + 建议团队/投入周期/核心考察技能 + 破局建议与避坑红线。
- **本地持久化「我的关注」**：卡片标题右侧一键关注，状态保存在浏览器本地 `localStorage`。
- **全静态、中国大陆直连极速加载**：已自托管 `assets/tailwindcss.min.js`，无 Google / 海外 CDN 依赖。

---

## 实时自动抓取能力（GitHub Actions）

本仓库内置自动化抓取与构建流水线：

- **定时工作流**：[`.github/workflows/sync-contests.yml`](./.github/workflows/sync-contests.yml)
  - 每天北京时间 **08:00** 与 **20:00** 自动运行（亦可在 GitHub Actions 页面点击 `Run workflow` 随时手动触发）。
- **采集与构建脚本**：[`scripts/sync_contests.py`](./scripts/sync_contests.py)
  1. 自动巡检并下线已过期赛事（`deadline < today` 自动由 `open` 转为 `annual`）；
  2. 自动抓取最新中国大陆 AI 赛事与真实 16:9 官方海报并压缩至 `posters/`；
  3. 自动按规则打标 SABCD 四维评级与参赛能力门槛；
  4. 自动重建 `contests.json`、`llms.txt` 与 `index.html` 并提交回 `main` 分支，**自动触发 Vercel / Cloudflare Pages / Netlify 重新部署**。

---

## 一键部署到自己的网站

将本仓库直接导入 **Vercel**、**Cloudflare Pages** 或 **Netlify**：

- **Build Command（构建命令）**：留空（纯静态零构建）
- **Output / Publish Directory（输出目录）**：`.`（根目录）
- 绑定你的二级域名（例如 `ai.yourdomain.com`）即可生效。
- 仓库已内置 `vercel.json` 与 `_headers`，自动为 `/contests.json`、`/llms.txt`、`/skill/SKILL.md` 开启 `CORS (*)`，方便外部 AI Agent 直接读取。

---

## Agent 接入 / Skill / CLI 能力评估

- **网页内嵌结构化 JSON**：`<script id="agent-contest-feed" type="application/json">`
- **静态开放接口**：`/contests.json`、`/llms.txt`
- **浏览器 Agent API**：`window.AIContestAgentAPI.list()` / `.get(id)` / `.evaluateFit({ skills, days, teamSize }, id)`
- **配套 Agent Skill**：[`skill/SKILL.md`](./skill/SKILL.md)
- **本地 CLI（Windows PowerShell）**：
  ```powershell
  # 筛选正在征集且难度 ≤ B 的赛事
  .\cli.ps1 list -OpenOnly -MaxDifficulty B -Format table

  # 结合你的技能栈与可用时间做实力匹配打分
  .\cli.ps1 eval -Id flova-aliyun-2026 -Skills "AI视频,分镜,剪辑" -Days 10 -TeamSize 1
  ```
