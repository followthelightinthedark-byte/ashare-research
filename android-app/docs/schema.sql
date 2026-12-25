-- AlphaLens 核心数据模型（PostgreSQL 元数据/用户侧；行情/预测明细可迁移到 ClickHouse）
-- 设计原则：证券主数据 as-of、预测版本可追溯、用户数据最小化、所有时间带时区。

CREATE TABLE instrument (
    code            VARCHAR(6) PRIMARY KEY,              -- 6 位代码；北交所 920 新号段
    name            VARCHAR(64) NOT NULL,
    exchange        VARCHAR(4) NOT NULL CHECK (exchange IN ('SH','SZ','BJ')),
    board           VARCHAR(16) NOT NULL,                -- 沪主板/科创板/深主板/创业板/北交所
    list_date       DATE,
    delist_date     DATE,
    list_status     VARCHAR(1) NOT NULL DEFAULT 'L',     -- L 上市 / D 退市 / P 暂停
    is_st           BOOLEAN NOT NULL DEFAULT FALSE,      -- 当前状态；历史状态用 instrument_status_history
    industry_sw_l1  VARCHAR(64),
    industry_sw_l2  VARCHAR(64),
    lot_size        INTEGER NOT NULL DEFAULT 100,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE instrument_status_history (
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    valid_from      DATE NOT NULL,
    valid_to        DATE,                                -- NULL 表示仍有效
    is_st           BOOLEAN NOT NULL DEFAULT FALSE,
    name            VARCHAR(64),
    industry_sw_l1  VARCHAR(64),
    list_status     VARCHAR(1),
    source          VARCHAR(32) NOT NULL,
    PRIMARY KEY (code, valid_from)
);

CREATE TABLE trading_calendar (
    trade_date      DATE PRIMARY KEY,
    is_open         BOOLEAN NOT NULL,
    session         VARCHAR(16),                         -- pre_open/call_auction/trading/lunch_break/closed
    note            VARCHAR(128)
);

-- 原始行情（未复权）；复权因子单独存，避免前复权漂移
CREATE TABLE daily_bar (
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    trade_date      DATE NOT NULL,
    open            NUMERIC(18,4),
    high            NUMERIC(18,4),
    low             NUMERIC(18,4),
    close           NUMERIC(18,4),
    pre_close       NUMERIC(18,4),
    volume          NUMERIC(24,2),                       -- 统一为股；源数据需换算
    amount          NUMERIC(24,2),                       -- 元
    turnover        NUMERIC(12,4),                       -- %
    pct_chg         NUMERIC(12,4),                       -- %
    adj_factor      NUMERIC(18,8),                       -- 当日复权因子
    is_suspended    BOOLEAN NOT NULL DEFAULT FALSE,
    is_limit_up     BOOLEAN NOT NULL DEFAULT FALSE,
    is_limit_down   BOOLEAN NOT NULL DEFAULT FALSE,
    source          VARCHAR(32) NOT NULL,
    ingest_time     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, trade_date)
);
CREATE INDEX idx_daily_bar_date ON daily_bar (trade_date);

CREATE TABLE minute_bar (
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    bar_time        TIMESTAMPTZ NOT NULL,                -- 北京时间；存储为 UTC 需转换
    interval        VARCHAR(4) NOT NULL CHECK (interval IN ('1m','5m')),
    open            NUMERIC(18,4),
    high            NUMERIC(18,4),
    low             NUMERIC(18,4),
    close           NUMERIC(18,4),
    volume          NUMERIC(24,2),
    amount          NUMERIC(24,2),
    PRIMARY KEY (code, bar_time, interval)
);
CREATE INDEX idx_minute_bar_time ON minute_bar (bar_time);

-- 每日 PIT 指标/估值/资金/事件特征
CREATE TABLE daily_feature (
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    trade_date      DATE NOT NULL,
    feature_version VARCHAR(32) NOT NULL,
    features        JSONB NOT NULL,                      -- 生产可拆列/列式存储
    quality_flags   JSONB NOT NULL DEFAULT '{}'::jsonb,
    source          VARCHAR(32) NOT NULL,
    ingest_time     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, trade_date, feature_version)
);

-- 模型版本与集成配置
CREATE TABLE model_version (
    model_id        VARCHAR(64) NOT NULL,
    version         VARCHAR(32) NOT NULL,
    model_type      VARCHAR(24) NOT NULL,                -- linear/gbdt/sequence/graph/foundation/risk/nlp
    status          VARCHAR(16) NOT NULL CHECK (status IN ('shadow','active','degraded','retired')),
    feature_version VARCHAR(32) NOT NULL,
    artifact_uri    TEXT NOT NULL,
    config          JSONB NOT NULL DEFAULT '{}'::jsonb,
    trained_from    DATE,
    trained_to      DATE,
    metrics         JSONB NOT NULL DEFAULT '{}'::jsonb,  -- 离线 IC/RankIC/TopK/回撤等
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    activated_at    TIMESTAMPTZ,
    retired_at      TIMESTAMPTZ,
    PRIMARY KEY (model_id, version)
);

