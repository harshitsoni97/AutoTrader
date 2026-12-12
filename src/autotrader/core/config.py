"""Configuration loader — reads YAML configs and exposes typed Pydantic models."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

import yaml
from pydantic import BaseModel, Field


CONFIG_ROOT = Path(__file__).parent.parent.parent.parent / "config"


class TradingPolicy(BaseModel):
    enabled: bool = True
    max_daily_trades: int = 3
    max_concurrent_positions: int = 2
    max_capital_per_trade_pct: float = 10.0
    max_sector_exposure_pct: float = 30.0
    max_daily_loss_pct: float = 2.0
    max_weekly_loss_pct: float = 5.0
    max_monthly_loss_pct: float = 10.0
    max_risk_per_trade_pct: float = 0.5
    min_risk_reward: float = 2.0
    minimum_score: float = 80.0
    minimum_confidence: float = 0.75
    minimum_volume_multiple: float = 2.0
    stop_trading_after_losses: int = 3
    allow_reentry_same_stock: bool = False
    allow_overnight_positions: bool = False
    total_capital: float = 1_000_000.0
    blocked_regimes: List[str] = Field(default_factory=list)
    dry_run: bool = True  # When True: no real orders sent; post-market compares assumed vs actual
    # Dry-run slippage model — makes paper P&L honest instead of assuming a
    # perfect fill at the plan price. Applied adversely (buys fill higher, sells
    # lower). half_spread = fixed cost; impact scales with order notional.
    dry_run_slippage_bps: float = 4.0       # half bid-ask spread, basis points
    dry_run_impact_bps_per_lakh: float = 1.5  # extra bps per ₹1L of order notional
    # Open reconciliation — validate pre-market picks against the actual open.
    open_reconcile_enabled: bool = True
    open_reconcile_max_gap_pct: float = 0.75  # cancel if open gapped > this % above entry
    # Confidence-scaled sizing: below min_trade → no trade; ramp to full size at
    # full_size. Replaces the hard binary confidence cliff.
    confidence_min_trade: float = 0.65        # hard floor — below this, do not trade
    confidence_full_size: float = 0.75        # at/above this, full size
    confidence_floor_size_mult: float = 0.4   # size multiplier at confidence_min_trade
    # At the open, don't book a plan whose live price has already run more than
    # this many ATR above the planned entry (chasing an extended move).
    max_entry_extension_atr: float = 1.5
    max_entry_stop_retrace: float = 0.5
    # Re-entry discipline: the intraday reentry agent redeploys freed capital into
    # the next-best ranked name. Don't chase an overbought one — 8/4 booked DIVISLAB
    # at RSI 89 via reentry (all 3 LLMs flagged it "severely overbought") and it
    # stopped -195. Skip a reentry candidate whose RSI >= this ceiling.
    reentry_max_rsi: float = 80.0


class MemoryBackendConfig(BaseModel):
    # provider: memory | postgres  (postgres+pgvector keeps state AND vectors in ONE store)
    provider: str = "memory"
    dsn_env: str = "DATABASE_URL"          # env var holding the Postgres DSN
    # Embedding provider — pick the one native to your chosen cloud ecosystem.
    # local (no deps) | voyage | bedrock | vertex | azure_openai
    embedding_provider: str = "local"
    embedding_model: str = "local-hash"
    embedding_dim: int = 256
    # FinMem / Generative-Agents retrieval scoring: recency × relevance × importance
    recency_weight: float = 0.34
    relevance_weight: float = 0.33
    importance_weight: float = 0.33
    recency_half_life_days: float = 30.0
    top_k: int = 5


class MemoryPolicy(BaseModel):
    auto_modify_strategy: bool = False
    require_review: bool = True
    minimum_observations: int = 20
    minimum_confidence: float = 0.70
    short_term_retention_days: int = 30
    compression_frequency_days: int = 7
    backend: MemoryBackendConfig = Field(default_factory=MemoryBackendConfig)


class StrategyVersion(BaseModel):
    strategy_version: str = "1.0.0"
    memory_version: str = "1.0"
    config_version: str = "1"


class LLMOpsConfig(BaseModel):
    backend: str = "none"            # langsmith | mlflow | none
    project_name: str = "autotrader"
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    mlflow_tracking_uri: str = "http://localhost:5000"
    push_prompts_to_hub: bool = False
    tags: List[str] = Field(default_factory=lambda: ["nse", "intraday"])


class BrokerConfig(BaseModel):
    # provider: mock | zerodha | upstox
    provider: str = "mock"
    exchange: str = "NSE"            # NSE | BSE
    product: str = "MIS"             # zerodha: MIS|CNC|NRML ; upstox maps MIS->I, CNC/NRML->D
    variety: str = "regular"         # zerodha order variety
    slippage_bps: float = 5.0        # mock broker only
    timeout_seconds: float = 10.0
    max_retries: int = 3
    backoff_base_seconds: float = 1.0
    circuit_breaker_threshold: int = 5
    circuit_breaker_cooldown_seconds: float = 60.0
    # Path (relative to config/) of a JSON map: {SYMBOL: instrument_key} — required for Upstox
    upstox_instrument_map: str = "upstox_instruments.json"


class NotificationConfig(BaseModel):
    """Outbound notifications for trades, exits, daily summaries and errors.

    Credentials (bot tokens, SMTP passwords, Twilio auth) come ONLY from
    environment variables — never from this config or any committed file.
    Each channel degrades gracefully: an unconfigured or failing channel logs
    a warning and never raises into the trading path.
    """
    enabled: bool = False
    # Which channels to fan out to: telegram | email | whatsapp | slack
    channels: List[str] = Field(default_factory=list)

    # Event toggles
    notify_on_order: bool = True       # entry order placed (dry-run and live)
    notify_on_exit: bool = True        # stop / target exits
    notify_on_daily_summary: bool = True
    notify_on_error: bool = True

    # Telegram — env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    # Email (SMTP) — env: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM, EMAIL_TO
    # WhatsApp/SMS (Twilio) — env: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM, TWILIO_TO
    # Slack — env: SLACK_WEBHOOK_URL
    timeout_seconds: float = 10.0


class LLMConfig(BaseModel):
    # Provider per tier — each tier can use a different vendor.
    # Supported: anthropic | openai | google | mistral | groq | ollama | azure_openai
    fast_provider: str = "anthropic"
    fast_model: str = "claude-haiku-4-5-20251001"
    fast_max_tokens: int = 512
    fast_temperature: float = 0.1

    analysis_provider: str = "anthropic"
    analysis_model: str = "claude-sonnet-4-6"
    analysis_max_tokens: int = 1024
    analysis_temperature: float = 0.2

    report_provider: str = "anthropic"
    report_model: str = "claude-sonnet-4-6"
    report_max_tokens: int = 4096
    report_thinking_budget: int = 2000
    report_reasoning_effort: str = "high"

    # Feature flags — disable individually to fall back to deterministic logic
    enable_catalyst_llm: bool = True
    enable_regime_llm: bool = True
    enable_scoring_llm: bool = True
    enable_report_llm: bool = True


class StackConfig(BaseModel):
    """A complete provider stack for compete mode — fast + analysis + report tiers."""
    name: str                               # Display label, e.g. "Anthropic"
    fast_provider: str
    fast_model: str
    fast_temperature: float = 0.1
    fast_max_tokens: int = 512
    analysis_provider: str
    analysis_model: str
    analysis_temperature: float = 0.2
    analysis_max_tokens: int = 1024
    report_provider: str = ""
    report_model: str = ""
    report_max_tokens: int = 4096
    report_thinking_budget: int = 0
    report_reasoning_effort: str = ""


class CompeteModeConfig(BaseModel):
    """Compete mode: run full provider stacks side-by-side and rank by end-of-day PnL."""
    enabled: bool = False
    dry_run: bool = True
    primary: str = ""
    stacks: List[StackConfig] = Field(default_factory=list)


class UniverseConfig(BaseModel):
    index: str = "nifty500"
    max_from_index: int = 100
    include_corporate_events: bool = True
    include_block_deals: bool = True
    include_chartink: bool = False
    include_preopen: bool = False
    max_total: int = 80


class ORBConfig(BaseModel):
    """Opening-Range-Breakout strategy — the one backtest-validated intraday edge.

    Default DISABLED so it never disturbs the running system; flip enabled=true to
    paper-trade it. Params are the validated config (OR=15m, vol>=1.5, wide stop).
    """
    enabled: bool = False
    or_min: int = 15                 # opening-range minutes
    interval: int = 5                # candle minutes
    vol_mult: float = 1.5            # breakout volume vs OR-avg
    stop_range_mult: float = 2.0     # stop = entry - mult x OR range (wide, tail-only)
    max_positions: int = 3           # concurrent ORB positions cap
    risk_pct: float = 0.5            # % of capital risked per trade (position sizing)
    squareoff_ist: str = "15:15"     # hold-to-close: force-exit before this IST time
    universe: list[str] = Field(default_factory=list)  # empty → use a built-in liquid set


class SectorGateConfig(BaseModel):
    """Intraday sector gate for COMPOSITE plans.

    Composite plans are formed pre-market on TRAILING sector momentum (yesterday's
    leader). If that sector is being SOLD today, we shouldn't long into it — the
    7/31 WIPRO/IT loss (top pick booked while IT was the worst sector, -215). At
    book time (intraday) we check the sector INDEX's same-day open->last move and
    skip the entry if it's below `min_sector_pct`. Fail-open: an unavailable read
    never blocks a book. ORB plans are exempt (they confirm via their own breakout).

    Default DISABLED so it never disturbs the running system; flip enabled=true.
    """
    enabled: bool = False
    min_sector_pct: float = -0.4    # skip long if sector index is below this % on the day


class SectorMomentumConfig(BaseModel):
    """Sector-momentum v2 — robust long-only sector rotation (replaces the stale-sector rank).

    The old rank weighted 1d/5d returns (short-term REVERSAL horizons) and bought the
    sector that popped yesterday right as it mean-reverted (7/31 WIPRO/IT). v2 ranks on
    blended multi-month momentum, skipping the recent week, with a trend filter. Default
    DISABLED so the agent keeps old behavior until we validate; flip enabled=true.
    """
    enabled: bool = False
    skip: int = 5                 # skip the most recent N days (dodge short-term reversal)
    ma_period: int = 50           # trend filter: sector must be above this MA to be eligible
    top_n: int = 3


class TimeMachineConfig(BaseModel):
    """Pre-trade expectancy gate (Monte-Carlo + historical replay on recent bars).

    For each plan that passes all other guards (the 'raw' BOOK decision), estimate the
    odds of THIS setup given the stock's recent behavior. When gate=True, a verdict
    below min_expectancy_r OVERRIDES raw BOOK -> final SKIP. The Slack message shows
    BOTH the raw decision and the Time-Machine-influenced final decision.

    Fail-open: if recent bars are unavailable, do NOT override (allow the raw decision).
    Default DISABLED; flip enabled=true. gate=false => advisory-only (annotate, never skip).
    """
    enabled: bool = False
    gate: bool = True               # True: influence (override); False: advisory-only
    min_expectancy_r: float = 0.0   # final SKIP if Monte-Carlo expectancy_r < this
    min_hist_n: int = 20            # trust historical-replay expectancy only with >= this many windows
    horizon_bars: int = 75          # setup holding horizon in bars (~a session of 5-min bars)
    lookback_days: int = 5          # recent days of intraday bars to resample
    n_sims: int = 5000


class MarketThrottleConfig(BaseModel):
    """Market-wide long throttle — skip ALL new longs when the index is clearly red.

    Our worst stretches (7/23, 8/14, 8/17-19) were all long-only booking into a weak
    or falling tape. The composite already floor-gates itself in weak regimes, but ORB
    and the intraday hunt keep buying breakouts regardless of the broad market. This
    is a single intraday check: if Nifty's same-day open->now move is below
    `min_nifty_pct`, skip NEW longs this cycle (across composite + ORB + hunt +
    reentry). Fail-open: if the index read is unavailable, do NOT throttle. Conservative
    default (-0.5%) — only throttles when the market is clearly down. Relax if it
    over-gates on healthy days.

    Default DISABLED so it never disturbs the running system; flip enabled=true.
    """
    enabled: bool = False
    min_nifty_pct: float = -0.5     # skip new longs if Nifty is below this % on the day


class PlatformConfig(BaseModel):
    trading_policy: TradingPolicy = Field(default_factory=TradingPolicy)
    memory_policy: MemoryPolicy = Field(default_factory=MemoryPolicy)
    strategy_version: StrategyVersion = Field(default_factory=StrategyVersion)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    llmops: LLMOpsConfig = Field(default_factory=LLMOpsConfig)
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    notifications: NotificationConfig = Field(default_factory=NotificationConfig)
    compete: CompeteModeConfig = Field(default_factory=CompeteModeConfig)
    universe: UniverseConfig = Field(default_factory=UniverseConfig)
    orb: ORBConfig = Field(default_factory=ORBConfig)
    sector_gate: SectorGateConfig = Field(default_factory=SectorGateConfig)
    sector_momentum: SectorMomentumConfig = Field(default_factory=SectorMomentumConfig)
    market_throttle: MarketThrottleConfig = Field(default_factory=MarketThrottleConfig)
    time_machine: TimeMachineConfig = Field(default_factory=TimeMachineConfig)


# Alias used by tests and scripts
AppConfig = PlatformConfig


def _load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path) as f:
        return yaml.safe_load(f) or {}


def load_config(config_root: Path | None = None) -> PlatformConfig:
    root = Path(config_root) if config_root else CONFIG_ROOT

    tp_data = _load_yaml(root / "trading_policy.yaml").get("trading_policy", {})
    mp_data = _load_yaml(root / "memory_policy.yaml").get("memory_policy", {})
    sv_data = _load_yaml(root / "strategy_version.yaml")
    llm_cfg_file = _load_yaml(root / "llm_config.yaml")
    llm_data = llm_cfg_file.get("llm", {})
    llmops_data = llm_cfg_file.get("llmops", {})
    compete_data = llm_cfg_file.get("compete", {})
    broker_data = _load_yaml(root / "broker_config.yaml").get("broker", {})
    notif_data = _load_yaml(root / "notifications.yaml").get("notifications", {})
    universe_data = _load_yaml(root / "universe.yaml").get("universe", {})
    orb_data = _load_yaml(root / "orb.yaml").get("orb", {})
    if os.getenv("ORB_ENABLED") is not None:
        orb_data["enabled"] = os.getenv("ORB_ENABLED", "false").lower() == "true"
    sector_gate_data = _load_yaml(root / "sector_gate.yaml").get("sector_gate", {})
    if os.getenv("SECTOR_GATE_ENABLED") is not None:
        sector_gate_data["enabled"] = os.getenv("SECTOR_GATE_ENABLED", "false").lower() == "true"
    sector_momentum_data = _load_yaml(root / "sector_momentum.yaml").get("sector_momentum", {})
    if os.getenv("SECTOR_MOMENTUM_ENABLED") is not None:
        sector_momentum_data["enabled"] = os.getenv("SECTOR_MOMENTUM_ENABLED", "false").lower() == "true"
    market_throttle_data = _load_yaml(root / "market_throttle.yaml").get("market_throttle", {})
    if os.getenv("MARKET_THROTTLE_ENABLED") is not None:
        market_throttle_data["enabled"] = os.getenv("MARKET_THROTTLE_ENABLED", "false").lower() == "true"
    time_machine_data = _load_yaml(root / "time_machine.yaml").get("time_machine", {})
    if os.getenv("TIME_MACHINE_ENABLED") is not None:
        time_machine_data["enabled"] = os.getenv("TIME_MACHINE_ENABLED", "false").lower() == "true"

    # Environment variable overrides for key settings
    if os.getenv("TRADING_ENABLED") is not None:
        tp_data["enabled"] = os.getenv("TRADING_ENABLED", "true").lower() == "true"
    if os.getenv("TOTAL_CAPITAL"):
        tp_data["total_capital"] = float(os.getenv("TOTAL_CAPITAL"))
    if os.getenv("DRY_RUN") is not None:
        tp_data["dry_run"] = os.getenv("DRY_RUN", "true").lower() == "true"
    # LLM env overrides
    if os.getenv("LLM_FAST_MODEL"):
        llm_data["fast_model"] = os.getenv("LLM_FAST_MODEL")
    if os.getenv("LLM_ANALYSIS_MODEL"):
        llm_data["analysis_model"] = os.getenv("LLM_ANALYSIS_MODEL")
    if os.getenv("LLM_REPORT_MODEL"):
        llm_data["report_model"] = os.getenv("LLM_REPORT_MODEL")
    # Broker env override
    if os.getenv("BROKER_PROVIDER"):
        broker_data["provider"] = os.getenv("BROKER_PROVIDER")
    # Notification env overrides
    if os.getenv("NOTIFICATIONS_ENABLED") is not None:
        notif_data["enabled"] = os.getenv("NOTIFICATIONS_ENABLED", "false").lower() == "true"
    if os.getenv("NOTIFICATION_CHANNELS"):
        notif_data["channels"] = [c.strip() for c in os.getenv("NOTIFICATION_CHANNELS").split(",") if c.strip()]

    # Parse stacks list inside compete section
    compete_stacks = [StackConfig(**s) for s in compete_data.pop("stacks", [])]
    compete_cfg = CompeteModeConfig(**compete_data, stacks=compete_stacks)

    return PlatformConfig(
        trading_policy=TradingPolicy(**tp_data),
        memory_policy=MemoryPolicy(**mp_data),
        strategy_version=StrategyVersion(**sv_data),
        llm=LLMConfig(**llm_data),
        llmops=LLMOpsConfig(**llmops_data),
        broker=BrokerConfig(**broker_data),
        notifications=NotificationConfig(**notif_data),
        compete=compete_cfg,
        universe=UniverseConfig(**universe_data),
        orb=ORBConfig(**orb_data),
        sector_gate=SectorGateConfig(**sector_gate_data),
        sector_momentum=SectorMomentumConfig(**sector_momentum_data),
        market_throttle=MarketThrottleConfig(**market_throttle_data),
        time_machine=TimeMachineConfig(**time_machine_data),
    )
