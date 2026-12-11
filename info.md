\# 免費市場數據爬蟲指南



整理日期：2026-12-11

測試腳本：`test\_free\_apis.py`

測試結果：`test\_results.json`、`test\_results\_retry.json`



> 本文件是給你自行開發爬蟲腳本用的對照表。以下標示「已測試通過」的，都是 2026-12-11 在這台機器上實際打過、回 200 的端點。標示「僅研究、未測試」的，是研究報告裡的來源，還沒實際跑過，開發前要先測。



\## 1. 流程總覽



```

你開發 Python 爬蟲腳本

&#x20; → 把腳本放到工作區（例如 workspace/free\_api\_test/ 或你指定的資料夾）

&#x20; → 告訴 ball：腳本路徑、多久跑一次、輸出到哪個雲端空間的哪個資料夾

&#x20; → ball 定期執行腳本

&#x20; → 腳本把原始數據寫成檔案，存到指定的雲端空間

&#x20; → ball 只回報簡短結果（成功／失敗數量、檔案路徑、時間、檔案大小）

&#x20; → 你自行讀取檔案做分析

```



\### ball 定期運行時「不會」做的事



\- 不分析數據內容

\- 不把數據檔案讀進對話裡

\- 不解讀行情、不做交易判斷

\- 不把大段原始 JSON 貼到對話裡



\### ball 定期運行時「會」做的事



\- 執行你給的腳本

\- 確認腳本有沒有跑完、exit code 是不是 0

\- 確認輸出檔案有沒有產生、檔案大小是否合理

\- 只回報簡短摘要，例如：`2026-12-12 08:00，14 個來源中 13 個成功，1 個失敗（Bybit 403），輸出檔已存到 XXX，大小 1.2 MB`



\## 2. 已測試通過的免費來源



測試時間點的 BTC 價格僅供證明端點有回應，不是即時價格：Binance 現貨 47,300.36、CoinGecko 47,329、OKX 永續 47,331.4。



| 來源 | 端點範例 | 取得方式 | 免費額度 | 能拿到的數據 | 測試結果 |

|---|---|---|---|---|---|

| Binance 現貨 | `https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT` | 免 Key | 現貨 6,000 weight/分鐘 | 現貨價、24h 價、訂單簿、K 線、成交 | 通過，200，約 1 秒 |

| CoinGecko | `https://api.coingecko.com/api/v3/simple/price?ids=bitcoin\&vs\_currencies=usd` | 免 Key / 註冊 Demo Key | 免 Key 約 5 次/分鐘；Demo Key 10,000 次/月、100 次/分鐘 | 22,000+ 幣種價格、市值、1 年歷史、DEX 數據 | 通過，200 |

| Hyperliquid | `POST https://api.hyperliquid.xyz/info`，body `{"type": "allMids"}` 或 `{"type": "metaAndAssetCtxs"}` | 免 Key | 1,200 weight/分鐘/IP | 永續資金費率、OI、訂單簿、K 線、任意錢包倉位 | 重試後通過，第一次 `metaAndAssetCtxs` 在 20 秒內逾時，`allMids` 重試成功 |

| OKX | `https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT-SWAP` | 免 Key | 約 20 次/2 秒 | 永續合約價、資金費率、K 線 | 通過，200 |

| DefiLlama | `https://api.llama.fi/protocols` | 免 Key | 無公開額度，31 個免費端點 | 協議 TVL、鏈、幣價、穩定幣、DEX 量 | 通過，200，但回傳 9.8 MB、9,222 筆，見注意事項 |

| TWSE 證交所 OpenAPI | `https://openapi.twse.com.tw/v1/exchangeReport/STOCK\_DAY\_ALL` | 免 Key | 無公開額度，143 個端點 | 台股全市場當日 OHLC、本益比、股價淨值比、殖利率、月營收、財報 | 通過，200，1,399 筆，當日日期為民國 1151210 |

| FinMind | `https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockPrice\&data\_id=2330\&start\_date=2026-12-08\&end\_date=2026-12-11` | 免 Key 300 次/小時；註冊免費 token 600 次/小時 | 300 次/小時（無 token） | 台股日價、PER/PBR、財報、月營收、籌碼、期貨選擇權日資料 | 通過，200，2330 有資料 |

| SEC EDGAR | `https://www.sec.gov/files/company\_tickers.json` | 免 Key | 10 次/秒 | 美股公司 CIK 對照、財報、XBRL 基本面 | 通過，200，必須帶描述性 User-Agent |

| CoinBoss | `https://www.coinboss.com/api/sd/oi?coin=BTC` | 免 Key | 無公開額度，299 個端點 | 29 間交易所 OI、資金費率、清算、多空比、訂單簿、ETF 資金流 | 通過，200，BTC 總 OI 約 320 億美元、22 間交易所 |

| DexScreener | `https://api.dexscreener.com/latest/dex/search?q=SOL` | 免 Key | 300 次/分鐘（pairs 端點） | DEX 新幣對、價格、流動性、交易量、市值 | 通過，200 |

