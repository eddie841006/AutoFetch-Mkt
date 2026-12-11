# AutoFetch-Mkt 全領域排程指令總表（Muse 爬蟲 + Gemini 情報排程）

本目錄收錄四大市場領域的 **Muse / `ball` 自動爬蟲排程指令** 與 **Gemini 每日情報分析排程 Prompt**。所有每日簡報皆採用同一套 **YAML Frontmatter + Markdown** 規範，方便後續建立儀表板時直接掃描掛載與視覺化渲染。

---

## 一、Muse / `ball` 爬蟲排程指令總表

> **增量合併機制**：系統已內建分領域增量合併（Incremental Merge），分開時段執行不同 `--group` 時，只會更新該領域的 `.md` / `.json`，並保留當日其他領域最新數據重新彙整 `daily_overview.md` 與 `manifest.json`，絕不互相覆寫成空值。

### 方案 A（推薦）：依各市場收盤與更新節奏分時排程（台北時間 Asia/Taipei）

| 排程主題 | 對應領域 (`domain`) | 建議 Muse 排程時間 | Cron 表達式（台北） | Muse 執行指令 | 產出精簡檔（同步至雲端 `llm_daily/latest/`） |
|---|---|---|---|---|---|
| **美股衍生品、總經與匯率** | `macro_us_fx` | 週二～週六 06:30（美股收盤後） | `30 6 * * 2-6` | `python3 run_crawler.py --group macro_us_fx` | `macro_us_fx_daily.md/.json` + 更新 `daily_overview.md` |
| **區塊鏈與衍生品** | `crypto_onchain` | 每日 07:30（美股現貨 ETF 結算後） | `30 7 * * *` | `python3 run_crawler.py --group crypto_onchain` | `crypto_onchain_daily.md/.json` + 更新 `daily_overview.md` |
| **台灣股市與三大法人** | `equities_tw` | 週一～週五 15:30（三大法人籌碼公布後） | `30 15 * * 1-5` | `python3 run_crawler.py --group equities_tw` | `equities_tw_daily.md/.json` + 更新 `daily_overview.md` |
| **跨市場總覽首頁（全量校準）** | `all` | 每日 07:45 或 20:00（選配全量補齊） | `45 7 * * *` | `python3 run_crawler.py` | 全部 25 來源一次更新 + `daily_overview.md` + `manifest.json` |

### 方案 B（極簡）：單一全量排程

若不想切分多條排程，只設兩條全量排程即可涵蓋美股早盤與台股盤後：

```bash
# 每日 07:30（台北）：抓齊全市場 25 來源（涵蓋隔夜美股、ETF、Crypto 與 ECB 匯率）
python3 run_crawler.py

# 週一～週五 15:30（台北）：台股盤後單獨補更新 TWSE 與 FinMind 三大法人籌碼
python3 run_crawler.py --group equities_tw
```

### 移交給 `ball` 的標準同步目錄規劃（與 Google Drive `AI_Daily_Financial_Analysis/` 1:1 鏡像）

- **Raw Data（日後程式碼／回測用）**：本機 `output/raw/YYYY-MM-DD_HHMM/` → 雲端 `AI_Daily_Financial_Analysis/01_muse_data/raw/`
- **LLM 每日精簡層（Gemini 排程讀取用）**：
  - 本機 `output/llm_daily/latest/` → 雲端 `AI_Daily_Financial_Analysis/01_muse_data/llm_daily/latest/`
  - 本機 `output/llm_daily/archive/YYYY-MM-DD/` → 雲端 `AI_Daily_Financial_Analysis/01_muse_data/llm_daily/archive/YYYY-MM-DD/`
- **Gemini 簡報輸出區**：`AI_Daily_Financial_Analysis/02_gemini_briefs/latest/` 與 `archive/YYYY-MM-DD/`
- **規格書與排程 Prompt**：`AI_Daily_Financial_Analysis/03_specs_and_prompts/`
- **未來儀表板整合區**：`AI_Daily_Financial_Analysis/04_dashboard_exports/`

---

## 二、Gemini 每日情報排程總表（全數輸出標準 Markdown + Frontmatter）

> **建議錯開時間**：每個 Gemini 排程排在對應 Muse 爬蟲完成後 **15–20 分鐘** 啟動，確保 `ball` 已完成雲端同步。

| 儀表板頁籤 | 建議 Gemini 排程時間（台北） | 讀取的 Muse 精簡檔 | Prompt 檔案 | 建議存檔檔名（供儀表板讀取） |
|---|---|---|---|---|
| **美股衍生品、總經與匯率** | 週二～週六 07:00 | `macro_us_fx_daily.md/.json` | [gemini_macro_us_fx_prompt.md](gemini_macro_us_fx_prompt.md) | `briefs/YYYY-MM-DD/macro_us_fx_brief.md` |
| **區塊鏈與衍生品** | 每日 08:00 | `crypto_onchain_daily.md/.json` | [gemini_crypto_daily_prompt.md](gemini_crypto_daily_prompt.md) | `briefs/YYYY-MM-DD/crypto_onchain_brief.md` |
| **台灣股市與三大法人** | 週一～週五 16:00 | `equities_tw_daily.md/.json` | [gemini_equities_tw_prompt.md](gemini_equities_tw_prompt.md) | `briefs/YYYY-MM-DD/equities_tw_brief.md` |
| **跨市場總覽首頁** | 每日 08:20（或 16:30 盤後彙整） | `daily_overview.md` + 全領域 `.md` / 當日簡報 | [gemini_daily_overview_prompt.md](gemini_daily_overview_prompt.md) | `briefs/YYYY-MM-DD/daily_overview_brief.md` |

---

## 三、儀表板統一 YAML Frontmatter 欄位契約

四大 Gemini 簡報與 Muse 數據卡共用同一套 Frontmatter 契約，後續建立儀表板時可直接以 YAML 解析器讀出卡片標題、日期、紅黃綠燈號與核心 KPI：

- `report_type`：`daily_data_card`（Muse 爬蟲數據卡）或 `daily_brief`（Gemini AI 分析簡報）
- `domain`：`all`｜`crypto_onchain`｜`macro_us_fx`｜`equities_tw`
- `date`：`YYYY-MM-DD`
- `risk_level`：`red`｜`yellow`｜`green`
- `key_metrics`：該領域核心 KPI 鍵值對（供首頁數字卡片渲染）
- `takeaways`：3 條一句話交易與風控重點（供首頁摘要條列渲染）
- `top_news`：近 24–72 小時關鍵新聞精選陣列（含 `category`、`title`、`impact`、`source`，供儀表板頭條新聞卡片渲染）
