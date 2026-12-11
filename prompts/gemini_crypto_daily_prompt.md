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
   - 模組 D 補強（含近期幣圈重要新聞整理）：檢索過去 24–72 小時幣圈重要新聞（精選 4–6 則，優先查證 The Block / CoinDesk / Wu Blockchain / DL News），涵蓋：近 24 小時資安／黑天鵝事件、未來 7 日單次解鎖佔流通量 > 1.5% 的大額代幣解鎖（Tokenomist）、監控五大幣種（BTC/ETH/SOL/ADA/DOGE）生態催化劑、機構／交易所動態、重大監管新聞，並複查未來 48 小時美國關鍵總經事件是否遺漏；每則新聞須附上「事件摘要 → 對市場多空影響判讀 → `[來源, 日期, 連結]`」。

4. 【深度交叉分析鐵則（嚴禁只做數據條列／流水帳）】
   - **定位區分**：Muse 產出的 `crypto_onchain_daily.md` 已經做好了數據條列；你的核心價值是**把這些數據轉化為有因果邏輯的多空研判與交易決策依據**，嚴禁只把表格數字重抄一遍！
   - 必須在報告中明確完成以下四組交叉深度分析：
     1. **資費變化 × 跨所分歧分析**：結合 `crypto_onchain_daily.json` 中的當前 8h OI 加權資費、`funding_change_24h_bps`（24h 資費變化）、年化費率，以及 OKX vs Hyperliquid（鏈上大戶）vs 全網的費率分歧，明確判讀市場槓桿是在「多頭過熱追高」、「空頭擁擠蓄勢軋空」還是「去槓桿均值回歸」。
     2. **CVD × 永續基差（Basis）× 資金費率三維對應分析**：結合 Muse 的 `perp_spot_basis_bps`（正溢價／負貼水）與資費方向，對照網頁查得的現貨／合約 CVD 動向，明確區分當前行情是「現貨真實買賣盤主導（趨勢延續度高）」還是「合約槓桿主導（易出現假突破／插針反殺）」，並點出關鍵背離訊號。
     3. **價量 OI 四象限 × 多空人數比背離定性**：強制套用規格書「多空結構交叉研判矩陣」，對 BTC、ETH、SOL、ADA、DOGE 逐一結合 ΔPrice、ΔOI 與 OKX 24h 多空人數比變化（例如：價跌 OI 降但多空比上升＝散戶逆勢抄底、底部籌碼尚未出清；價跌 OI 升＋負費率＝空頭主動加倉但需防空頭回補急彈），給出明確多空結論。
     4. **可執行的情境劇本（Bull / Bear Trigger & Invalidation）**：最後 3 條交易與風控觀察重點不得空泛，必須給出具體的**多空確認觸發條件**（如資費轉負／關鍵清算帶／ETF 轉正）、**失效點**與**部位管理建議**。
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
top_news:
  - category: "crypto"
    title: "<近期幣圈重要新聞一句話標題>"
    impact: "偏多 | 偏空 | 中性偏震盪"
    source: "<來源名稱, YYYY-MM-DD>"
---

# 區塊鏈每日情報與多空結構簡報（YYYY-MM-DD）
...（接續規格書第 4 節完整內容：風險燈號、五大幣種多空儀表板與資費/CVD/基差深度歸因、機構與穩定幣動態、鏈上巨鯨與 DeFi、**近期幣圈重要新聞精選（近 24–72h）**＋資安解鎖催化、3 條具體交易與風控觀察重點）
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
