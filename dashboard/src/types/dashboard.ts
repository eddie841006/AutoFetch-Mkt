export type RiskLevel = "red" | "yellow" | "green" | "unknown" | string;
export type DomainTab = "all" | "crypto_onchain" | "macro_us_fx" | "equities_tw";
export type NavTab = DomainTab | "ideas";
export type IdeaCategory = "airdrop" | "bounty" | "arbitrage" | "other";

export interface IdeaSourceLink {
  label: string;
  url: string;
}

export interface MoneyIdeaItem {
  id: string;
  date: string;
  source_file: string;
  index_in_day: number;
  title: string;
  category: IdeaCategory;
  category_label: string;
  category_raw: string;
  difficulty: string;
  difficulty_detail: string;
  feasibility_score: number | null;
  feasibility_label: string;
  value_summary: string;
  summary: string;
  sources: IdeaSourceLink[];
  markdown: string;
}

export interface IdeasCollection {
  schema_version: string;
  built_at_taipei: string;
  total_ideas: number;
  total_dates: number;
  latest_date: string | null;
  dates: string[];
  category_counts: Record<string, number>;
  ideas: MoneyIdeaItem[];
}

export interface SourceHealthEntry {
  status: "success" | "partial" | "failed" | string;
  http_status?: number | null;
  records?: number | null;
  updated_at_taipei?: string | null;
  error?: string | null;
}

export interface SourceHealthSummary {
  total: number;
  success: number;
  partial: number;
  failed: number;
}

export interface KeyMetricsSummary {
  btc_price_usd?: number | null;
  btc_change_24h_pct?: number | null;
  eth_price_usd?: number | null;
  eth_change_24h_pct?: number | null;
  fear_greed_index?: number | null;
  fear_greed_label?: string | null;
  btc_etf_latest_m?: number | null;
  eth_etf_latest_m?: number | null;
  spx_price?: number | null;
  spx_iv30?: number | null;
  spx_put_call_oi_ratio?: number | null;
  us10y_yield_pct?: number | null;
  dxy_index?: number | null;
  usd_jpy?: number | null;
  usd_cny?: number | null;
  tsmc_2330_close?: number | null;
  tsmc_2330_change?: number | null;
  taiex_close?: number | null;
  taiex_change_pct?: number | null;
  foreign_net_twd_bn?: number | null;
}

export interface DaySummary {
  date: string;
  generated_at_taipei: string;
  muse_data_timestamp?: string | null;
  risk_level: RiskLevel;
  risk_label: string;
  domain_risks: {
    crypto_onchain: RiskLevel;
    macro_us_fx: RiskLevel;
    equities_tw: RiskLevel;
  };
  key_metrics: KeyMetricsSummary;
  has_gemini_briefs: Record<DomainTab, boolean>;
  source_health_summary: SourceHealthSummary;
}

export interface HistoryPoint {
  date: string;
  risk_level?: RiskLevel | null;
  btc_price_usd?: number | null;
  eth_price_usd?: number | null;
  fear_greed_index?: number | null;
  btc_etf_latest_m?: number | null;
  spx_price?: number | null;
  spx_iv30?: number | null;
  tsmc_2330_close?: number | null;
}

export interface DashboardIndex {
  schema_version: string;
  built_at_taipei: string;
  latest_date: string | null;
  total_dates: number;
  dates: DaySummary[];
  history_series: HistoryPoint[];
}

export interface NewsItem {
  category: string;
  title: string;
  impact: string;
  source: string;
}

export interface BriefFrontmatter {
  report_type?: string;
  domain?: string;
  title?: string;
  date?: string;
  twse_market_date?: string;
  generated_at_taipei?: string;
  muse_data_timestamp?: string;
  risk_level?: RiskLevel;
  risk_label?: string;
  domain_risks?: Record<string, RiskLevel>;
  key_metrics?: Record<string, number | string | boolean | null>;
  takeaways?: string[];
  top_news?: NewsItem[];
}

