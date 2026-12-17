"""每日賺錢點子與機會庫（idea_money）解析與靜態資料建構器。

將 Google Drive `idea_money` 資料夾中的 `YYYY-MM-DD_money_ideas*.md` 轉換為
結構化靜態 JSON（`dashboard/public/data/ideas.json`），供前端「商機點子」子頁進行
關鍵字搜尋、類別篩選、可行性排序與行動版專注閱讀。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from autofetch_mkt.utils import TAIPEI_TZ

SCHEMA_VERSION = "1.0"
_FILE_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_IDEA_HEADING_RE = re.compile(r"^##\s+點子\s*(\d+)\s*[：:]\s*(.+?)\s*$", re.MULTILINE)
_FALLBACK_H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_SCORE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*/\s*5")

CATEGORY_LABELS: dict[str, str] = {
    "airdrop": "空投與早期獎勵",
    "bounty": "獎勵與賞金機會",
    "arbitrage": "海外資訊差與變現",
    "other": "其他機會",
}


def clean_google_docs_markdown(text: str) -> str:
    """清理 Google Docs 匯出 Markdown 時產生的多餘反斜線跳脫與尾端空白。"""
    cleaned = text.lstrip("\ufeff")
    # 還原常見 Google Docs 匯出跳脫：\$ \+ \- \* \_ \[ \] \( \)
    cleaned = re.sub(r"\\([\$+\-*_\[\]()#!])", r"\1", cleaned)
    # 清理行尾兩空格強制換行造成的不必要雜訊
    cleaned = re.sub(r"[ \t]+\r?\n", "\n", cleaned)
    return cleaned


def _strip_frontmatter(text: str) -> tuple[str, str]:
    """移除開頭 YAML Frontmatter（支援 --- 或 ____），回傳 (frontmatter_raw, body)。"""
    m = re.match(r"^(?:---|_{5,})[ \t]*\n(.*?)\n(?:---|_{5,})[ \t]*(?:\n|$)", text, re.DOTALL)
    if not m:
        return "", text
    return m.group(1), text[m.end() :].lstrip("\n")


def _normalize_category(raw_tag: str) -> tuple[str, str]:
    tag = raw_tag.strip()
    if any(k in tag for k in ("空投", "早期獎勵", "積分", "Airdrop")):
        return "airdrop", CATEGORY_LABELS["airdrop"]
    if any(k in tag for k in ("賞金", "黑客松", "Hackathon", "獎勵", "競賽", "Bounty")):
        return "bounty", CATEGORY_LABELS["bounty"]
    if any(k in tag for k in ("資訊差", "變現", "SaaS", "副業", "新點子", "產品", "工具")):
        return "arbitrage", CATEGORY_LABELS["arbitrage"]
    return "other", CATEGORY_LABELS["other"]


def _strip_md_inline(text: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    s = re.sub(r"[*_`]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _extract_field_line(body: str, field_name: str) -> str:
    m = re.search(rf"[-*]\s*\*?\*?{re.escape(field_name)}\*?\*?[：:]\s*(.+)", body)
    return _strip_md_inline(m.group(1)) if m else ""


def _extract_section_bullets(body: str, section_name: str) -> list[str]:
    """抓取某個頂層 `- **section_name**：` 底下的子條列文字。"""
    pattern = re.compile(
        rf"^[-*]\s*\*?\*?{re.escape(section_name)}[^：\n]*\*?\*?[：:]\s*(.*)$",
        re.MULTILINE,
    )
    m = pattern.search(body)
    if not m:
        return []
    lines = body[m.end() :].splitlines()
    collected: list[str] = []
    inline_tail = _strip_md_inline(m.group(1))
    if inline_tail:
        collected.append(inline_tail)
    for line in lines:
        if re.match(r"^[-*]\s+\*\*[^*]+\*\*[：:]", line):
            break
        if re.match(r"^---+$", line.strip()):
            break
        stripped = line.strip()
        if not stripped:
            continue
        cleaned = re.sub(r"^(?:[-*]|\d+\.)\s+", "", stripped)
        cleaned = _strip_md_inline(cleaned)
        if cleaned:
            collected.append(cleaned)
    return collected


def _extract_value_summary(body: str) -> str:
    bullets = _extract_section_bullets(body, "潛在價值評估")
    for b in bullets:
        if "$" in b or "USD" in b.upper():
            # 過濾掉單純「估算依據」長句，優先回傳金額區間行
            if not b.startswith("估算依據"):
                return b[:140]
    return bullets[0][:140] if bullets else ""


def _extract_concept_summary(body: str) -> str:
    bullets = _extract_section_bullets(body, "核心概念與變現邏輯")
    if not bullets:
        return ""
    joined = " ".join(bullets[:2])
    return joined[:180] + ("…" if len(joined) > 180 else "")


def _extract_sources(body: str) -> list[dict[str, str]]:
    m = re.search(r"[-*]\s*\*?\*?驗證來源\*?\*?[：:]", body)
    segment = body[m.start() :] if m else body
    seen: set[str] = set()
    sources: list[dict[str, str]] = []
    for label, url in _LINK_RE.findall(segment):
        clean_url = url.rstrip(".,;)")
        if clean_url in seen:
            continue
        seen.add(clean_url)
        sources.append({"label": _strip_md_inline(label), "url": clean_url})
    return sources


def parse_money_ideas_markdown(raw_text: str, filename: str) -> list[dict[str, Any]]:
    """將單份 `YYYY-MM-DD_money_ideas*.md` 解析為結構化點子清單。"""
    cleaned = clean_google_docs_markdown(raw_text)
    fm_raw, body = _strip_frontmatter(cleaned)

    date_match = _FILE_DATE_RE.search(filename) or _FILE_DATE_RE.search(fm_raw) or _FILE_DATE_RE.search(body[:300])
    doc_date = date_match.group(1) if date_match else "unknown"

    matches = list(_IDEA_HEADING_RE.finditer(body))
    use_fallback = False
    if not matches:
        matches = list(_FALLBACK_H2_RE.finditer(body))
        use_fallback = True

    ideas: list[dict[str, Any]] = []
    for pos, m in enumerate(matches):
        if use_fallback:
            idx_num = pos + 1
            title = _strip_md_inline(m.group(1))
        else:
            idx_num = int(m.group(1))
            title = _strip_md_inline(m.group(2))

        start = m.end()
        end = matches[pos + 1].start() if pos + 1 < len(matches) else len(body)
        section_md = body[start:end].strip()
        section_md = re.sub(r"\n?---+\s*$", "", section_md).strip()

        category_raw = _extract_field_line(section_md, "類型標籤")
        cat_key, cat_label = _normalize_category(category_raw)

        difficulty_detail = _extract_field_line(section_md, "實現難易度")
        difficulty_short = re.split(r"[（(—\-]", difficulty_detail)[0].strip() if difficulty_detail else "未標示"

        feasibility_detail = _extract_field_line(section_md, "可行性評估")
        score_m = _SCORE_RE.search(feasibility_detail)
        feasibility_score = float(score_m.group(1)) if score_m else None
        feasibility_label = (
            re.split(r"[（(—\-]", feasibility_detail)[0].strip() if feasibility_detail else ""
        )

        value_summary = _extract_value_summary(section_md)
        summary = _extract_concept_summary(section_md)
        sources = _extract_sources(section_md)

        stem = Path(filename).stem
        idea_id = f"{doc_date}_{stem}_{idx_num}"
        full_md = f"## 點子 {idx_num}：{title}\n\n{section_md}"

        ideas.append(
            {
                "id": idea_id,
                "date": doc_date,
                "source_file": filename,
                "index_in_day": idx_num,
                "title": title,
                "category": cat_key,
                "category_label": cat_label,
                "category_raw": category_raw,
                "difficulty": difficulty_short,
                "difficulty_detail": difficulty_detail,
                "feasibility_score": feasibility_score,
                "feasibility_label": feasibility_label,
                "value_summary": value_summary,
                "summary": summary,
                "sources": sources,
                "markdown": full_md,
            }
        )

    return ideas


def _dedup_key(item: dict[str, Any]) -> tuple[str, str]:
    title_norm = re.sub(r"[\s「」『』（）()\-—:：]+", "", str(item.get("title", ""))).lower()
    return str(item.get("date", "")), title_norm[:40]


def build_ideas_data(
    *,
    ideas_dir: Path | None,
    out_path: Path,
    clean: bool = False,
) -> dict[str, Any]:
    """掃描 `ideas_dir` 內的所有點子檔，增量合併並寫入 `ideas.json`。"""
    merged: dict[tuple[str, str], dict[str, Any]] = {}

    # 1. 保留既有已編譯點子（增量合併，避免偶發漏抓覆寫舊檔）
    if not clean and out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            for item in existing.get("ideas", []):
                if isinstance(item, dict) and item.get("title"):
                    merged[_dedup_key(item)] = item
        except (OSError, ValueError):
            pass

    # 2. 掃描新檔並覆蓋更新同鍵項目
    files_parsed = 0
    if ideas_dir is not None and ideas_dir.exists():
        candidates = sorted(
            [p for p in ideas_dir.iterdir() if p.is_file() and p.suffix.lower() in {".md", ".txt"}],
            key=lambda p: p.name,
        )
        for path in candidates:
            raw = path.read_text(encoding="utf-8-sig")
            parsed = parse_money_ideas_markdown(raw, path.name)
            if parsed:
                files_parsed += 1
            for item in parsed:
                merged[_dedup_key(item)] = item

    all_ideas = sorted(
        merged.values(),
        key=lambda x: (str(x.get("date", "")), -int(x.get("index_in_day", 99))),
        reverse=True,
    )
    # 同一天依點子 1 -> 2 -> 3 排序（日期倒序、當日順序正序）
    all_ideas.sort(key=lambda x: int(x.get("index_in_day", 99)))
    all_ideas.sort(key=lambda x: str(x.get("date", "")), reverse=True)

    dates = sorted({str(x["date"]) for x in all_ideas if _FILE_DATE_RE.match(str(x.get("date", "")))}, reverse=True)
    category_counts: dict[str, int] = {k: 0 for k in CATEGORY_LABELS}
    for item in all_ideas:
        cat = str(item.get("category", "other"))
        category_counts[cat] = category_counts.get(cat, 0) + 1

    payload = {
        "schema_version": SCHEMA_VERSION,
        "built_at_taipei": datetime.now(TAIPEI_TZ).isoformat(timespec="seconds"),
        "total_ideas": len(all_ideas),
        "total_dates": len(dates),
        "latest_date": dates[0] if dates else None,
        "dates": dates,
        "category_counts": category_counts,
        "ideas": all_ideas,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "files_parsed": files_parsed,
        "total_ideas": len(all_ideas),
        "total_dates": len(dates),
        "latest_date": dates[0] if dates else None,
        "out_path": str(out_path),
    }