CREATE TABLE ensemble_config (
    ensemble_version VARCHAR(32) PRIMARY KEY,
    horizon          VARCHAR(4) NOT NULL,                -- 1d/5d/20d
    method           VARCHAR(64) NOT NULL,               -- dynamic_icir_weighted_rank
    config           JSONB NOT NULL,                     -- eta/min/max/active models/risk gates
    active_from      TIMESTAMPTZ NOT NULL,
    active_to        TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 预测结果（可分区/按日归档）
CREATE TABLE prediction (
    code             VARCHAR(6) NOT NULL REFERENCES instrument(code),
    horizon          VARCHAR(4) NOT NULL,
    as_of            TIMESTAMPTZ NOT NULL,
    model_version    VARCHAR(64) NOT NULL,
    ensemble_version VARCHAR(32) NOT NULL,
    score            NUMERIC(8,4) NOT NULL,              -- 0-100
    rank_pct         NUMERIC(8,6),
    expected_return  NUMERIC(12,6),
    ret_low          NUMERIC(12,6),
    ret_high         NUMERIC(12,6),
    confidence       NUMERIC(8,4),
    model_agreement  NUMERIC(8,4),
    risk_level       VARCHAR(8) NOT NULL DEFAULT 'low',
    risk_flags       JSONB NOT NULL DEFAULT '[]'::jsonb,
    model_votes      JSONB NOT NULL DEFAULT '[]'::jsonb,
    drivers          JSONB NOT NULL DEFAULT '[]'::jsonb,
    stale            BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, horizon, as_of, model_version)
);
CREATE INDEX idx_prediction_asof ON prediction (as_of DESC);
CREATE INDEX idx_prediction_score ON prediction (horizon, as_of, score DESC);

CREATE TABLE model_live_metric (
    model_id        VARCHAR(64) NOT NULL,
    model_version   VARCHAR(32) NOT NULL,
    metric_time     TIMESTAMPTZ NOT NULL,
    window          VARCHAR(16) NOT NULL,                -- 1d/5d/20d/60d
    ic              NUMERIC(10,6),
    rank_ic         NUMERIC(10,6),
    icir            NUMERIC(10,6),
    coverage        NUMERIC(8,6),
    latency_p50_ms  INTEGER,
    latency_p95_ms  INTEGER,
    error_rate      NUMERIC(8,6),
    drift_psi       NUMERIC(10,6),
    weight          NUMERIC(8,6),
    PRIMARY KEY (model_id, model_version, metric_time, window)
);

CREATE TABLE app_user (
    user_id         UUID PRIMARY KEY,
    phone_hash      VARCHAR(128) UNIQUE,                 -- 加密/哈希，不存明文
    nickname        VARCHAR(64),
    risk_profile    VARCHAR(16) NOT NULL DEFAULT 'balanced', -- conservative/balanced/aggressive（仅展示/筛选）
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ
);

CREATE TABLE user_device (
    device_id       VARCHAR(128) PRIMARY KEY,            -- 应用内随机 ID
    user_id         UUID REFERENCES app_user(user_id),
    platform        VARCHAR(16) NOT NULL DEFAULT 'android',
    push_token      TEXT,
    app_version     VARCHAR(32),
    last_seen_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE user_watchlist (
    user_id         UUID NOT NULL REFERENCES app_user(user_id),
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    group_name      VARCHAR(32) NOT NULL DEFAULT '默认',
    sort_order      INTEGER NOT NULL DEFAULT 0,
    added_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, code)
);

CREATE TABLE user_alert (
    alert_id        UUID PRIMARY KEY,
    user_id         UUID NOT NULL REFERENCES app_user(user_id),
    code            VARCHAR(6) NOT NULL REFERENCES instrument(code),
    alert_type      VARCHAR(32) NOT NULL,                -- price_above/price_below/score_above/...
    threshold       NUMERIC(18,6),
    enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_triggered_at TIMESTAMPTZ,
    UNIQUE (user_id, code, alert_type, threshold)
);

CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    user_id         UUID,
    action          VARCHAR(64) NOT NULL,
    resource        VARCHAR(128),
    detail          JSONB NOT NULL DEFAULT '{}'::jsonb,
    trace_id        VARCHAR(64),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_user_time ON audit_log (user_id, created_at DESC);
