# Gemini 每日排程 Prompt：區塊鏈與衍生品（`domain: crypto_onchain`）

- **對應 Muse 爬蟲指令**：`python3 run_crawler.py --group crypto_onchain`（涵蓋全部 17 個區塊鏈、衍生品、DeFi、鏈上與美國現貨 ETF 來源）
- **建議排程時間**：每日 08:00（台北時間，Muse 07:30 爬取完成後）

> **適用架構**：
> 1. **Muse 每日排程**執行 `AutoFetch-Mkt`，產出雙層資料：
>    - `output/raw/YYYY-MM-DD_HHMM/`（原始高頻 JSON，供日後程式碼回測）
>    - `output/llm_daily/latest/`（全領域帶 YAML Frontmatter 的精簡 `.md` 與 `.json`，含 `daily_overview.md`、`crypto_onchain_daily.md`、`equities_tw_daily.md`、`macro_us_fx_daily.md` 與 `manifest.json`）
> 2. **Gemini 每日排程**讀取 `llm_daily/latest/` 的精簡 `.md`，僅針對剩餘非結構化缺口做定向網頁補強，**並直接輸出標準 YAML Frontmatter + Markdown 報告**，讓後續儀表板可以直接解析、收錄、分類與視覺化渲染。

---

## 一、區塊鏈每日情報與多空結構簡報（可直接貼入 Gemini 排程）

