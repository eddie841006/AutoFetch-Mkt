# Gemini 每日排程 Prompt：美股衍生品、總經與匯率（`domain: macro_us_fx`）

- **對應 Muse 爬蟲指令**：`python3 run_crawler.py --group macro_us_fx`（涵蓋 `cboe`、`sec_edgar`、`frankfurter`、`worldbank`、`cftc_cot`、`dukascopy`、`pipatlas`、`farside_etf`）
- **建議排程時間**：週二～週六 07:00（台北時間，美股收盤與 Muse 06:30 爬取完成後）

---

## 可直接貼入 Gemini 排程的 Prompt 本文

```text
我的目標是結合「Muse 自動爬取的美股衍生品、總經與匯率精簡數據卡」與「定向網頁搜尋補強」，產出今日的《美股衍生品、總經與匯率每日簡報》，並直接輸出標準「YAML Frontmatter + Markdown」格式供後續儀表板整合顯示。

請嚴格依序執行以下步驟：

1. 【優先讀取 Muse 精簡數據層（嚴禁讀取 raw/ 大檔）】
   前往 Google 雲端硬碟中 Muse 同步的每日精簡數據資料夾（`<請填入你的雲端路徑，例如：AI_Daily_Intel/market_data/llm_daily/latest/>`）：
   - 先讀取 `manifest.json` 確認 `generated_at_taipei` 與 `cboe`、`sec_edgar`、`frankfurter`、`cftc_cot`、`pipatlas`、`farside_etf` 的來源狀態。
   - 主讀 `macro_us_fx_daily.md`（約 2 KB）與 `macro_us_fx_daily.json`（核對完整 CBOE SPX 全鏈 Call/Put OI、IV30、CFTC COT 歷史對照、SEC 7 家追蹤龍頭最新申報、ECB 匯率交叉換算與未來 48h 全球高／中衝擊總經日曆）。
   - **數據錨定原則**：凡是 Muse 精簡檔已提供且非 null 的量化數據（CBOE `_SPX` 現價／IV30／Put-Call OI 比、ECB 匯率與 USD/JPY、USD/CNY、CFTC COT 投機淨部位、SEC 最新申報表單與日期、PipAtlas 未來 48h 總經事件），一律直接採用並標註 `[Muse/<來源>, YYYY-MM-DD HH:MM]`。

2. 【針對缺口執行定向網頁搜尋（過去 24 小時為主）】
   優先查證 Reuters、Bloomberg、CNBC、WSJ、Federal Reserve、CME FedWatch 等權威來源，補齊以下項目：
   - **美股大盤與類股**：S&P 500、Nasdaq 100、道瓊、羅素 2000、費城半導體（SOX）最新交易日收盤點位與漲跌幅，以及領漲／領跌板塊與七巨頭（AAPL、NVDA、MSFT、AMZN、GOOGL、META、TSM）重大新聞或財報催化。
   - **利率與匯率核心**：美國 2 年期／10 年期公債殖利率（US2Y / US10Y）最新變動、美元指數（DXY）、VIX 指數與 CME FedWatch 最新降息機率變化。
   - **總經與央行動態**：過去 24 小時最新公布的美國／歐元區／日本關鍵總經數據（CPI、PCE、非農、初領失業金、ISM 等）實際值 vs 預期值，以及 Fed / ECB / BOJ 官員最新鷹鴿表態。
   - **近期美股與全球總經重要新聞整理（近 24–72 小時，精選 5–8 則）**：由於 Muse 不爬新聞，請將過去 24–72 小時真正影響市場定價的重要新聞分為「美股與科技龍頭」與「總經、央行與地緣政治（含關稅、原油、債市）」兩組精選整理，每則須含「事件摘要 → 對美股／利率／匯率的實質影響 → `[來源, 日期, 連結]`」。

3. 【交叉研判與防幻覺鐵則】
   - 結合 **CBOE SPX 選擇權情緒（IV30 + Put/Call OI 比）** × **CFTC COT 投機淨部位（S&P 500、黃金、原油、BTC 期貨）** × **美債殖利率與匯率（USD/JPY 套息交易風險）** 進行宏觀多空結構定性。
   - 嚴格遵守防幻覺鐵則：所有數字皆標註來源與時間；美股週末或國定假日休市誠實標註 `[美股休市 / 尚未更新]`，查無即時公開數據標註 `[查無最新公開數據]`，嚴禁編造。

4. 【儀表板標準 YAML Frontmatter + Markdown 輸出規範】
   直接輸出純 Markdown 內容（不要在最外層多包閒聊），總長約 1,400–1,800 字，使用繁體中文（臺灣用語）：

---
report_type: "daily_brief"
domain: "macro_us_fx"
title: "美股衍生品、總經與匯率每日簡報"
date: "YYYY-MM-DD"
generated_at_taipei: "YYYY-MM-DDTHH:MM:00+08:00"
muse_data_timestamp: "<填入 manifest.json 的 generated_at_taipei>"
risk_level: "red | yellow | green"
risk_label: "🔴 紅燈（緊縮／波動警報） | 🟡 黃燈（數據觀望／分化） | 🟢 綠燈（風險偏好擴張）"
watchlist: ["_SPX", "AAPL", "NVDA", "MSFT", "AMZN", "GOOGL", "META", "TSM"]
key_metrics:
  spx_price: <數字或null>
  spx_iv30: <數字或null>
  spx_put_call_oi_ratio: <數字或null>
  us10y_yield_pct: <數字或null>
  dxy_index: <數字或null>
  usd_jpy: <數字或null>
  usd_cny: <數字或null>
takeaways:
  - "<美股／總經交易與風控重點 1>"
  - "<美股／總經交易與風控重點 2>"
  - "<美股／總經交易與風控重點 3>"
top_news:
  - category: "us_stocks | macro"
    title: "<近期美股或總經重要新聞一句話標題>"
    impact: "偏多 | 偏空 | 中性偏震盪"
    source: "<來源名稱, YYYY-MM-DD>"
---

# 美股衍生品、總經與匯率每日簡報（YYYY-MM-DD）

## 一、今日宏觀風險燈號與核心定調
## 二、美股指數、債市與 CBOE 選擇權結構
（含大盤收盤、US2Y/US10Y、DXY、VIX，以及 Muse CBOE `_SPX` IV30 與 Put/Call OI 結構解讀）
## 三、外匯市場與 CFTC COT 機構期貨部位
（含 Muse ECB 匯率與 USD/JPY、USD/CNY 交叉換算，以及 CFTC COT S&P500／黃金／原油／BTC 淨投機部位判讀）
## 四、近期美股與全球總經重要新聞精選（近 24–72 小時）
（分「美股／科技龍頭與 SEC 申報催化」與「全球經濟、央行與地緣政治」兩組精選 5–8 則，每則附影響判讀與來源連結）
## 五、未來 48 小時全球關鍵總經行事曆與央行風向
（結合 Muse PipAtlas 日曆與 Fed/ECB/BOJ 官員最新表態）
## 六、今日交易與風控觀察重點（3 條）
```
