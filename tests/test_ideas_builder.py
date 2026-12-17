"""商機點子庫（idea_money）解析器與增量編譯單元測試。"""

from __future__ import annotations

import json
from pathlib import Path

from autofetch_mkt.ideas_builder import build_ideas_data, parse_money_ideas_markdown

SAMPLE_MD = r"""---

date: 2026-12-17 title: 每日賺錢點子與機會整理 (2026-12-17) idea\_count: 2

---

# 每日賺錢點子與機會整理（2026-12-17）

## 點子 1：Delpho（HyperEVM）穩定幣 12x 積分雙挖

- **類型標籤**：空投／早期獎勵（HyperEVM 原生穩定幣）
- **核心概念與變現邏輯**：
  - 鎖定 \*\*USDC / USDT\*\* 鑄造 `USDV` 並享 \+5% 加成。
- **實現難易度與可行性評估**：
  - **實現難易度**：低～中（需跨鏈至 HyperEVM）
  - **可行性評估**：中高（3.5 / 5 — 雙重審計）
- **潛在價值評估（USD）**：
  - 單季預估收益：**\$200 – \$2,000+ USD**
- **驗證來源**：
  - [Delpho Airdrop — Airdrops.io](https://airdrops.io/delpho/)

---

## 點子 2：Twilio Voice AI Hackathon（\$30,000 USD 現金）

- **類型標籤**：獎勵與賞金機會（黑客松）
- **核心概念與變現邏輯**：
  - 僅約 118 人報名，10 個現金獎項。
- **實現難易度與可行性評估**：
  - **實現難易度**：中（串接語音串流）
  - **可行性評估**：高（4.5 / 5 — 投資報酬率極高）
- **潛在價值評估（USD）**：
  - 賽道冠軍：**\$7,500 USD**
- **驗證來源**：
  - [Official Rules](https://twilio.devpost.com/rules)
"""


def test_parse_money_ideas_markdown_extracts_metadata_and_cleans_escapes() -> None:
    ideas = parse_money_ideas_markdown(SAMPLE_MD, "2026-12-17_money_ideas.md")
    assert len(ideas) == 2

    first, second = ideas
    assert first["date"] == "2026-12-17"
    assert first["category"] == "airdrop"
    assert first["difficulty"] == "低～中"
    assert first["feasibility_score"] == 3.5
    assert "$200" in first["value_summary"]
    assert r"\$" not in first["markdown"]
    assert first["sources"] == [{"label": "Delpho Airdrop — Airdrops.io", "url": "https://airdrops.io/delpho/"}]

    assert second["category"] == "bounty"
    assert second["feasibility_score"] == 4.5
    assert "$30,000" in second["title"]


def test_build_ideas_data_merges_and_deduplicates(tmp_path: Path) -> None:
    ideas_dir = tmp_path / "idea_money"
    ideas_dir.mkdir()
    (ideas_dir / "2026-12-17_money_ideas.md").write_text(SAMPLE_MD, encoding="utf-8")
    # 模擬同日重複檔不產生重複點子
    (ideas_dir / "2026-12-17_money_ideas_0400.md").write_text(SAMPLE_MD, encoding="utf-8")

    out_path = tmp_path / "public" / "ideas.json"
    res = build_ideas_data(ideas_dir=ideas_dir, out_path=out_path)
    assert res["total_ideas"] == 2
    assert res["latest_date"] == "2026-12-17"

    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload["category_counts"]["airdrop"] == 1
    assert payload["category_counts"]["bounty"] == 1
