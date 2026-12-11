"""所有市場數據來源註冊表（14 個既有已通過來源 + 16 個第四節擴充來源，共 30 個）。"""

from __future__ import annotations

from autofetch_mkt.sources.base import BaseSource
from autofetch_mkt.sources.binance_spot import BinanceSpotSource
from autofetch_mkt.sources.blockscout import BlockscoutSource
from autofetch_mkt.sources.bybit import BybitSource
from autofetch_mkt.sources.cboe import CboeSource
from autofetch_mkt.sources.cftc_cot import CftcCotSource
from autofetch_mkt.sources.coinbase import CoinbaseSource
from autofetch_mkt.sources.coinboss import CoinBossSource
from autofetch_mkt.sources.coingecko import CoinGeckoSource
from autofetch_mkt.sources.coinmarketcap import CoinMarketCapSource
from autofetch_mkt.sources.coinpaprika import CoinPaprikaSource
from autofetch_mkt.sources.defillama import DefiLlamaSource
from autofetch_mkt.sources.deribit import DeribitSource
from autofetch_mkt.sources.dexscreener import DexScreenerSource
from autofetch_mkt.sources.dukascopy import DukascopySource
from autofetch_mkt.sources.etherscan import EtherscanV2Source
from autofetch_mkt.sources.farside_etf import FarsideEtfSource
from autofetch_mkt.sources.fear_greed import FearGreedSource
from autofetch_mkt.sources.finmind import FinMindSource
from autofetch_mkt.sources.finnhub import FinnhubSource
from autofetch_mkt.sources.frankfurter import FrankfurterSource
from autofetch_mkt.sources.fred import FredSource
from autofetch_mkt.sources.geckoterminal import GeckoTerminalSource
from autofetch_mkt.sources.hyperliquid import HyperliquidSource
from autofetch_mkt.sources.kraken import KrakenSource
from autofetch_mkt.sources.mempool import MempoolSpaceSource
from autofetch_mkt.sources.okx import OkxSource
from autofetch_mkt.sources.pipatlas import PipAtlasSource
from autofetch_mkt.sources.sec_edgar import SecEdgarSource
from autofetch_mkt.sources.tiingo import TiingoSource
from autofetch_mkt.sources.twelvedata import TwelveDataSource
from autofetch_mkt.sources.twse import TwseSource
from autofetch_mkt.sources.worldbank import WorldBankSource

SOURCE_REGISTRY: dict[str, type[BaseSource]] = {
    # 第 2 節：原已測試通過的 14 個免 Key 來源
    "binance_spot": BinanceSpotSource,
    "coingecko": CoinGeckoSource,
    "hyperliquid": HyperliquidSource,
    "okx": OkxSource,
    "coinboss": CoinBossSource,
    "defillama": DefiLlamaSource,
    "dexscreener": DexScreenerSource,
    "geckoterminal": GeckoTerminalSource,
    "twse": TwseSource,
    "finmind": FinMindSource,
    "frankfurter": FrankfurterSource,
    "worldbank": WorldBankSource,
    "sec_edgar": SecEdgarSource,
    "cboe": CboeSource,
    # 第 4 節：實測通過的 9 個免 Key 來源 + Coinbase（預備）
    "bybit": BybitSource,
    "kraken": KrakenSource,
    "deribit": DeribitSource,
    "coinpaprika": CoinPaprikaSource,
    "mempool": MempoolSpaceSource,
    "blockscout": BlockscoutSource,
    "cftc_cot": CftcCotSource,
    "dukascopy": DukascopySource,
    "pipatlas": PipAtlasSource,
    "fear_greed": FearGreedSource,
    "farside_etf": FarsideEtfSource,
    "coinbase": CoinbaseSource,
    # 第 4 節：需註冊免費 Key 的 6 個來源（填入環境變數後即可於 YAML 開啟）
    "fred": FredSource,
    "coinmarketcap": CoinMarketCapSource,
    "finnhub": FinnhubSource,
    "twelvedata": TwelveDataSource,
    "tiingo": TiingoSource,
    "etherscan": EtherscanV2Source,
}

__all__ = ["BaseSource", "SOURCE_REGISTRY"]
