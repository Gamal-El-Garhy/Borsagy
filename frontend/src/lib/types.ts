export type Language = "en" | "ar";
export type DashboardMode = "investor" | "analyst";
export type InvestorView = "advisor" | "portfolio" | "market";
export type IndexCode = "STARTER8" | "EGX30" | "EGX33" | "EGX100";

export interface Stock {
  ticker: string;
  name_ar: string;
  name_en: string;
  sector: string;
  shariah_status: string;
  settlement_type: string;
}

export interface Advice {
  ticker: string;
  action_code: string;
  gross_pnl_pct: number;
  net_pnl_pct: number;
  nearest_support: number | null;
  nearest_resistance: number | null;
  suggested_trailing_stop: number | null;
  next_resistance_target: number | null;
  shariah_status: string;
  settlement_type: string;
  warning_banners: string[];
}

export interface ScanRow {
  ticker: string;
  name_ar: string;
  name_en: string;
  direction: "BUY" | "SELL" | "HOLD";
  confidence: number;
  last_close: number | null;
  daily_change_pct: number | null;
  shariah_status: string;
  warning_banners: string[];
}

export interface PortfolioHolding {
  ticker: string;
  name_ar: string;
  name_en: string;
  quantity: number;
  entry_price: number;
  current_price: number;
  market_value: number;
  cost_basis: number;
  net_pnl_egp: number;
  net_pnl_pct: number;
  sector: string;
  shariah_status: string;
  trade_id: number | null;
}

export interface Portfolio {
  total_market_value: number;
  cost_basis: number;
  net_pnl_egp: number;
  net_pnl_pct: number;
  shariah_breakdown: Record<string, number>;
  sector_allocation: Record<string, number>;
  concentration_warnings: string[];
  holdings: PortfolioHolding[];
}

export interface PaperTrade {
  id: number | null;
  ticker: string;
  entry_price: number;
  quantity: number;
  opened_at: string;
  status: string;
  signal_id: number | null;
  exit_price: number | null;
  net_pnl_egp: number | null;
  net_pnl_pct: number | null;
}

export interface Candle {
  ticker: string;
  timeframe: string;
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface PriceLevel {
  timestamp: string;
  price: number;
  kind: "support" | "resistance";
}

export interface ChartData {
  candles: Candle[];
  levels: PriceLevel[];
  nearest_supports: PriceLevel[];
  nearest_resistances: PriceLevel[];
}

export interface BacktestTrade {
  ticker: string;
  entry_timestamp: string;
  exit_timestamp: string;
  entry_price: number;
  exit_price: number;
  quantity: number;
  net_pnl_egp: number;
  net_return_pct: number;
  exit_reason: string;
}

export interface Backtest {
  ticker: string;
  start: string;
  end: string;
  total_trades: number;
  win_rate: number;
  total_net_return_pct: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  profit_factor: number | "Infinity";
  trades: BacktestTrade[];
}

export interface MarketFreshness {
  latest_candle_timestamp: string | null;
}
