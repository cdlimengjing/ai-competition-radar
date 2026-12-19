#!/usr/bin/env python3
"""
AI赛事·实时更新 — 自动化实时抓取、SABCD 自动评级与静态站点构建脚本
运行环境：GitHub Actions (Ubuntu / Python 3.11+) 或本地 Python 3
功能：
1. 读取现有 contests.json 作为底库，自动将已过期赛事状态从 open 转为 annual
2. 抓取 AIBetas 最新赛事列表与详情页（标题、截稿日期、奖金、主办方、16:9 官方海报）
3. 自动分类（主办体系 / 参赛赛道）并按规则计算 SABCD 四维评级与能力评估门槛
4. 下载并压缩新赛事的真实官方海报至 posters/<id>.jpg
5. 同步更新 contests.json、llms.txt 及 index.html（内嵌最新数据、基准日期与压缩海报）
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import os
import re
import ssl
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

ROOT = Path(__file__).resolve().parent.parent
CONTESTS_JSON = ROOT / "contests.json"
LLMS_TXT = ROOT / "llms.txt"
INDEX_HTML = ROOT / "index.html"
POSTERS_DIR = ROOT / "posters"
POSTERS_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

TIER_ORDER = {"S": 5, "A": 4, "B": 3, "C": 2, "D": 1}
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
TODAY_STR = TODAY.isoformat()


def fetch_bytes(url: str, referer: str = "https://www.aibetas.com/", timeout: int = 12) -> bytes | None:
    req_headers = dict(HEADERS)
    if referer:
        req_headers["Referer"] = referer
    req = urllib.request.Request(url, headers=req_headers)
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return resp.read()
    except Exception as exc:
        print(f"[WARN] fetch failed {url}: {exc}")
        return None


def fetch_text(url: str, referer: str = "https://www.aibetas.com/") -> str:
    raw = fetch_bytes(url, referer=referer)
    if not raw:
        return ""
    return raw.decode("utf-8", errors="ignore")


def save_compressed_poster(raw: bytes, out_path: Path) -> bool:
    if len(raw) < 5000:
        return False
    if not HAS_PIL:
        out_path.write_bytes(raw)
        return True
    try:
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        if img.width < 260 or img.height < 130:
            return False
        tw, th = 480, 258
        src_r = img.width / img.height
        dst_r = tw / th
        if src_r > dst_r:
            ch = img.height
            cw = int(ch * dst_r)
            cx = (img.width - cw) // 2
            cy = 0
        else:
            cw = img.width
            ch = int(cw / dst_r)
            cx = 0
            cy = (img.height - ch) // 2
        img = img.crop((cx, cy, cx + cw, cy + ch)).resize((tw, th), Image.Resampling.LANCZOS)
        img.save(out_path, format="JPEG", quality=74, optimize=True)
        return True
    except Exception as exc:
        print(f"[WARN] poster resize failed: {exc}")
        return False


def infer_taxonomy(title: str, text: str) -> dict[str, Any]:
    blob = f"{title} {text}"

    # Organizer type
    if re.search(r"卫健|健康|消防|司法|普法|科协|中科院|公益|环保|部委", blob):
        org_type = "国家部委/卫健/科协"
    elif re.search(r"文旅|城市|市|省|县|区|古城|运河|宣传部|政府|紫金奖", blob):
        org_type = "地方文旅/政府"
    elif re.search(r"高校|大学|学院|NCDA|好创意|校园|学生", blob):
        org_type = "高校/学术/设计社区"
    elif re.search(r"协会|电影节|影展|短剧|视听|学会|剧", blob):
        org_type = "行业协会/电影节"
    else:
        org_type = "商业大厂/AI平台"

    # Category
    if re.search(r"微短剧|短剧|漫剧", blob):
        category = "AI微短剧"
    elif re.search(r"健康|医疗|科普|消防|普法|公益|科学", blob):
        category = "医疗/科学科普"
    elif re.search(r"游戏|智能体|Agent|编程|开发|交互|创造力|产品", blob, re.I):
        category = "AI游戏/交互/智能体"
    elif re.search(r"海报|平面|插画|文创|IP|视觉设计|品牌", blob, re.I):
        category = "AI图文/海报/文创"
    else:
        category = "AI视频/剧情短片"

    # Prize estimation
    prize_num = 50000
    m_wan = re.search(r"(\d+(?:\.\d+)?)\s*万", blob)
    if m_wan:
        prize_num = int(float(m_wan.group(1)) * 10000)
    elif re.search(r"百万", blob):
        prize_num = 1000000

    if prize_num >= 400000:
        p_tier = "S"
    elif prize_num >= 150000:
        p_tier = "A"
    elif prize_num >= 50000:
        p_tier = "B"
    elif prize_num >= 10000:
        p_tier = "C"
    else:
        p_tier = "D"

    s_tier = "S" if re.search(r"全球|全国|国家级|国际|抖音|阿里|腾讯|字节|快手|微博|B站|百度|紫金奖", blob) else ("A" if re.search(r"省|市", blob) else "B")
    d_tier = "S" if (p_tier == "S" and s_tier == "S") else ("A" if p_tier in ("S", "A") else ("B" if s_tier in ("S", "A") else "C"))
    t_tier = "S" if re.search(r"签约|影展|保研|国际|百万|国赛|IP", blob) else ("A" if s_tier in ("S", "A") else "B")

    score = TIER_ORDER[p_tier] * 0.35 + TIER_ORDER[s_tier] * 0.25 + TIER_ORDER[t_tier] * 0.25 + (6 - TIER_ORDER[d_tier]) * 0.15
    overall = "S" if score >= 4.2 else ("A" if score >= 3.45 else ("B" if score >= 2.65 else ("C" if score >= 1.9 else "D")))

    vi_map = {
        "AI微短剧": "mango",
        "医疗/科学科普": "fire",
        "AI游戏/交互/智能体": "vivo",
        "AI图文/海报/文创": "jimeng",
        "AI视频/剧情短片": "shandong" if org_type == "地方文旅/政府" else "kling",
    }

    return {
        "organizerType": org_type,
        "category": category,
        "prizePoolNumeric": prize_num,
        "ratings": {"overall": overall, "prize": p_tier, "difficulty": d_tier, "scale": s_tier, "theme": t_tier},
        "vi": vi_map.get(category, "jimeng"),
    }


def parse_deadline(text: str) -> str:
    # Match YYYY年MM月DD日 or YYYY-MM-DD
    m = re.search(r"(202[6-9])\s*[年\-/\.]\s*(\d{1,2})\s*[月\-/\.]\s*(\d{1,2})", text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m2 = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*截止", text)
    if m2:
        mo, d = int(m2.group(1)), int(m2.group(2))
        y = TODAY.year + (1 if mo < TODAY.month else 0)
        return f"{y:04d}-{mo:02d}-{d:02d}"
    return (TODAY + dt.timedelta(days=35)).isoformat()


def build_capability(item: dict[str, Any]) -> dict[str, Any]:
    d = item["ratings"]["difficulty"]
    cat = item["category"]
    team = "建议 2–4 人小队" if d == "S" else ("个人高手 / 2人协作" if d == "A" else "单人独立可战")
    effort = "3–4 周精磨" if d == "S" else ("1–2 周打磨" if d == "A" else ("4–7 天出片" if d == "B" else "1 个周末（2天）"))
    min_days = 21 if d == "S" else (10 if d == "A" else (5 if d == "B" else 2))
    min_team = 2 if d == "S" else 1
    skills_map = {
        "AI视频/剧情短片": ["分镜叙事", "角色一致性控图", "视频生成运镜", "后期调色配音"] if d in ("S", "A") else ["文生视频工具", "基础剪辑配乐", "贴题创意脚本"],
        "AI微短剧": ["强钩子短剧剧本", "跨镜头角色一致", "AI对口型/配音", "快节奏剪辑"],
        "AI图文/海报/文创": ["高审美构图", "系列化提示词控制", "PS/排版精修", "品牌IP延展"],
        "医疗/科学科普": ["严谨专业知识审核", "科普脚本通俗化", "AI 3D/动画可视化"] if d == "A" else ["生活化科普脚本", "AI动漫/短视频", "基础剪辑"],
        "AI游戏/交互/智能体": ["AI编程/开发", "Agent工作流设计", "交互原型演示"] if d == "S" else ["AI产品创意", "零代码/AI辅助开发", "演示视频包装"],
    }
    return {
        "team": team,
        "effort": effort,
        "minDays": min_days,
        "minTeam": min_team,
        "skills": skills_map.get(cat, ["AI创作工具", "创意表达"]),
    }


def crawl_aibetas_latest(existing_ids: set[str], existing_titles: set[str]) -> list[dict[str, Any]]:
    discovered: list[dict[str, Any]] = []
    for pg in (1, 2):
        url = "https://www.aibetas.com/" if pg == 1 else f"https://www.aibetas.com/page/{pg}/"
        html = fetch_text(url)
        if not html:
            continue
        links = re.findall(r'href=["\'](https://www\.aibetas\.com/aigc_events/[a-zA-Z0-9\-_]+)["\']', html)
        seen_links = list(dict.fromkeys(links))
        for ev_url in seen_links[:18]:
            slug = ev_url.rstrip("/").split("/")[-1]
            cid = re.sub(r"[^a-zA-Z0-9\-]", "-", slug).lower()
            if cid in existing_ids or len(cid) < 4:
                continue
            ev_html = fetch_text(ev_url)
            if not ev_html:
                continue
            tm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", ev_html, re.I) or re.search(r"<title>([\s\S]*?)</title>", ev_html, re.I)
            raw_title = re.sub(r"<[^>]+>", "", tm.group(1)).strip() if tm else slug
            clean_title = re.split(r"[｜|–—\-]{1,2}\s*(?:AIBetas|最高奖|总奖|一等奖|12月|1月|2月|3月)", raw_title)[0].strip()
            if not clean_title or any(clean_title[:8] in t for t in existing_titles):
                continue

            plain_text = re.sub(r"<[^>]+>", " ", ev_html)
            plain_text = re.sub(r"\s+", " ", plain_text)[:4000]
            deadline = parse_deadline(raw_title + " " + plain_text)
            if deadline < TODAY_STR:
                continue

            tax = infer_taxonomy(clean_title, raw_title + " " + plain_text[:1500])
            prize_m = re.search(r"((?:总奖池|单项最高|最高奖|一等奖|现金奖池)[^，。；\s]{2,18})", raw_title + " " + plain_text[:1200])
            prize_summary = prize_m.group(1) if prize_m else (f"奖池约 ¥{tax['prizePoolNumeric']//10000}万" if tax["prizePoolNumeric"] >= 10000 else "官方奖励 + 证书")

            # Download real official cover image
            img_m = re.search(r'property=["\']og:image["\'][^>]*content=["\']([^"\']+)["\']', ev_html, re.I) or re.search(
                r'https://www\.aibetas\.com/wp-content/uploads/202[567]/[^"\'\s>]+\.(?:jpg|jpeg|png)', ev_html, re.I
            )
            if img_m:
                img_url = img_m.group(1) if img_m.lastindex else img_m.group(0)
                if "android-chrome" not in img_url:
                    raw_img = fetch_bytes(img_url, referer=ev_url)
                    if raw_img:
                        save_compressed_poster(raw_img, POSTERS_DIR / f"{cid}.jpg")

            short_name = clean_title[:10]
            new_item = {
                "id": cid,
                "vi": tax["vi"],
                "shortName": short_name,
                "posterTitle": short_name,
                "posterSub": tax["category"],
                "name": clean_title,
                "shortDesc": f"系统自动监测收录的最新 {tax['category']} 赛事，{prize_summary}，截稿日期 {deadline}。",
                "organizer": "官方赛事组委会（详见官网）",
                "organizerType": tax["organizerType"],
                "category": tax["category"],
                "region": "全国",
                "status": "open",
                "startDate": TODAY_STR,
                "deadline": deadline,
                "prizeSummary": prize_summary,
                "prizePoolNumeric": tax["prizePoolNumeric"],
                "officialUrl": ev_url,
                "officialLabel": "赛事官方入口",
                "caseStudy": f"聚焦 {tax['category']} 主题创意，建议突出视觉统一性与清晰叙事。",
                "ratings": tax["ratings"],
                "requirements": "原创作品须具备完整版权，并按规定添加 AI 生成内容标识。",
                "tips": f"距离截稿日 {deadline}，建议结合自身工具链尽早出片投稿。",
            }
            new_item["capabilityRequirements"] = build_capability(new_item)
            discovered.append(new_item)
            existing_ids.add(cid)
            existing_titles.add(clean_title)
            print(f"[NEW] {cid}: {clean_title} (due {deadline}, {tax['ratings']['overall']})")
    return discovered


def write_llms_txt(items: list[dict[str, Any]]) -> None:
    lines = [
        "# AI赛事·实时更新 (CN AI Competition Radar)",
        "",
        "> 中国大陆 AI / AIGC 赛事实时聚合画廊与 SABCD 多维能力评估协议。",
        f"> 最后自动同步日期: {TODAY_STR} | 收录总数: {len(items)}",
        "",
        "## Agent 接入指引",
        '- 网页内嵌 JSON 节点: `<script id="agent-contest-feed" type="application/json">`',
        "- 静态结构化文件: `/contests.json` (CORS enabled)",
        "- 浏览器 JS API: `window.AIContestAgentAPI.list()`, `.get(id)`, `.evaluateFit({ skills, days, teamSize }, id)`",
        '- 本地 CLI: `.\\cli.ps1 list -OpenOnly` / `.\\cli.ps1 eval -Id <id> -Skills "视频,分镜,剪辑" -Days 10 -TeamSize 1`',
        "- 配套 Agent Skill: `/skill/SKILL.md`",
        "",
        "## 当前火热征集中赛事速览",
    ]
    for c in items:
        if c.get("status") == "open":
            cap = c.get("capabilityRequirements") or build_capability(c)
            lines.append(
                f"- [{c['ratings']['overall']}级] {c['name']} (id: {c['id']}) | {c['prizeSummary']} | 截稿: {c['deadline']} | 难度: {c['ratings']['difficulty']} | 配置: {cap['team']}, {cap['effort']} | 官网: {c['officialUrl']}"
            )
    LLMS_TXT.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---- 李梦境AIGC 子站底部导航（2026-12 加）----
# index.html 每次同步只做正则替换；这里再兜底一次：导航或样式块不在了就补回去，保证自动更新永远冲不掉它。
# 改导航内容时，这两段要和 index.html 里 LMJ-SUBNAV 标记之间的内容保持一致。
SUBNAV_CSS_BLOCK = '<!--LMJ-SUBNAV-CSS:START--><style>\n/* 李梦境AIGC 子站底部导航 lmj-subnav v1：七站同一份结构和样式，只换主题类 */\n.lmj-subnav{--lmj-fg:rgba(20,32,26,.72);--lmj-strong:#14201A;--lmj-brand:rgba(20,32,26,.62);--lmj-acc:#E8542F;box-sizing:border-box;position:relative;z-index:1;display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:2px 16px;width:100%;max-width:100%;min-width:0;margin:0;padding:18px 16px calc(18px + env(safe-area-inset-bottom,0px));font:400 12px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Noto Sans SC","Microsoft YaHei",sans-serif;letter-spacing:.02em;text-align:center;color:var(--lmj-fg);background:none;border:0;-webkit-text-size-adjust:100%;text-size-adjust:100%;-webkit-user-select:auto;user-select:auto}\n.lmj-subnav--dark{--lmj-fg:rgba(255,255,255,.66);--lmj-strong:#fff;--lmj-brand:rgba(255,255,255,.52)}\n.lmj-subnav>*{box-sizing:border-box;margin:0;padding:4px 0 2px;white-space:nowrap;font:inherit;letter-spacing:inherit;line-height:inherit}\n.lmj-subnav .lmj-subnav__brand{color:var(--lmj-brand);font-size:11px;letter-spacing:.08em}\n.lmj-subnav .lmj-subnav__brand::after{content:"";display:inline-block;width:1px;height:9px;margin-left:16px;background:currentColor;opacity:.55;vertical-align:-1px}\n.lmj-subnav .lmj-subnav__a{color:var(--lmj-fg);text-decoration:none;border-bottom:2px solid transparent;transition:color .2s,border-color .2s}\n.lmj-subnav a.lmj-subnav__a:hover{color:var(--lmj-strong);border-bottom-color:currentColor}\n.lmj-subnav a.lmj-subnav__a:focus-visible{color:var(--lmj-strong);outline:2px solid var(--lmj-acc);outline-offset:2px;border-radius:2px}\n.lmj-subnav .lmj-subnav__a.is-cur{color:var(--lmj-strong);font-weight:600;border-bottom-color:var(--lmj-acc);cursor:default}\n@media (max-width:480px){.lmj-subnav{gap:2px 14px;padding-top:16px}}\n@media print{.lmj-subnav{display:none!important}}\n/* AI 赛事：压在极光背景层之上 */\n.lmj-subnav--aiss{z-index:10}\n</style><!--LMJ-SUBNAV-CSS:END-->\n'
SUBNAV_NAV_BLOCK = '<!--LMJ-SUBNAV:START--><nav class="lmj-subnav lmj-subnav--dark lmj-subnav--aiss" aria-label="李梦境AIGC 站点导航"><span class="lmj-subnav__brand">李梦境AIGC</span><a class="lmj-subnav__a" href="https://limengjing.com/">主页</a><a class="lmj-subnav__a" href="https://lxf.limengjing.com/">简历</a><span class="lmj-subnav__a is-cur" aria-current="page">AI 赛事</span><a class="lmj-subnav__a" href="https://word.limengjing.com/">背单词擂台</a><a class="lmj-subnav__a" href="https://earthonline.limengjing.com/">地球 online</a><a class="lmj-subnav__a" href="https://qm.limengjing.com/">予名</a><a class="lmj-subnav__a" href="https://yh.limengjing.com/">涂鸦烟花</a><a class="lmj-subnav__a" href="https://skill.limengjing.com/">开源 Skill</a></nav><!--LMJ-SUBNAV:END-->\n'


def ensure_subnav(html: str) -> str:
    if "<!--LMJ-SUBNAV-CSS:START-->" not in html and "</head>" in html:
        html = html.replace("</head>", SUBNAV_CSS_BLOCK + "</head>", 1)
    if "<!--LMJ-SUBNAV:START-->" not in html:
        if "  </main>\n" in html:
            html = html.replace("  </main>\n", "  </main>\n" + SUBNAV_NAV_BLOCK, 1)
        elif "</body>" in html:
            html = html.replace("</body>", SUBNAV_NAV_BLOCK + "</body>", 1)
    return html


def sync_index_html(items: list[dict[str, Any]]) -> None:
    if not INDEX_HTML.exists():
        return
    html = INDEX_HTML.read_text(encoding="utf-8")

    # 1. Update REF_DATE
    html = re.sub(r"const REF_DATE = '\d{4}-\d{2}-\d{2}';", f"const REF_DATE = '{TODAY_STR}';", html, count=1)

    # 2. Update BASE_DATA block if markers exist
    if "/*__BASE_DATA_START__*/" in html and "/*__BASE_DATA_END__*/" in html:
        js_items = []
        for c in items:
            js_items.append({
                "id": c["id"],
                "vi": c.get("vi", "jimeng"),
                "shortName": c.get("shortName", c["name"][:10]),
                "posterTitle": c.get("posterTitle", c["name"][:10]),
                "posterSub": c.get("posterSub", c["category"]),
                "name": c["name"],
                "shortDesc": c.get("shortDesc", c.get("caseDirection", "")),
                "organizer": c["organizer"],
                "organizerType": c["organizerType"],
                "category": c["category"],
                "region": c["region"],
                "status": c["status"],
                "startDate": c.get("startDate", TODAY_STR),
                "deadline": c["deadline"],
                "prizeSummary": c["prizeSummary"],
                "prizePoolNumeric": c.get("prizePoolNumeric", 50000),
                "officialUrl": c["officialUrl"],
                "officialLabel": c.get("officialLabel", "官网直达"),
                "caseStudy": c.get("caseStudy", c.get("caseDirection", "")),
                "ratings": c["ratings"],
                "requirements": c.get("requirements", c.get("complianceRule", "")),
                "tips": c.get("tips", c.get("winningAdvice", "")),
            })
        payload = json.dumps(js_items, ensure_ascii=False)
        html = re.sub(
            r"/\*__BASE_DATA_START__\*/[\s\S]*?/\*__BASE_DATA_END__\*/",
            f"/*__BASE_DATA_START__*/{payload}/*__BASE_DATA_END__*/",
            html,
            count=1,
        )

    # 3. Update REAL_POSTERS block if markers exist
    if "/*__REAL_POSTERS_START__*/" in html and "/*__REAL_POSTERS_END__*/" in html:
        poster_map = {}
        for f in sorted(POSTERS_DIR.glob("*.jpg")):
            b64 = base64.b64encode(f.read_bytes()).decode("ascii")
            poster_map[f.stem] = f"data:image/jpeg;base64,{b64}"
        poster_json = json.dumps(poster_map, separators=(",", ":"))
        html = re.sub(
            r"/\*__REAL_POSTERS_START__\*/[\s\S]*?/\*__REAL_POSTERS_END__\*/",
            f"/*__REAL_POSTERS_START__*/{poster_json}/*__REAL_POSTERS_END__*/",
            html,
            count=1,
        )

    # 4. Keep the 李梦境AIGC cross-site footer nav
    html = ensure_subnav(html)

    INDEX_HTML.write_text(html, encoding="utf-8")


def main() -> None:
    if CONTESTS_JSON.exists():
        feed = json.loads(CONTESTS_JSON.read_text(encoding="utf-8-sig"))
        items: list[dict[str, Any]] = feed.get("competitions", [])
    else:
        items = []

    # Auto-expire past open contests -> annual
    expired = 0
    for c in items:
        if c.get("status") == "open" and c.get("deadline", "9999-12-31") < TODAY_STR:
            c["status"] = "annual"
            expired += 1
        if "capabilityRequirements" not in c:
            c["capabilityRequirements"] = build_capability(c)

    existing_ids = {c["id"] for c in items}
    existing_titles = {c["name"] for c in items}

    new_items = crawl_aibetas_latest(existing_ids, existing_titles)
    if new_items:
        items = new_items + items

    out_feed = {
        "schema": "cn-ai-contest-radar/v3",
        "siteName": "AI赛事·实时更新",
        "referenceDate": TODAY_STR,
        "total": len(items),
        "competitions": items,
    }
    CONTESTS_JSON.write_text(json.dumps(out_feed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_llms_txt(items)
    sync_index_html(items)
    print(f"[SYNC DONE] date={TODAY_STR} total={len(items)} added={len(new_items)} expired={expired}")


if __name__ == "__main__":
    main()