export interface BriefSlot {
  available: boolean;
  source_type: "gemini_brief" | "muse_fallback" | "missing";
  filename: string | null;
  frontmatter: BriefFrontmatter;
  markdown: string;
}

export interface ManifestData {
  date_taipei?: string;
  generated_at_taipei?: string;
  raw_total_human?: string;
  llm_total_human?: string;
  size_reduction_pct?: number;
  domains_updated_this_run?: string[];
  source_health?: Record<string, SourceHealthEntry>;
}

export interface CoinDerivativeMetric {
  spot_price_usd?: number | null;
  change_24h_pct?: number | null;
  volume_24h_usd?: number | null;
  funding_rate_8h_pct?: number | null;
  funding_change_24h_bps?: number | null;
  funding_apr_pct?: number | null;
  perp_spot_basis_bps?: number | null;
  funding_breakdown_8h_pct?: Record<string, number | null>;
  open_interest_usd?: number | null;
  oi_exchanges_count?: number | null;
  oi_change_24h_pct?: number | null;
  liquidations_24h?: {
    total_usd?: number | null;
    long_usd?: number | null;
    short_usd?: number | null;
    long_pct?: number | null;
    max_single_order_usd?: number | null;
  };
  okx_long_short_account_ratio?: {
    latest?: number | null;
    ratio_24h_ago?: number | null;
  };
  deribit_options?: {
    index_price_usd?: number | null;
    total_call_oi?: number | null;
    total_put_oi?: number | null;
    put_call_oi_ratio?: number | null;
    total_volume_24h?: number | null;
  } | null;
  oi_price_quadrant?: string | null;
}

export interface EtfSession {
  date: string;
  total_net_flow_m: number | null;
  by_issuer_m: Record<string, number | null>;
  pending_issuers?: string[];
}

export interface EtfAssetFlow {
  issuers: string[];
  latest?: EtfSession;
  sum_last_5_sessions_m?: number | null;
  cumulative_total_m?: number | null;
  recent_sessions?: EtfSession[];
  source?: string;
  data_provider?: string;
}

export interface MacroEvent {
  name: string;
  currency: string;
  impact: string;
  time_taipei: string;
  time_utc?: string;
  forecast?: string | null;
  previous?: string | null;
  url?: string;
}

export interface CryptoDomainData {
  date_taipei?: string;
  generated_at_taipei?: string;
  risk_level?: RiskLevel;
  risk_label?: string;
  module_a_market_derivatives?: {
    focus_coins?: string[];
    tracked_5coins_liq_24h_usd?: {
      total_usd?: number;
      long_usd?: number;
      short_usd?: number;
    };
    coins?: Record<string, CoinDerivativeMetric>;
  };
  module_b_institutional_liquidity?: {
    fear_and_greed?: {
      latest?: { value: number; classification: string; timestamp?: string };
      change_1d?: number;
      history_7d?: Array<{ value: number; classification: string; timestamp: string }>;
    };
    global_market?: {
      total_market_cap_usd?: number;
      total_volume_24h_usd?: number;
      market_cap_change_pct_24h_usd?: number;
      btc_dominance_pct?: number;
      eth_dominance_pct?: number;
      usdt_dominance_pct?: number;
    };
    stablecoins?: {
      total_mcap_usd?: number;
      change_24h_pct?: number | null;
      any_depeg_alert?: boolean;
      focus_checks?: Array<{
        name: string;
        symbol: string;
        price: number;
        depeg_bps: number;
        is_depegged: boolean;
        circulating_usd: number;
      }>;
    };
    us_spot_etf_flows?: {
      status?: string;
      source?: string;
      BTC?: EtfAssetFlow | null;
      ETH?: EtfAssetFlow | null;
    };
  };
  module_c_onchain_defi?: {
    focus_chains_tvl?: Array<{
      name: string;
      tvl_usd: number;
      tvl_change_24h_pct?: number | null;
      tvl_change_7d_pct?: number | null;
    }>;
    total_defi_tvl_usd?: number;
    total_protocol_fees_24h_usd?: number;
    top_protocol_fees_24h?: Array<{
      name: string;
      category?: string;
      fees_24h_usd: number;
      fees_7d_usd?: number;
      change_1d_pct?: number | null;
    }>;
    protocol_tvls?: Record<string, number>;
    btc_onchain_mempool?: {
      tip_height?: number;
      recommended_fees?: {
        fastestFee?: number;
        halfHourFee?: number;
        hourFee?: number;
        economyFee?: number;
      };
      mempool?: { count?: number; vsize?: number };
      difficulty_adjustment?: {
        progressPercent?: number;
        difficultyChange?: number;
        remainingBlocks?: number;
      };
    };
    eth_onchain_blockscout?: {
      transactions_today?: number;
      average_block_time_ms?: number;
      network_utilization_pct?: number;
      gas_prices?: { slow?: number; average?: number; fast?: number };
    };
  };
  module_d_events_catalysts?: {
    upcoming_us_macro_48h?: MacroEvent[];
  };
}

