---
name: cn-ai-contest-evaluator
description: Read the "AI赛事·实时更新" mainland China AI competition radar (contests.json / llms.txt / HTML #agent-contest-feed / cli.ps1) and evaluate a user's personal capability fit, win probability, skill gaps, and execution plan for any AI/AIGC competition.
---

# 中国大陆 AI 赛事能力评估顾问 (AI赛事·实时更新 Skill)

当用户询问“我适合参加哪个 AI 比赛”、“帮我评估一下我参加 XXX 比赛有多大胜算”或提供本看板网页 / `contests.json` 时，按本 Skill 执行结构化能力评估。

## 1. 数据读取方式（按优先级）

1. **本地 JSON / CLI（最快、零 Token 浪费）**：
   - 直接读取 `contests.json`；或运行本地 CLI：
     - 列出征集中赛事：`powershell -ExecutionPolicy Bypass -File cli.ps1 list -OpenOnly -Format json`
     - 查看单赛详情：`powershell -ExecutionPolicy Bypass -File cli.ps1 show -Id <contest_id>`
     - 自动打分评估：`powershell -ExecutionPolicy Bypass -File cli.ps1 eval -Id <contest_id> -Skills "视频,分镜,剪辑" -Days 10 -TeamSize 1`
2. **读取网页 DOM（无本地文件时）**：
   - 解析页面中的 `<script id="agent-contest-feed" type="application/json">` 节点（已剔除图片 Base64，仅保留纯结构化赛事与能力门槛字段）。
   - 若在浏览器环境，可直接调用 `window.AIContestAgentAPI.list()` / `.get(id)` / `.evaluateFit({ skills, days, teamSize }, id)`。

## 2. 用户画像采集（若上下文尚缺）

在给出评估前，快速确认用户的 4 项核心输入（如用户已在历史对话或作品集中体现则直接推断，不要啰嗦追问）：
- **核心技能与工具栈**：例如 AI视频（可灵/即梦/Runway）、平面/IP设计（Midjourney/Flux/PS）、短剧剧本、AI编程/Agent、医学/科研专业背景等
- **团队配置**：单人独立 / 2–4 人小队
- **截稿前可投入时间**：例如 2 天周末 / 1 周 / 3 周以上
- **核心参赛诉求**：冲现金奖金 / 攒国赛保研或简历背书 / 涨粉起号 / 新手练手

## 3. 能力评估与输出规范

严格基于赛事的 **SABCD 四维评级**（奖金 / 难度 / 规模 / 主题）与 **capabilityRequirements**（建议团队配置、投入周期、核心考察能力、避坑红线）输出精简、可落地的决策报告：

1. **综合匹配度评分（0–100 分）与一句话结论**：
   - `80–100`：强烈建议冲刺（优势高度匹配）
   - `60–79`：具备实力可尝试（需补齐 1 项关键短板）
   - `< 60`：建议组队或改投蓝海替代赛（直接推荐 2 个同赛道更低难度的替代赛事）
2. **实力雷达对照（我的优势 vs 核心风险/短板）**
3. **最省力破局选题建议**：结合该赛事 `caseDirection`（标杆作品风向）与 `winningAdvice`，给出 2 个具体可落地的作品构思
4. **倒排执行清单**：按距 `deadline` 剩余天数拆分关键节点（选题 → 资产/控图 → 生成/开发 → 后期合规标注 → 提交）