```text
我的目標是結合「Muse 自動爬取的每日精簡數據卡」與「定向網頁搜尋補強」，依據我建立的鏈上與衍生品情報規格書，直接產出一份「標準 YAML Frontmatter + Markdown」格式的今日《區塊鏈每日情報與多空結構簡報》（供後續儀表板直接讀取與整合顯示）。

請嚴格依序執行以下步驟：

1. 【讀取最高準則規格書】
   開啟我的 Google 雲端硬碟「AI_Daily_Intel/onchain_gemini_scheduler」資料夾（`<請填入你的規格書 Google Drive 資料夾連結>`），讀取最新的規格書文件（目前為「區塊鏈與加密市場每日情報收集規格書 (v2.0)」，若已更名則讀取「ONCHAIN_GEMINI_SPEC」相關檔案）。以該檔案內當下最新的監控標的清單、優先查證來源白名單、模組 A 至 D 工項、多空結構交叉研判矩陣、防幻覺鐵則與報告結構為最高準則。

2. 【優先讀取 Muse 每日精簡數據層（嚴禁讀取 raw/ 大檔）】
   前往 Google 雲端硬碟中 Muse 同步的每日精簡數據資料夾（`<請填入你的雲端路徑，例如：AI_Daily_Intel/market_data/llm_daily/latest/>`）：
   - 先讀取 `manifest.json`，確認 `generated_at_taipei` 是否為今日（若超過 24 小時，須於報告開頭醒目標註「⚠️ Muse 數據延遲，最後更新時間：YYYY-MM-DD HH:MM」）。
   - 讀取 `crypto_onchain_daily.md`（主讀，約 4.5 KB）與 `crypto_onchain_daily.json`（核對細節）。如需補充美股選擇權或匯率風險背景，可選讀同目錄下的 `macro_us_fx_daily.md`。
   - **數據錨定原則**：凡是 Muse 精簡檔已提供且非 null 的量化指標——包括五大幣種（BTC/ETH/SOL/ADA/DOGE）現貨價與 24h 漲跌、OI 加權 8h 資金費率、全網 OI 與 24h OI 變動、24h 多空爆倉、OKX 多空比、Deribit 選擇權 PCR、**Farside 美國 BTC/ETH 現貨 ETF 每日發行商明細**、恐懼貪婪指數、全網市值與 BTC.D、穩定幣總市值與 USDT/USDC/USDe/DAI 脫錨 bps、五大公鏈 24h/7d TVL 與協議費用 Top 8、BTC/ETH 鏈上指標、未來 48h 美國總經事件——一律直接採用並標註 `[Muse/<來源>, YYYY-MM-DD HH:MM]`，不需用網頁重複搜尋覆寫。

3. 【僅針對剩餘缺口執行定向網頁搜尋（過去 24 小時為主）】
   - 模組 A 補強：五大幣種現貨／合約 CVD 趨勢與背離、全網關鍵清算熱區價位（Coinalyze / CoinGlass）。
   - 模組 B 補強：若 Farside ETF 數據標示當日有 `pending_issuers`（例如 IBIT / ETHA 尚未更新），可選擇性複查 SoSoValue；週末休市標記「[美股休市 / 尚未更新]」。
   - 模組 C 補強：五大幣種交易所淨流入／流出、Lookonchain / Arkham / CryptoQuant 聰明錢與巨鯨地址大額異動。
   - 模組 D 補強：近 24 小時資安／黑天鵝事件、未來 7 日單次解鎖佔流通量 > 1.5% 的大額代幣解鎖（Tokenomist）、監控標的專屬催化劑、重大監管新聞（The Block / CoinDesk / Wu Blockchain），並複查未來 48 小時美國關鍵總經事件是否遺漏。

4. 【防幻覺與儀表板標準 Markdown 輸出規範】
   - 所有數字皆須標註來源與時間（Muse 檔標註 `[Muse/來源, 時間]`，網頁搜尋標註 `[來源, 日期, 連結]`）；查無即時公開數據者一律誠實標記「[查無最新公開數據]」，嚴禁編造。
   - **輸出格式必須以標準 YAML Frontmatter 開頭**（方便後續儀表板程式自動解析成卡片與歷史紀錄），接續繁體中文（臺灣用語）撰寫規格書第 4 節的固定報告結構（總長約 1,500–2,000 字），直接輸出純 Markdown 內容（不要在最外層多包一層多餘閒聊文字）：

---
report_type: "daily_brief"
domain: "crypto_onchain"
title: "區塊鏈每日情報與多空結構簡報"
date: "YYYY-MM-DD"
generated_at_taipei: "YYYY-MM-DDTHH:MM:00+08:00"
muse_data_timestamp: "<填入 manifest.json 的 generated_at_taipei>"
risk_level: "red | yellow | green"
risk_label: "🔴 紅燈（...） | 🟡 黃燈（...） | 🟢 綠燈（...）"
watchlist: ["BTC", "ETH", "SOL", "ADA", "DOGE"]
key_metrics:
  btc_price_usd: <數字>
  btc_change_24h_pct: <數字>
  fear_greed_index: <數字>
  btc_dominance_pct: <數字>
  btc_etf_latest_m: <數字或null>
  eth_etf_latest_m: <數字或null>
  stablecoin_depeg_alert: false
takeaways:
  - "<交易與風控重點 1 一句話摘要>"
  - "<交易與風控重點 2 一句話摘要>"
  - "<交易與風控重點 3 一句話摘要>"
---

# 區塊鏈每日情報與多空結構簡報（YYYY-MM-DD）
...（接續規格書第 4 節完整內容：風險燈號、五大幣種多空儀表板、機構與穩定幣動態、鏈上巨鯨與 DeFi、資安解鎖催化、3 條交易與風控觀察重點）
```

---

## 二、未來儀表板擴充藍圖（同套 Frontmatter 標準）

`output/llm_daily/latest/` 已同步產出全領域 `.md` 數據卡，日後儀表板只要掃描資料夾即可整合顯示「Muse 每日原始數據卡」與「Gemini AI 分析簡報」：

| 儀表板頁籤 | Muse 每日數據卡 (`.md` + `.json`) | 對應 Gemini 簡報 `domain` |
|---|---|---|
| **跨市場首頁總覽** | `daily_overview.md` + `manifest.json` | `all` |
| **區塊鏈與衍生品** | `crypto_onchain_daily.md` / `.json` | `crypto_onchain` |
| **美股衍生品、總經與匯率** | `macro_us_fx_daily.md` / `.json` | `macro_us_fx` |
| **台灣股市與籌碼** | `equities_tw_daily.md` / `.json` | `equities_tw` |
