"""Zero-dependency WAL-mode SQLite canonical market & snapshot store."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from stock_monitor.domain.signals import sanitize_for_json

_ALLOWED_TABLES: frozenset[str] = frozenset(
    {
        "equity_bars",
        "index_bars",
        "market_breadth_daily",
        "sw_sector_daily",
        "futures_daily",
        "options_daily",
        "macro_offshore_daily",
        "etf_shares_daily",
        "margin_market_daily",
        "margin_equity_daily",
    }
)
_TABLE_PK_COLS: dict[str, tuple[str, ...]] = {
    "equity_bars": ("symbol", "trade_date"),
    "index_bars": ("symbol", "trade_date"),
    "market_breadth_daily": ("trade_date",),
    "sw_sector_daily": ("sector_name", "trade_date"),
    "futures_daily": ("symbol", "trade_date"),
    "options_daily": ("underlying", "trade_date"),
    "macro_offshore_daily": ("series_id", "trade_date"),
    "etf_shares_daily": ("symbol", "trade_date"),
    "margin_market_daily": ("trade_date",),
    "margin_equity_daily": ("symbol", "trade_date"),
}
_COALESCE_NULLABLE_COLS: dict[str, frozenset[str]] = {
    "index_bars": frozenset({"pe_ttm", "div_yield_ttm", "ma20_breadth_pct", "ma60_breadth_pct"}),
    "sw_sector_daily": frozenset({"ma20_pct", "ma60_pct"}),
    "futures_daily": frozenset({"far_expected_div_pts", "front_contract", "far_contract", "top20_long", "top20_short", "seat_obs_date"}),
    "options_daily": frozenset({"ivix", "volume_pcr", "oi_pcr", "skew_25d"}),
    "margin_market_daily": frozenset({"ltsz_yi"}),
    "margin_equity_daily": frozenset({"rzyezb_pct", "rzmre_yi", "rzjme_yi"}),
}
_MB_RANK_CORE_COLS: frozenset[str] = frozenset(
    {
        "adv_count",
        "dec_count",
        "total_count",
        "ma20_pct",
        "ma60_pct",
        "ma200_pct",
        "nh60_nl60_pct",
        "nh250_nl250_pct",
        "breadth_source",
    }
)
_MB_RANK_NULLABLE_COLS: frozenset[str] = frozenset(
    {
        "trin",
        "log_trin",
        "trin_ma10",
        "amihud_illiq",
        "top1_conc_pct",
        "top5_conc_pct",
        "top10_conc_pct",
        "mid10_50_conc_pct",
        "bottom50_conc_pct",
        "pairwise_corr",
        "limit_up_count",
        "limit_down_count",
        "broken_limit_rate_pct",
        "prev_limit_up_prem_pct",
    }
)
_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


class SQLiteStore:
    """Canonical layered storage for bars, breadth, derivatives, macro, universe, and snapshots."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()

    def _get_connection(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.execute("SELECT 1")
                return conn
            except sqlite3.Error:
                self._local.conn = None
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA cache_size=-16000;")
        conn.execute("PRAGMA temp_store=MEMORY;")
        self._local.conn = conn
        return conn

    def _connect(self) -> sqlite3.Connection:
        return self._get_connection()

    def close(self) -> None:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    def init_schema(self) -> None:
        ddl = """
        CREATE TABLE IF NOT EXISTS universe_overrides (
            symbol TEXT PRIMARY KEY,
            spec_json TEXT NOT NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS equity_bars (
            symbol TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            prev_close REAL NOT NULL,
            volume REAL NOT NULL,
            amount REAL NOT NULL,
            adj_factor REAL NOT NULL DEFAULT 1.0,
            free_float_mv REAL NOT NULL DEFAULT 0.0,
            is_st INTEGER NOT NULL DEFAULT 0,
            listed_days INTEGER NOT NULL DEFAULT 999,
            PRIMARY KEY (symbol, trade_date)
        );

        CREATE TABLE IF NOT EXISTS index_bars (
            symbol TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            amount REAL NOT NULL DEFAULT 0.0,
            pe_ttm REAL,
            div_yield_ttm REAL,
            free_float_mv REAL NOT NULL DEFAULT 0.0,
            ma20_breadth_pct REAL,
            ma60_breadth_pct REAL,
            PRIMARY KEY (symbol, trade_date)
        );

        CREATE TABLE IF NOT EXISTS market_breadth_daily (
            trade_date TEXT PRIMARY KEY,
            adv_count INTEGER NOT NULL,
            dec_count INTEGER NOT NULL,
            total_count INTEGER NOT NULL,
            ma20_pct REAL NOT NULL,
            ma60_pct REAL NOT NULL,
            ma200_pct REAL NOT NULL,
            nh60_nl60_pct REAL NOT NULL,
            nh250_nl250_pct REAL NOT NULL,
            trin REAL,
            log_trin REAL,
            trin_ma10 REAL,
            free_float_turnover_pct REAL,
            amihud_illiq REAL,
            top1_conc_pct REAL,
            top5_conc_pct REAL,
            top10_conc_pct REAL,
            mid10_50_conc_pct REAL,
            bottom50_conc_pct REAL,
            pairwise_corr REAL,
            margin_buy_ratio_pct REAL,
            margin_net_buy_yi REAL,
            broad_etf_net_flow_yi REAL,
            limit_up_count INTEGER,
            limit_down_count INTEGER,
            broken_limit_rate_pct REAL,
            prev_limit_up_prem_pct REAL,
            breadth_source TEXT DEFAULT 'stratified_120'
        );

        CREATE TABLE IF NOT EXISTS sw_sector_daily (
            sector_name TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            amount REAL NOT NULL,
            total_market_amount REAL NOT NULL,
            ma20_pct REAL,
            ma60_pct REAL,
            PRIMARY KEY (sector_name, trade_date)
        );

        CREATE TABLE IF NOT EXISTS futures_daily (
            symbol TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            spot_price REAL NOT NULL,
            front_price REAL NOT NULL,
            front_dte INTEGER NOT NULL,
            far_price REAL NOT NULL,
            far_dte INTEGER NOT NULL,
            expected_div_pts REAL NOT NULL DEFAULT 0.0,
            far_expected_div_pts REAL DEFAULT 0.0,
            front_contract TEXT,
            far_contract TEXT,
            volume REAL NOT NULL DEFAULT 0.0,
            total_oi REAL NOT NULL DEFAULT 0.0,
            top20_long REAL,
            top20_short REAL,
            near_higher_than_far INTEGER NOT NULL DEFAULT 0,
            seat_obs_date TEXT,
            PRIMARY KEY (symbol, trade_date)
        );

        CREATE TABLE IF NOT EXISTS options_daily (
            underlying TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            ivix REAL,
            volume_pcr REAL,
            oi_pcr REAL,
            skew_25d REAL,
            PRIMARY KEY (underlying, trade_date)
        );

        CREATE TABLE IF NOT EXISTS etf_shares_daily (
            symbol TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            shares REAL NOT NULL,
            close REAL NOT NULL,
            PRIMARY KEY (symbol, trade_date)
        );

        CREATE TABLE IF NOT EXISTS margin_market_daily (
            trade_date TEXT PRIMARY KEY,
            rzye_yi REAL NOT NULL,
            rzyezb_pct REAL NOT NULL,
            rzmre_yi REAL NOT NULL,
            rzjme_yi REAL NOT NULL,
            ltsz_yi REAL
        );

        CREATE TABLE IF NOT EXISTS margin_equity_daily (
            symbol TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            rzye_yi REAL NOT NULL,
            rzyezb_pct REAL,
            rzmre_yi REAL,
            rzjme_yi REAL,
            PRIMARY KEY (symbol, trade_date)
        );

        CREATE TABLE IF NOT EXISTS macro_offshore_daily (
            series_id TEXT NOT NULL,
            calendar TEXT NOT NULL,
            trade_date TEXT NOT NULL,
            value REAL NOT NULL,
            PRIMARY KEY (series_id, trade_date)
        );

        CREATE TABLE IF NOT EXISTS cockpit_snapshots (
            as_of_date TEXT NOT NULL,
            scenario TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (as_of_date, scenario)
        );

        CREATE TABLE IF NOT EXISTS daily_limit_up_roster (
            trade_date TEXT PRIMARY KEY,
            codes_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_equity_bars_trade_date ON equity_bars(trade_date);
        CREATE INDEX IF NOT EXISTS idx_index_bars_trade_date ON index_bars(trade_date);
        CREATE INDEX IF NOT EXISTS idx_futures_daily_trade_date ON futures_daily(trade_date);
        CREATE INDEX IF NOT EXISTS idx_options_daily_trade_date ON options_daily(trade_date);
        CREATE INDEX IF NOT EXISTS idx_margin_equity_daily_trade_date ON margin_equity_daily(trade_date);
        """
        with self._connect() as conn:
            conn.executescript(ddl)

    def _build_upsert_sql(self, table: str, cols: list[str]) -> str:
        pk_cols = _TABLE_PK_COLS[table]
        placeholders = ", ".join(["?"] * len(cols))
        col_sql = ", ".join(cols)
        pk_sql = ", ".join(pk_cols)
        update_cols = [c for c in cols if c not in pk_cols]
        if not update_cols:
            return f"INSERT OR IGNORE INTO {table} ({col_sql}) VALUES ({placeholders})"

        if table == "market_breadth_daily":
            excl_rank = "(CASE COALESCE(excluded.breadth_source, 'stratified_120') WHEN 'full_all_a' THEN 3 WHEN 'live_all_a' THEN 2 ELSE 1 END)"
            curr_rank = "(CASE COALESCE(market_breadth_daily.breadth_source, 'stratified_120') WHEN 'full_all_a' THEN 3 WHEN 'live_all_a' THEN 2 ELSE 1 END)"
            set_clauses: list[str] = []
            for col in update_cols:
                if col in _MB_RANK_CORE_COLS:
                    set_clauses.append(
                        f"{col} = CASE WHEN {excl_rank} >= {curr_rank} "
                        f"THEN COALESCE(excluded.{col}, {table}.{col}) ELSE {table}.{col} END"
                    )
                elif col in _MB_RANK_NULLABLE_COLS:
                    set_clauses.append(
                        f"{col} = CASE WHEN {excl_rank} >= {curr_rank} "
                        f"THEN COALESCE(excluded.{col}, {table}.{col}) "
                        f"ELSE COALESCE({table}.{col}, excluded.{col}) END"
                    )
                else:
                    set_clauses.append(f"{col} = COALESCE(excluded.{col}, {table}.{col})")
        else:
            nullable_set = _COALESCE_NULLABLE_COLS.get(table, frozenset())
            set_clauses = [
                f"{col} = COALESCE(excluded.{col}, {table}.{col})"
                if col in nullable_set
                else f"{col} = excluded.{col}"
                for col in update_cols
            ]

        set_sql = ", ".join(set_clauses)
        return f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders}) ON CONFLICT ({pk_sql}) DO UPDATE SET {set_sql}"

    def _upsert_df(self, table: str, df: pd.DataFrame) -> None:
        if table not in _ALLOWED_TABLES:
            raise ValueError(f"Disallowed SQLite table name: {table}")
        if df.empty:
            return
        cols = [str(c) for c in df.columns]
        for col in cols:
            if not _IDENT_RE.match(col):
                raise ValueError(f"Invalid SQL column identifier: {col}")
        pk_cols = _TABLE_PK_COLS[table]
        work = df.drop_duplicates(subset=list(pk_cols), keep="last")
        sql = self._build_upsert_sql(table, cols)
        records = [
            tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row)
            for row in work.itertuples(index=False, name=None)
        ]
        with self._connect() as conn:
            conn.executemany(sql, records)

    def upsert_equity_bars(self, df: pd.DataFrame) -> None:
        self._upsert_df("equity_bars", df)

    def upsert_index_bars(self, df: pd.DataFrame) -> None:
        self._upsert_df("index_bars", df)

    def upsert_market_breadth(self, df: pd.DataFrame) -> None:
        self._upsert_df("market_breadth_daily", df)

    def upsert_sw_sector_daily(self, df: pd.DataFrame) -> None:
        self._upsert_df("sw_sector_daily", df)

    def upsert_futures_daily(self, df: pd.DataFrame) -> None:
        self._upsert_df("futures_daily", df)

    def upsert_options_daily(self, df: pd.DataFrame) -> None:
        self._upsert_df("options_daily", df)

    def upsert_macro_series(self, df: pd.DataFrame) -> None:
        self._upsert_df("macro_offshore_daily", df)

    def upsert_etf_shares(self, df: pd.DataFrame) -> None:
        self._upsert_df("etf_shares_daily", df)

    def upsert_margin_market(self, df: pd.DataFrame) -> None:
        self._upsert_df("margin_market_daily", df)

    def read_margin_market(self) -> pd.DataFrame:
        with self._connect() as conn:
            df = pd.read_sql_query("SELECT * FROM margin_market_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
            for col in ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi", "ltsz_yi"):
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def upsert_margin_equities(self, df: pd.DataFrame) -> None:
        self._upsert_df("margin_equity_daily", df)

    def read_margin_equities(self, symbols: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if symbols:
                ph = ", ".join(["?"] * len(symbols))
                df = pd.read_sql_query(
                    f"SELECT * FROM margin_equity_daily WHERE symbol IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(symbols),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM margin_equity_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
            for col in ("rzye_yi", "rzyezb_pct", "rzmre_yi", "rzjme_yi"):
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def read_etf_shares(self, symbols: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if symbols:
                ph = ", ".join(["?"] * len(symbols))
                df = pd.read_sql_query(
                    f"SELECT * FROM etf_shares_daily WHERE symbol IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(symbols),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM etf_shares_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df

    def save_universe_override(self, symbol: str, spec_dict: dict[str, Any], is_deleted: bool = False) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO universe_overrides (symbol, spec_json, is_deleted, updated_at) VALUES (?, ?, ?, ?)",
                (symbol, json.dumps(spec_dict, ensure_ascii=False), int(is_deleted), now),
            )

    def load_universe_overrides(self) -> list[tuple[str, dict[str, Any], bool]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT symbol, spec_json, is_deleted FROM universe_overrides ORDER BY updated_at ASC"
            ).fetchall()
        return [(str(sym), json.loads(spec_s), bool(is_del)) for sym, spec_s, is_del in rows]

    def save_cockpit_snapshot(self, as_of_date: str, scenario: str, payload: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        incoming_ver = int(payload.get("schema_version") or 0)
        clean_json = json.dumps(sanitize_for_json(payload), ensure_ascii=False, allow_nan=False)
        with self._connect() as conn:
            if incoming_ver > 0:
                existing = conn.execute(
                    "SELECT payload_json FROM cockpit_snapshots WHERE as_of_date = ? AND scenario = ?",
                    (as_of_date, scenario),
                ).fetchone()
                if existing:
                    try:
                        existing_ver = int(json.loads(existing[0]).get("schema_version") or 0)
                    except (ValueError, TypeError, AttributeError):
                        existing_ver = 0
                    if existing_ver > incoming_ver:
                        return
            conn.execute(
                "INSERT OR REPLACE INTO cockpit_snapshots (as_of_date, scenario, payload_json, created_at) VALUES (?, ?, ?, ?)",
                (as_of_date, scenario, clean_json, now),
            )

    def load_latest_cockpit_snapshot(self, scenario: str | None = None) -> dict[str, Any] | None:
        with self._connect() as conn:
            if scenario:
                row = conn.execute(
                    "SELECT payload_json FROM cockpit_snapshots WHERE scenario = ? ORDER BY as_of_date DESC LIMIT 1",
                    (scenario,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT payload_json FROM cockpit_snapshots ORDER BY created_at DESC LIMIT 1"
                ).fetchone()
        return json.loads(row[0]) if row else None

    def load_latest_cockpit_snapshot_meta(self, scenario: str = "live") -> tuple[dict[str, Any], str, datetime] | None:
        """Return (payload_dict, as_of_date, created_at_utc) for the latest snapshot of `scenario`."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, as_of_date, created_at FROM cockpit_snapshots WHERE scenario = ? ORDER BY as_of_date DESC LIMIT 1",
                (scenario,),
            ).fetchone()
        if not row:
            return None
        created_dt = datetime.fromisoformat(str(row[2]))
        if created_dt.tzinfo is None:
            created_dt = created_dt.replace(tzinfo=timezone.utc)
        return json.loads(row[0]), str(row[1]), created_dt

    def get_breadth_stats(self) -> tuple[int, str | None]:
        """Return (row_count, max_trade_date_str) from market_breadth_daily in O(1) index scan."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*), MAX(trade_date) FROM market_breadth_daily").fetchone()
        if not row or not row[0]:
            return 0, None
        return int(row[0]), (str(row[1])[:10] if row[1] else None)

    def get_latest_equity_adj_map(self, trade_date_str: str | None = None) -> dict[str, tuple[str, float]]:
        """Return `{symbol: (latest_trade_date, adj_factor)}` up to `trade_date_str` for incremental stitching."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT e.symbol, e.trade_date, e.adj_factor
                FROM equity_bars e
                INNER JOIN (
                    SELECT symbol, MAX(trade_date) AS max_dt
                    FROM equity_bars
                    WHERE (? IS NULL OR trade_date <= ?)
                    GROUP BY symbol
                ) m ON e.symbol = m.symbol AND e.trade_date = m.max_dt
                """,
                (trade_date_str, trade_date_str),
            ).fetchall()
        return {
            str(sym): (str(dt)[:10], float(adj))
            for sym, dt, adj in rows
            if dt is not None and adj is not None
        }

    def get_equity_continuity_context(
        self,
        min_date_for_window: str | None = None,
    ) -> tuple[dict[str, int], dict[str, dict[str, float]], dict[str, dict[str, float]]]:
        """Return `(bar_counts, close_by_sym_dt, prev_close_by_sym_dt)` for zero-seam incremental equity syncs."""
        with self._connect() as conn:
            cnt_rows = conn.execute("SELECT symbol, COUNT(*) FROM equity_bars GROUP BY symbol").fetchall()
            if min_date_for_window:
                win_rows = conn.execute(
                    "SELECT symbol, trade_date, close, prev_close FROM equity_bars WHERE trade_date >= ? ORDER BY trade_date ASC",
                    (min_date_for_window,),
                ).fetchall()
            else:
                win_rows = []
        counts = {str(sym): int(cnt) for sym, cnt in cnt_rows}
        closes: dict[str, dict[str, float]] = {}
        prevs: dict[str, dict[str, float]] = {}
        for sym, dt, cls_v, prv_v in win_rows:
            s_key = str(sym)
            d_key = str(dt)[:10]
            if cls_v is not None:
                closes.setdefault(s_key, {})[d_key] = float(cls_v)
            if prv_v is not None:
                prevs.setdefault(s_key, {})[d_key] = float(prv_v)
        return counts, closes, prevs

    def upsert_limit_up_roster(self, trade_date: str, codes: Sequence[str]) -> None:
        """Persist active limit-up stock codes for `trade_date` so `T+1` next-day premium resolves in O(1)."""
        clean_codes = sorted({str(c).strip().split(".")[0] for c in codes if str(c).strip()})
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO daily_limit_up_roster (trade_date, codes_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT (trade_date) DO UPDATE SET
                    codes_json = excluded.codes_json,
                    updated_at = excluded.updated_at
                """,
                (str(trade_date)[:10], json.dumps(clean_codes, ensure_ascii=False), now),
            )

    def read_prev_limit_up_roster(self, before_trade_date: str) -> tuple[str | None, list[str]]:
        """Read the most recent stored limit-up roster strictly prior to `before_trade_date`."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT trade_date, codes_json
                FROM daily_limit_up_roster
                WHERE trade_date < ?
                ORDER BY trade_date DESC
                LIMIT 1
                """,
                (str(before_trade_date)[:10],),
            ).fetchone()
        if not row:
            return None, []
        return str(row[0])[:10], [str(c) for c in json.loads(row[1])]

    def get_latest_sse_anchor_date(self) -> str | None:
        """Return the latest completed SSE trading date across `market_breadth_daily` and core SSE `index_bars`."""
        with self._connect() as conn:
            mb_row = conn.execute("SELECT MAX(trade_date) FROM market_breadth_daily").fetchone()
            if mb_row and mb_row[0]:
                return str(mb_row[0])[:10]
            idx_row = conn.execute(
                "SELECT MAX(trade_date) FROM index_bars WHERE symbol IN ('000300.SH', '000985.CSI')"
            ).fetchone()
            if idx_row and idx_row[0]:
                return str(idx_row[0])[:10]
        return None

    def read_equity_bars(self, symbols: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if symbols:
                ph = ", ".join(["?"] * len(symbols))
                df = pd.read_sql_query(
                    f"SELECT * FROM equity_bars WHERE symbol IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(symbols),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM equity_bars ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df

    def read_index_bars(self, symbols: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if symbols:
                ph = ", ".join(["?"] * len(symbols))
                df = pd.read_sql_query(
                    f"SELECT * FROM index_bars WHERE symbol IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(symbols),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM index_bars ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df

    def read_market_breadth(self) -> pd.DataFrame:
        with self._connect() as conn:
            df = pd.read_sql_query("SELECT * FROM market_breadth_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
            df = df.set_index("trade_date")
            for col in df.columns:
                if col != "breadth_source":
                    df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def read_sw_sector_daily(self, sectors: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if sectors:
                ph = ", ".join(["?"] * len(sectors))
                df = pd.read_sql_query(
                    f"SELECT * FROM sw_sector_daily WHERE sector_name IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(sectors),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM sw_sector_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df

    def read_futures_daily(self, symbols: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if symbols:
                ph = ", ".join(["?"] * len(symbols))
                df = pd.read_sql_query(
                    f"SELECT * FROM futures_daily WHERE symbol IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(symbols),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM futures_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
            for col in ("spot_price", "front_price", "far_price", "expected_div_pts", "far_expected_div_pts", "volume", "total_oi", "top20_long", "top20_short"):
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def read_options_daily(self, underlyings: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if underlyings:
                ph = ", ".join(["?"] * len(underlyings))
                df = pd.read_sql_query(
                    f"SELECT * FROM options_daily WHERE underlying IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(underlyings),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM options_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
            for col in ("ivix", "volume_pcr", "oi_pcr", "skew_25d"):
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")
        return df

    def read_macro_series(self, series_ids: Sequence[str] | None = None) -> pd.DataFrame:
        with self._connect() as conn:
            if series_ids:
                ph = ", ".join(["?"] * len(series_ids))
                df = pd.read_sql_query(
                    f"SELECT * FROM macro_offshore_daily WHERE series_id IN ({ph}) ORDER BY trade_date ASC",
                    conn,
                    params=list(series_ids),
                )
            else:
                df = pd.read_sql_query("SELECT * FROM macro_offshore_daily ORDER BY trade_date ASC", conn)
        if not df.empty:
            df["trade_date"] = pd.to_datetime(df["trade_date"])
        return df
