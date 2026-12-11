# AutoFetch-Mkt 免費市場數據自動化爬蟲

專為 **Muse / `ball` 定期自動排程** 設計的市場數據爬蟲系統，完整實作 [info.md](info.md) 中已測試通過的 14 個免費市場數據來源。

## 核心特性

- **全 23 個免 Key 實測通過來源預設啟用（另含 7 個預備／需免費 Key 來源可於 YAML 一鍵開啟，共 30 個來源）**：
  - **Crypto 快照與深度（`crypto_fast`）**：`binance_spot`、`coingecko`、`hyperliquid`、`okx`、`coinboss`、`bybit`、`kraken`、`deribit`（唯一免 Key 加密選擇權）、`coinpaprika`（預備：`coinbase`、`coinmarketcap`）
  - **DeFi、DEX 與鏈上（`defi_hourly` / `onchain_hourly`）**：`defillama`、`dexscreener`、`geckoterminal`、`mempool`（BTC 鏈上）、`blockscout`（多鏈 EVM）（預備：`etherscan`）
  - **台股每日行情與籌碼（`tw_daily`）**：`twse`、`finmind`
  - **總經、匯率、期貨持倉與美股衍生品（`macro_daily`）**：`frankfurter`、`worldbank`、`sec_edgar`、`cboe`、`cftc_cot`、`dukascopy`（外匯 `.bi5` tick 彙總）、`pipatlas`（經濟日曆僅供參考）（預備：`fred`、`finnhub`、`twelvedata`、`tiingo`）
- **完整防封與容錯策略**：
  - 預設 timeout 35 秒（≥ 30 秒），暫時性異常最多重試 2 次（間隔 6 秒）。
  - 遇到 `HTTP 429` 強制退避 60 秒再試 1 次，仍 429 則跳過。
  - 遇到 `HTTP 403 / 451`（地區或機器受限）立即跳過、不重複打擾。
  - 單一來源失敗獨立隔離，不影響其餘來源繼續執行。
- **大檔案瘦身與資料正規化**：
  - TWSE 自動依 `watchlist` 過濾，並將民國年（如 `1151210`）轉為西元 `2026-12-10`。
  - DefiLlama 改採輕量端點（`/v2/chains`、穩定幣前 N 大、單一協議 `/tvl/{slug}`），避開 9.8 MB `/protocols` 全表。
  - CBOE `_SPX.json`（13.8 MB）於程式內統計全鏈 Put/Call OI，並預設過濾近 45 天到期、價平 ±10% 合約。
  - Frankfurter 固定使用 `api.frankfurter.dev` 與 `base=EUR`，自動交叉換算 `USD_TWD`、`USD_JPY` 等匯率。
- **專為 `ball` 與 Gemini 排程打造的雙層輸出架構**：
  - **Raw Data 層（`output/raw/YYYY-MM-DD_HHMM/`）**：一來源一 JSON 檔（含 K 線、訂單簿、選擇權明細），絕不覆寫舊檔，專供日後 Python／量化回測分析。
  - **LLM 每日精簡層（`output/llm_daily/YYYY-MM-DD/` 與 `output/llm_daily/latest/`）**：自動將數 MB 原始資料瘦身壓縮 ~98.7% 為 ~40 KB 精簡檔，依領域拆分 `crypto_onchain_daily.json/.md`、`equities_tw_daily.json`、`macro_us_fx_daily.json` 與 `manifest.json`，支援跨日 24h OI/TVL/穩定幣變化自動計算與顯性缺口標記（搭配 [prompts/gemini_crypto_daily_prompt.md](prompts/gemini_crypto_daily_prompt.md) 直接供 Gemini 排程讀取）。
  - 自動清理超過 `retention_days`（預設 30 天）的歷史輸出。
  - 標準輸出（stdout）僅印出單行中文摘要，詳細執行紀錄寫入 `logs/YYYY-MM-DD_HHMM_run.log` 與 `logs/latest_summary.json`。

---

## 本機開發與測試（Windows / `uv`）

```powershell
# 1. 建立虛擬環境並安裝依賴（含測試工具）
uv sync --group dev

# 2. 複製環境變數範例並填入 SEC EDGAR 聯絡信箱（切勿提交 .env）
Copy-Item .env.example .env

# 3. 執行離線單元測試
uv run pytest -v

# 4. 檢查設定與預計執行的來源清單（不發送請求）
uv run python run_crawler.py --dry-run

# 5. 實際執行一次完整抓取
uv run python run_crawler.py
```

