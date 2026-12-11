# Gemini 每日排程 Prompt：台灣股市與三大法人（`domain: equities_tw`）

- **對應 Muse 爬蟲指令**：`python3 run_crawler.py --group equities_tw`（涵蓋 `twse` `STOCK_DAY_ALL` + `BWIBBU_ALL` 與 `finmind` 日線＋三大法人籌碼）
- **建議排程時間**：週一～週五 16:00（台北時間，證交所與三大法人盤後資料完整更新且 Muse 15:30 爬取完成後）

---

## 可直接貼入 Gemini 排程的 Prompt 本文

```text
我的目標是結合「Muse 自動爬取的台股每日重點標的與籌碼數據卡」與「定向網頁搜尋補強」，產出今日的《台灣股市與三大法人每日盤後簡報》，並直接輸出標準「YAML Frontmatter + Markdown」格式供後續儀表板整合顯示。

請嚴格依序執行以下步驟：

1. 【優先讀取 Muse 精簡數據層（嚴禁讀取 raw/ 大檔）】
   前往 Google 雲端硬碟中 Muse 同步的每日精簡數據資料夾（`<請填入你的雲端路徑，例如：AI_Daily_Intel/market_data/llm_daily/latest/>`）：
   - 先讀取 `manifest.json` 確認 `generated_at_taipei` 與 `twse`、`finmind` 的來源狀態。
   - 主讀 `equities_tw_daily.md`（約 2 KB）與 `equities_tw_daily.json`（核對 TWSE 9 檔追蹤標的 `2330, 2317, 2454, 2308, 2881, 2882, 0050, 0056, 00878` 收盤、漲跌、成交張數、PE/PB/殖利率，以及 FinMind 外資、投信、自營商最新買賣超張數）。
   - 選讀同目錄下的 `macro_us_fx_daily.md`（參考隔夜美股 SPX 選擇權情緒與匯率背景）。
   - **數據錨定原則**：凡是 Muse 精簡檔已提供且非 null 的個股收盤價、估值與三大法人買賣超張數，一律直接採用並標註 `[Muse/TWSE, 交易日]` 或 `[Muse/FinMind, 交易日]`。

2. 【針對缺口執行定向網頁搜尋（當日盤後為主）】
   優先查證證交所（TWSE）、櫃買中心（TPEx）、鉅亨網、經濟日報、工商時報等來源，補齊以下項目：
   - **大盤與期貨籌碼**：加權指數（TAIEX）收盤點位、漲跌點與漲跌幅、成交金額（億元）、櫃買指數（OTC）表現、全市場三大法人（外資、投信、自營商）合計買賣超金額，以及外資台指期未平倉淨空／多單口數。
   - **外圍與匯率連動**：隔夜台積電 ADR（TSM）與費城半導體（SOX）收盤漲跌幅、美元兌新台幣（USD/TWD）匯率走勢。
   - **近期台股與產業鏈重要新聞整理（近 24–72 小時，精選 5–8 則）**：由於 Muse 不爬新聞，請精選整理盤面強弱勢主流族群（AI 伺服器、半導體先進封裝、金融、高股息 ETF 等）、追蹤清單權值股（2330 台積電、2317 鴻海、2454 聯發科、2308 台達電、2881/2882 金控）重大訊息／月營收／法說會／外資評等調整，以及影響台股的台灣總經政策新聞；每則須附「事件摘要 → 對台股族群／個股影響判讀 → `[來源, 日期, 連結]`」。

3. 【籌碼交叉研判與防幻覺鐵則】
   - 強制進行「**現貨價量 × 外資／投信土洋對作 × 估值位階（PE/PB/殖利率）**」交叉研判，特別點出外資與投信同步買超／賣超或顯著土洋對作的標的（例如 0050／2330／2454）。
   - 嚴格遵守防幻覺鐵則：所有數字皆須標註來源與交易日；若遇台股週末或國定假日休市，誠實標註 `[台股休市 / 沿用最近交易日 YYYY-MM-DD 資料]`，查無數據標註 `[查無最新公開數據]`，嚴禁編造。

4. 【儀表板標準 YAML Frontmatter + Markdown 輸出規範】
   直接輸出純 Markdown 內容（不要在最外層多包閒聊），總長約 1,400–1,800 字，使用繁體中文（臺灣用語）：

---
report_type: "daily_brief"
domain: "equities_tw"
title: "台灣股市與三大法人每日盤後簡報"
date: "YYYY-MM-DD"
twse_market_date: "<填入 equites_tw_daily.md 的 twse_market_date>"
generated_at_taipei: "YYYY-MM-DDTHH:MM:00+08:00"
muse_data_timestamp: "<填入 manifest.json 的 generated_at_taipei>"
risk_level: "red | yellow | green"
risk_label: "🔴 紅燈（外資提款／破線防禦） | 🟡 黃燈（土洋對作／區間震盪） | 🟢 綠燈（土洋合買／多頭架構）"
watchlist: ["2330", "2317", "2454", "2308", "2881", "2882", "0050", "0056", "00878"]
key_metrics:
  taiex_close: <數字或null>
  taiex_change_pct: <數字或null>
  taiex_volume_twd_bn: <數字或null>
  foreign_net_twd_bn: <數字或null>
  tsmc_2330_close: <數字或null>
  usd_twd: <數字或null>
takeaways:
  - "<台股盤後交易與風控重點 1>"
  - "<台股盤後交易與風控重點 2>"
  - "<台股盤後交易與風控重點 3>"
top_news:
  - category: "tw_stocks"
    title: "<近期台股重要新聞一句話標題>"
    impact: "偏多 | 偏空 | 中性偏震盪"
    source: "<來源名稱, YYYY-MM-DD>"
---

# 台灣股市與三大法人每日盤後簡報（YYYY-MM-DD）

## 一、今日台股風險燈號與盤面定調
## 二、大盤量價、三大法人與期貨籌碼總覽
（加權／櫃買收盤、成交值、全市場外資／投信／自營商買賣超、外資台指期淨部位與新台幣匯率）
## 三、追蹤權值股與 ETF 估值籌碼儀表板
（整合 Muse TWSE 9 檔收盤／漲跌／PE／PB／殖利率與 FinMind 三大法人買賣超張數，標示土洋動向）
## 四、近期台股與產業鏈重要新聞精選（近 24–72 小時）
（精選 5–8 則涵蓋 AI／半導體供應鏈、金融／高股息、重點權值股法說／營收／外資評等與台灣總經新聞，每則附影響判讀與來源連結）
## 五、隔夜美股與次日開盤風控觀察重點（3 條）
```