| GeckoTerminal | `https://api.geckoterminal.com/api/v2/networks` | 免 Key | 30 次/分鐘 | 224 條鏈、約 2,000 間 DEX、池子價格、流動性、OHLCV | 通過，200 |

| World Bank | `https://api.worldbank.org/v2/country/USA/indicator/NY.GDP.MKTP.CD?format=json\&per\_page=2` | 免 Key | 無公開硬性額度 | 16,000 個指標 × 約 200 國，年頻率總經數據 | 通過，200 |

| Frankfurter | `https://api.frankfurter.dev/v1/latest?base=EUR\&symbols=USD,TWD` | 免 Key | 無公開額度 | 每日匯率（ECB 定價），歷史回溯到 1948 年 | 歐元基準通過，200；美元基準 404，見注意事項 |

| CBOE 選擇權鏈 | `https://cdn.cboe.com/api/global/delayed\_quotes/options/\_SPX.json` | 免 Key | 無公開額度，延遲約 15 分鐘 | 美股全選擇權鏈、買賣價、IV、OI、五檔希臘值 | 用瀏覽器 UA 通過，200，但檔案 13.8 MB，見注意事項 |



\## 3. 測試失敗／受限的來源



| 來源 | 測試結果 | 建議替代 |

|---|---|---|

| Binance 期貨 `fapi.binance.com/fapi/v1/premiumIndex` | 451，在這台機器上被擋 | 改用 OKX 永續、Hyperliquid，或 Binance 現貨 `data-api.binance.vision` |

| Bybit `api.bybit.com/v5/market/tickers` | 403，在這台機器上被擋 | 改用 OKX、CoinGecko、CoinBoss 做跨交易所彙總 |

| Frankfurter 舊網址 `api.frankfurter.app` | 404，已停用 | 改用 `api.frankfurter.dev`，基準貨幣用 EUR |

| Frankfurter 以 USD 為基準 | 404 | 基準用 EUR，再自行換算成 TWD |



\## 4. 僅研究、未測試的來源



以下來自 2026-12-11 的研究報告，還沒實際跑過，開發前請先單獨測試：



\- Bybit、Coinbase、Kraken、Deribit 公開 API（免 Key，Deribit 是唯一免 Key 的加密選擇權來源）

\- CoinMarketCap Basic（註冊免費，15,000 credits/月，但免費版無 OHLCV）

\- CoinPaprika（免 Key，20,000 次/月）

\- Marketlight（免 Key，120 次/分鐘，OI／資金費率／清算）

\- FRED（註冊免費 Key，120 次/分鐘，80 萬+ 總經序列）

\- Finnhub（註冊免費，60 次/分鐘，即時美股報價；歷史 K 線是付費）

\- Twelve Data（註冊免費，800 次/天）

\- Tiingo（註冊免費，1,000 次/天，30 年以上美股日線）

\- Etherscan V2（註冊免費 Key；注意 BNB、Base、OP、Avalanche 現在是付費）

\- mempool.space（比特幣，免 Key）、Blockscout（多鏈 EVM，免 Key）

\- CFTC COT（免 Key，1986 年至今期貨持倉）

\- Dukascopy（免 Key下載，外匯 tick 歷史）

\- PipAtlas 經濟日曆（免 Key，僅供參考，不要接自動交易訊號）



不建議當主力輪詢來源：Stooq（2026 年已加 JS 驗證，自動化會失敗）、Yahoo／yfinance（非官方，常 429，CSV 下載已改付費）、Alpha Vantage 免費版（25 次/天）、EODHD 免費版（20 次/天）、Marketstack 免費版（100 次/月）、Dune／Moralis（無常駐免費 API）、CandleFeed（2026-12-31 關閉）。



\## 5. 定期運行需要注意的項目



\### 5.1 腳本本身



\- 腳本放在工作區裡，不要放在 `/tmp`，重開機會不見。

\- 只用標準函式庫或你確認已安裝的套件，定期排程不會每次都幫你裝套件。

\- 不要把 API Key、密碼、token 寫死在腳本裡或貼在對話裡，改用環境變數或安全儲存，ball 會協助你用安全方式存。

\- 腳本要能「單獨跑完就結束」，不要常駐、不要等使用者輸入。

\- 每個來源獨立 try／except，一個來源失敗不要讓整個腳本中斷，失敗的那個記到 log 裡繼續跑下一個。

\- 每次執行都要寫 log，至少記：開始時間、每個來源成功／失敗、HTTP 狀態、耗時、輸出檔案路徑。



\### 5.2 逾時與重試



\- 預設 timeout 至少設 30 秒。Hyperliquid 第一次在 20 秒逾時，重試後成功。

\- 失敗重試最多 2 次，兩次間隔 5–10 秒，不要無限重試。

\- 遇到 429（太多請求）要退避，不要立刻重打，隔 60 秒再試一次，還是 429 就記失敗、跳過。

\- 遇到 451／403（地區或機器被擋）不要一直重試，記失敗就好，改用替代來源。



\### 5.3 頻率與限額



\- 先從低頻率開始，例如每小時或每天一次，確認穩定再調高。

