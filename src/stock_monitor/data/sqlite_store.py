"""Zero-dependency WAL-mode SQLite canonical market & snapshot store."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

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
_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]*$")


def sanitize_for_json(obj: Any) -> Any:
    """Recursively replace NaN/Inf floats with None to guarantee RFC 8259 valid JSON."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {str(k): sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_for_json(v) for v in obj]
    if hasattr(obj, "item"):
        val = obj.item()
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            return None
        return val
    return obj


class SQLiteStore:
    """Canonical layered storage for bars, breadth, derivatives, macro, universe, and snapshots."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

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
            bottom50_conc_pct REAL,
            pairwise_corr REAL,
            margin_buy_ratio_pct REAL,
            margin_net_buy_yi REAL,
            broad_etf_net_flow_yi REAL,
            limit_up_count INTEGER,
            limit_down_count INTEGER,
            broken_limit_rate_pct REAL,
            prev_limit_up_prem_pct REAL,
            breadth_source TEXT DEFAULT 'sample_72'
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
        """
        with self._connect() as conn:
            conn.executescript(ddl)
            migrations = [
                ("market_breadth_daily", "margin_net_buy_yi", "REAL"),
                ("market_breadth_daily", "breadth_source", "TEXT DEFAULT 'sample_72'"),
                ("market_breadth_daily", "top1_conc_pct", "REAL"),
                ("market_breadth_daily", "top10_conc_pct", "REAL"),
                ("market_breadth_daily", "bottom50_conc_pct", "REAL"),
                ("futures_daily", "far_expected_div_pts", "REAL DEFAULT 0.0"),
                ("futures_daily", "front_contract", "TEXT"),
                ("futures_daily", "far_contract", "TEXT"),
                ("futures_daily", "seat_obs_date", "TEXT"),
            ]
            for tbl, col_name, col_type in migrations:
                existing_cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_type}")

            # Rebuild legacy pre-2c00fbd tables whose nullable columns still carry NOT NULL constraints
            rebuild_specs = [
                (
                    "market_breadth_daily",
                    "free_float_turnover_pct",
                    """
                    CREATE TABLE market_breadth_daily_new (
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
                        bottom50_conc_pct REAL,
                        pairwise_corr REAL,
                        margin_buy_ratio_pct REAL,
                        margin_net_buy_yi REAL,
                        broad_etf_net_flow_yi REAL,
                        limit_up_count INTEGER,
                        limit_down_count INTEGER,
                        broken_limit_rate_pct REAL,
                        prev_limit_up_prem_pct REAL,
                        breadth_source TEXT DEFAULT 'sample_72'
                    );
                    """,
                ),
                (
                    "futures_daily",
                    "top20_long",
                    """
                    CREATE TABLE futures_daily_new (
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
                    """,
                ),
                (
                    "options_daily",
                    "ivix",
                    """
                    CREATE TABLE options_daily_new (
                        underlying TEXT NOT NULL,
                        trade_date TEXT NOT NULL,
                        ivix REAL,
                        volume_pcr REAL,
                        oi_pcr REAL,
                        skew_25d REAL,
                        PRIMARY KEY (underlying, trade_date)
                    );
                    """,
                ),
            ]
            for tbl, sentinel_col, new_ddl in rebuild_specs:
                info = conn.execute(f"PRAGMA table_info({tbl})").fetchall()
                notnull_map = {r[1]: int(r[3]) for r in info}
                if notnull_map.get(sentinel_col, 0) == 1:
                    conn.executescript(new_ddl)
                    new_cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl}_new)").fetchall()]
                    old_cols = {r[1] for r in info}
                    shared = [c for c in new_cols if c in old_cols]
                    col_csv = ", ".join(shared)
                    conn.execute(f"INSERT INTO {tbl}_new ({col_csv}) SELECT {col_csv} FROM {tbl}")
                    conn.execute(f"DROP TABLE {tbl}")
                    conn.execute(f"ALTER TABLE {tbl}_new RENAME TO {tbl}")

    def _upsert_df(self, table: str, df: pd.DataFrame) -> None:
        if table not in _ALLOWED_TABLES:
            raise ValueError(f"Disallowed SQLite table name: {table}")
        if df.empty:
            return
        cols = [str(c) for c in df.columns]
        for col in cols:
            if not _IDENT_RE.match(col):
                raise ValueError(f"Invalid SQL column identifier: {col}")
        placeholders = ", ".join(["?"] * len(cols))
        col_sql = ", ".join(cols)
        sql = f"INSERT OR REPLACE INTO {table} ({col_sql}) VALUES ({placeholders})"
        records = [
            tuple(None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row)
            for row in df.itertuples(index=False, name=None)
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
        clean_json = json.dumps(sanitize_for_json(payload), ensure_ascii=False, allow_nan=False)
        with self._connect() as conn:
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

    def get_latest_equity_adj_map(self, trade_date_str: str) -> dict[str, tuple[float, float]]:
        """Return {symbol: (close, adj_factor)} for `trade_date_str` so intraday lmt=2 syncs skip redundant hfq calls."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT symbol, close, adj_factor FROM equity_bars WHERE trade_date = ?",
                (trade_date_str,),
            ).fetchall()
        return {str(sym): (float(cls), float(adj)) for sym, cls, adj in rows if cls is not None and adj is not None}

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
