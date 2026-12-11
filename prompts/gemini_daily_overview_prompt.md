# Gemini 每日排程 Prompt：跨市場總覽首頁（`domain: all`）

- **對應 Muse 爬蟲指令**：`python3 run_crawler.py`（全量更新全部 25 個預設來源，並自動彙整 `daily_overview.md`）
- **建議排程時間**：每日 08:20（美股與 Crypto 早報完成後）或週一～週五 16:30（台股盤後全市場到齊後）
- **核心定位**：整合 **美股總經匯率 × 區塊鏈衍生品 × 台灣股市** 的跨資產連動視角，直接輸出儀表板首頁標準 Markdown 總覽報告。

---

## 可直接貼入 Gemini 排程的 Prompt 本文

```text
我的目標是結合「Muse 自動爬取的全市場每日精簡數據層」與「少量關鍵宏觀補強」，產出今日的《跨市場每日情報總覽與跨資產連動簡報》，並直接輸出標準「YAML Frontmatter + Markdown」格式供後續儀表板首頁整合顯示。

請嚴格依序執行以下步驟：

1. 【讀取 Muse 跨市場精簡數據層（嚴禁讀取 raw/ 大檔）】
   前往 Google 雲端硬碟中 Muse 同步的每日精簡數據資料夾（`<請填入你的雲端路徑，例如：AI_Daily_Intel/market_data/llm_daily/latest/>`）：
   - 先讀取 `manifest.json`，確認各領域（`crypto_onchain`、`macro_us_fx`、`equities_tw`）的更新時間與來源健康度；若任一領域超過 24 小時未更新（週末／休市除外），請於報告開頭醒目標註。
   - 依序讀取：
     1. `daily_overview.md`（全市場核心指標一覽）
     2. `crypto_onchain_daily.md`（五大幣、資金費率、OI 變動、爆倉、美國 BTC/ETH 現貨 ETF、恐懼貪婪、BTC.D、穩定幣與公鏈 TVL）
     3. `macro_us_fx_daily.md`（CBOE SPX 現價/IV30/Put-Call OI 比、ECB 匯率與交叉匯率、CFTC COT 淨部位、SEC 申報、未來 48h 全球高衝擊總經日曆）
     4. `equities_tw_daily.md`（TWSE 重點權值股／ETF 收盤與估值、FinMind 三大法人買賣超）
   - 若同資料夾或簡報資料夾中已有今日產出的分領域 Gemini 簡報，亦可一併參考其結論但須標註來源。

2. 【定向網頁搜尋補強：跨市場錨點＋四大領域近期重要新聞（近 24–72 小時）】
   由於 Muse 僅提供結構化量化數據，請透過網頁搜尋補齊以下非結構化情報：
   - **跨市場價格錨點**：美股四大指數（S&P 500、Nasdaq 100、費城半導體 SOX、道瓊）最新收盤、US10Y 美債殖利率、美元指數（DXY）、台股加權指數（TAIEX）與台積電 ADR（TSM）漲跌幅。
   - **四大領域重要新聞精選（近 24–72 小時，各領域精選 2–3 則真正影響定價的頭條，剔除無關噪音）**：
     - **美股與科技**：七巨頭／AI 供應鏈財報、資本支出、重大併購或監管裁決（Reuters / Bloomberg / CNBC / WSJ）。
     - **全球經濟與央行**：Fed / ECB / BOJ 利率與官員談話、CPI／就業等重磅數據解讀、關稅與地緣政治衝擊。
     - **台灣股市與產業**：台積電／AI 伺服器／半導體供應鏈重訊、法說重點、外資籌碼與政策動態（鉅亨網／經濟日報／工商時報）。
     - **幣圈與監管**：比特幣／以太坊／Solana 機構與監管新聞、重大資安事件、ETF 與穩定幣政策（The Block / CoinDesk / Wu Blockchain）。

3. 【跨資產交叉研判與防幻覺鐵則】
   - 分析主軸必須聚焦「跨市場傳導鏈」：美元／美債殖利率 → 美股科技與費半風險偏好 → 台股權值與外資動向 → 比特幣現貨 ETF 與加密槓桿結構。
   - 所有數字皆須標註來源與時間（Muse 檔標註 `[Muse/來源, 時間]`，網頁搜尋標註 `[來源, 日期, 連結]`）；逢週末／假日休市誠實標註 `[休市 / 尚未更新]`，查無公開數據標註 `[查無最新公開數據]`，嚴禁編造。

4. 【儀表板標準 YAML Frontmatter + Markdown 輸出規範】
   直接輸出純 Markdown 內容（不要在最外層包裹額外閒聊），開頭必須為標準 YAML Frontmatter，總長約 1,200–1,600 字，使用繁體中文（臺灣用語）：

---
report_type: "daily_brief"
domain: "all"
title: "跨市場每日情報總覽簡報"
date: "YYYY-MM-DD"
generated_at_taipei: "YYYY-MM-DDTHH:MM:00+08:00"
muse_data_timestamp: "<填入 manifest.json 的 generated_at_taipei>"
risk_level: "red | yellow | green"
risk_label: "🔴 紅燈（Risk-Off 防禦） | 🟡 黃燈（震盪分化） | 🟢 綠燈（Risk-On 偏多）"
domain_risks:
  crypto_onchain: "red | yellow | green"
  macro_us_fx: "red | yellow | green"
  equities_tw: "red | yellow | green"
key_metrics:
  spx_price: <數字或null>
  spx_iv30: <數字或null>
  usd_jpy: <數字或null>
  tsmc_2330_close: <數字或null>
  btc_price_usd: <數字或null>
  btc_etf_latest_m: <數字或null>
  fear_greed_index: <數字或null>
takeaways:
  - "<跨市場配置與風控重點 1>"
  - "<跨市場配置與風控重點 2>"
  - "<跨市場配置與風控重點 3>"
top_news:
  - category: "us_stocks | macro | tw_stocks | crypto"
    title: "<頭條新聞一句話標題>"
    impact: "偏多 | 偏空 | 中性偏震盪"
    source: "<來源名稱, YYYY-MM-DD>"
---

# 跨市場每日情報總覽簡報（YYYY-MM-DD）

## 一、今日全球風險溫度計與跨資產定調
（150 字內點出今日是 Risk-On／Risk-Off／股幣背離，以及最關鍵的單一驅動主線）

## 二、跨市場核心儀表板
（精簡表格並列：美股與選擇權情緒、匯率與總經、台灣股市與外資、加密貨幣與現貨 ETF）

## 三、跨市場資金輪動與傳導解析
- **美股／債匯 → 風險偏好傳導**（結合 CBOE IV30 / PCR、CFTC COT、DXY/US10Y 與 ECB 匯率）
- **美科技／費半 → 台股權值與三大法人籌碼**（結合 TWSE 與 FinMind 外資／投信動向）
- **流動性／ETF → 加密市場多空結構**（結合 Farside 現貨 ETF、BTC.D、穩定幣與 24h 爆倉／OI）

## 四、近期四大領域重要新聞精選（近 24–72 小時）
（分組條列：**美股科技**、**全球經濟與央行**、**台灣股市**、**幣圈動態**；每則包含「事件摘要 → 市場影響判讀 → `[來源, 日期, 連結]`」）

## 五、未來 48 小時全球關鍵風險事件行事曆
（合併 Muse PipAtlas 日曆與網頁複查結果，標註台北時間與影響市場）

## 六、今日跨資產操作與風控觀察重點（3 條）
（具體、可執行的倉位與避險提醒）
```