---

## Muse 部署與 `ball` 排程設定

### 1. 環境準備
將本專案放到 Muse 的持久化工作區（勿放 `/tmp`），然後安裝依賴：

```bash
pip install -r requirements.txt
cp .env.example .env
# 編輯 .env，將 SEC_EDGAR_USER_AGENT 改成你的真實聯絡信箱；若有 CoinGecko Demo Key / FinMind Token 也可一併填入
```

### 2. 常用執行指令範例（完整排程與 Gemini Prompt 見 [prompts/README.md](prompts/README.md)）

```bash
# 執行全部 25 個預設免 Key 來源（產出跨市場總覽與全領域 .md/.json）
python3 run_crawler.py

# 依四大儀表板領域分時排程（支援增量合併，不覆蓋其他領域）：
python3 run_crawler.py --group crypto_onchain  # 區塊鏈與衍生品（17 個來源，含 Farside ETF）
python3 run_crawler.py --group macro_us_fx     # 美股衍生品、總經與匯率（8 個來源）
python3 run_crawler.py --group equities_tw     # 台灣股市與三大法人（TWSE + FinMind）

# 僅補跑特定來源並檢視詳細日誌：
python3 run_crawler.py --sources binance_spot,okx,twse --verbose
```

### 3. 移交給 `ball` 的設定資訊模板

- **腳本路徑**：`<muse工作區>/AutoFetch-Mkt/run_crawler.py`
- **執行指令**：`python3 <muse工作區>/AutoFetch-Mkt/run_crawler.py`（或依分組排程）
- **本機輸出路徑**：`<muse工作區>/AutoFetch-Mkt/output/`（每次產出獨立時間資料夾與一來源一 JSON 檔）
- **摘要確認方式**：直接讀取指令 `stdout` 單行回報與 Exit Code（`0` 代表至少有來源成功，`1` 代表全面失敗或啟動錯誤），詳細狀態見 `logs/latest_summary.json`。
- **雲端空間與目標資料夾**：由你向 `ball` 指定（例如 Google Drive 對應資料夾）。

---

## 跨市場每日情報儀表板（`dashboard/` → GitHub Pages）

本專案內建獨立的唯讀型市場情報網站（與 `quant-agent-platform` 交易控制面完全實體隔離），採用 **Python 資料編譯管線 ＋ Vite / React / TypeScript / Tailwind / ECharts** 靜態架構，全站統一國際慣例「綠漲紅跌」，並加入 `noindex` 避免搜尋引擎收錄。

### 1. 本機同步排程檔案與即時預覽

```powershell
# 1. 將本機 output/llm_daily/ 與 output/briefs/ 編譯至輕量發布區 dashboard/public/data/
uv run python scripts/sync_dashboard_data.py

# 2. 安裝前端依賴並啟動本機預覽
Set-Location dashboard
npm install
npm run dev
```

### 2. 免開本機全自動每日更新（Google Drive → GitHub Actions → GitHub Pages）

[.github/workflows/deploy-dashboard.yml](.github/workflows/deploy-dashboard.yml) 已內建每日台北時間 **`08:40`** 與 **`16:40`** 定時排程（亦可手動一鍵觸發）：

1. 在 Google Cloud Console 建立一個僅用於讀取的 **Service Account**，下載其 JSON 金鑰（切勿提交至 Git）。
2. 在 Google Drive 將 `AI_Daily_Financial_Analysis` 資料夾以「檢視者（Viewer）」唯讀權限分享給該 Service Account 的 Email。
3. 前往本 GitHub Repo 的 **Settings → Secrets and variables → Actions**，新增 Secret：`GDRIVE_SERVICE_ACCOUNT_JSON`（貼上完整 JSON 內容）；並於 **Settings → Pages** 確認 Source 為 **GitHub Actions**。

設定完成後，每天 Muse 與 Gemini 排程寫入 Google Drive 後，GitHub Actions 即自動拉取最新精簡檔與簡報並重建部署至 `https://eddie841006.github.io/AutoFetch-Mkt/`。