\- CoinGecko 免 Key 只有約 5 次/分鐘，短時間內不要連打。

\- FinMind 免 Key 300 次/小時，註冊免費 token 是 600 次/小時。

\- Binance 現貨 6,000 weight/分鐘，但單次 `depth limit=5000` 會很重，優先用 `limit=100`。

\- SEC EDGAR 10 次/秒，不要超過。

\- 大檔案來源（DefiLlama、TWSE 全表、CBOE）不要每分鐘抓，改成每天或每小時一次。



\### 5.4 大檔案與效能



\- DefiLlama `/protocols` 一次回 9.8 MB，定期跑請改用較輕的端點，例如 `/api/v2/chains`、單一協議、或只抓你要的欄位。

\- CBOE `\_SPX.json` 一次回 13.8 MB，定期跑請降低頻率，或只在開盤後抓一次，不要每分鐘抓。

\- TWSE `STOCK\_DAY\_ALL` 一次回整張表 1,399 筆，要在程式內用股票代碼過濾，不要把整張表每次都寫兩份。

\- 輸出檔案建議用 JSON，不要把整包原始回應不經篩選就存兩次。



\### 5.5 User-Agent 與標頭



\- SEC EDGAR 必須帶描述性 User-Agent，含名稱和聯絡信箱，不然會 403 並封 IP 約 10 分鐘。

\- CBOE 必須用瀏覽器形式的 User-Agent 加 `Referer: https://www.cboe.com/`，一般 Python UA 會被 403。

\- TWSE MIS 即時報價端點需要非空 User-Agent，約 3 次/5 秒，太快有被封風險。

\- 其他來源也建議帶一個固定 User-Agent，例如 `ball-crawler/1.0`，不要用預設的 `python-requests`。



\### 5.6 日期與時區



\- 輸出檔案裡同時記 UTC 時間和台北時間（Asia/Taipei）。

\- TWSE 日期是民國年，例如 `1151210` 是 2026-12-10，民國年加 1911 才是西元年，存檔前要轉成 `2026-12-10`。

\- Frankfurter 是 ECB 每日定價，約台北時間晚上才更新，當天早上抓會拿到前一天的。

\- 經濟日曆、財報這類低頻數據用每天或每週跑就好，不要用分鐘級頻率。



\### 5.7 輸出檔案與雲端空間



\- 輸出格式建議：一個來源一個 JSON 檔，或全部合併成一個 JSON，不要混用多種格式。

\- 檔名建議帶日期時間，例如 `2026-12-11\_0800\_binance\_spot.json`、`2026-12-11\_0800\_twse.json`，不要每次都覆寫同一個檔名。

\- 每次執行產生新檔，舊檔保留，方便你回頭對照。保留天數由你決定，建議先保留 30 天。

\- 檔案裡至少包含：`run\_at\_utc`、`run\_at\_taipei`、`source`、`endpoint`、`status`、`records`、`data`。

\- 雲端空間與資料夾目前還沒指定，格式如下，你填好再交給 ball：

&#x20; - 雲端空間：＿＿＿＿＿＿（例如 Google Drive）

&#x20; - 資料夾路徑：＿＿＿＿＿＿（例如 `/市場數據/每日/`）

&#x20; - 執行頻率：＿＿＿＿＿＿（例如每天 08:00）

\- 上傳失敗時不要把檔案刪掉，先留在工作區，等下次執行再重試上傳，並在摘要裡註明。



\### 5.8 金鑰與付費來源



\- 免 Key 的來源優先，註冊免費 Key 的來源（CoinGecko Demo、FRED、FinMind、Finnhub）要先確認免費額度夠用再排程。

\- 付費來源（Unusual Whales、CoinGlass、Velo、Laevitas、Kingfisher、Trading Economics、Barchart）目前不列入定期排程，付費前要先到官網再確認一次價格。

\- 任何需要登入 cookie 的非官方端點（例如 Nasdaq screener、TradingView scanner）都只能當備援，不要當主力，隨時可能改版或被擋。



\### 5.9 定期排程的回報方式



\- 每次跑完，ball 只會給你一行簡短摘要，不會把檔案內容貼出來。

\- 摘要範例：`2026-12-12 08:00 已跑完，14 個來源中 13 個成功，1 個失敗（Bybit 403），輸出檔在 Google Drive /市場數據/每日/，共 14 個檔，約 2.1 MB。`

\- 如果全部失敗或腳本本身出錯，ball 會直接告訴你錯誤訊息和最後一次成功的時間，不會默默跳過。



\## 6. 待你確認的事項



\- \[ ] 腳本路徑：你開發完成後，把檔案傳給 ball 或告訴 ball 路徑

\- \[ ] 雲端空間：Google Drive 或其他，請指定服務和資料夾

\- \[ ] 執行頻率：每小時、每天早上，或其他時間

\- \[ ] 保留天數：輸出檔案要保留多久

\- \[ ] 第一次要跑哪幾個來源：建議先從已測試通過的 Binance 現貨、CoinGecko、TWSE、FinMind、Hyperliquid、OKX 開始