export interface MacroDomainData {
  date_taipei?: string;
  generated_at_taipei?: string;
  cboe_options_sentiment?: Record<
    string,
    {
      quote_timestamp?: string;
      current_price?: number;
      iv30?: number;
      full_chain_stats?: {
        total_call_oi?: number;
        total_put_oi?: number;
        put_call_oi_ratio?: number;
        total_call_volume?: number;
        total_put_volume?: number;
      };
    }
  >;
  sec_recent_filings?: Array<{
    ticker: string;
    cik: string;
    title: string;
    recent_filings: Array<{
      form: string;
      filing_date: string;
      report_date: string;
      accession_number: string;
      primary_document: string;
    }>;
  }>;
  ecb_fx_rates?: {
    date?: string;
    base?: string;
    rates?: Record<string, number>;
    cross_rates?: Record<string, number>;
  };
  dukascopy_fx_latest_hour?: Record<
    string,
    {
      hour_utc?: string;
      tick_count?: number;
      open_mid?: number;
      high_mid?: number;
      low_mid?: number;
      close_mid?: number;
      avg_spread?: number;
      total_ask_volume?: number;
      total_bid_volume?: number;
    }
  >;
  cftc_cot_latest?: Record<
    string,
    Array<{
      market_name: string;
      report_date: string;
      open_interest_all: number;
      noncomm_long: number;
      noncomm_short: number;
      noncomm_net: number;
      comm_long: number;
      comm_short: number;
      change_in_oi_all: number;
    }>
  >;
  worldbank_latest?: Record<
    string,
    Record<
      string,
      {
        name: string;
        latest?: { year?: string; value?: number | null };
      }
    >
  >;
  upcoming_global_macro_48h?: MacroEvent[];
}

export interface TwseWatchlistRow {
  code: string;
  name: string;
  date: string;
  trade_volume: number;
  trade_value: number;
  open: number;
  high: number;
  low: number;
  close: number;
  change: number;
  transactions: number;
  pe_ratio?: number | null;
  dividend_yield?: number | null;
  pb_ratio?: number | null;
}

export interface EquitiesTwDomainData {
  date_taipei?: string;
  generated_at_taipei?: string;
  twse_market_date?: string;
  twse_watchlist?: TwseWatchlistRow[];
  finmind_latest_institutional?: Record<
    string,
    {
      date: string;
      net_shares_by_investor: Record<string, number>;
    }
  >;
}

export interface DailyDashboardBundle {
  schema_version: string;
  date_taipei: string;
  built_at_taipei: string;
  summary: DaySummary;
  manifest: ManifestData | null;
  domains: {
    crypto_onchain: CryptoDomainData | null;
    macro_us_fx: MacroDomainData | null;
    equities_tw: EquitiesTwDomainData | null;
  };
  briefs: Record<DomainTab, BriefSlot>;
}
