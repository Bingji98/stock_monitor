"""Unit tests for LiveMarketSource parsing, cross-section math, and full mocked sync pipeline."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any

import pandas as pd

from stock_monitor.config import load_app_config
from stock_monitor.data.sources.live_source import (
    LiveMarketSource,
    _active_cffex_contracts,
    _parse_qq_kline_payload,
    _parse_sina_futures_jsonp,
    _seasonal_expected_div_pts,
    _ticker_to_qq_code,
    compute_incremental_lmt,
    evaluate_live_cache_policy,
)
from stock_monitor.data.sqlite_store import SQLiteStore
from stock_monitor.data.universe_store import UniverseStore


class _FakeResp:
    def __init__(self, *, json_data: Any = None, text: str = "", status_code: int = 200) -> None:
        self._json = json_data
        self.text = text
        self.status_code = status_code

    def json(self) -> Any:
        return self._json


class _FakeLiveHTTPClient:
    """Deterministic fake HTTP client simulating Tencent, Sina, CFFEX XML, and EastMoney DataCenter."""

    def __init__(self, n_bars: int = 90) -> None:
        self.dates = [d.strftime("%Y-%m-%d") for d in pd.bdate_range("2026-07-01", periods=n_bars)]

    def __enter__(self) -> "_FakeLiveHTTPClient":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def get(self, url: str) -> _FakeResp:
        if "qt.gtimg.cn/q=" in url:
            # Return 10 active A-share quote lines per batch
            lines = []
            for i in range(10):
                code = f"{600000 + i:06d}"
                is_zt = i == 0
                px = 11.00 if is_zt else (10.25 if i % 2 == 0 else 9.80)
                chg = 10.00 if is_zt else (2.50 if i % 2 == 0 else -2.00)
                p = [""] * 65
                p[1] = f"Stock{i}"
                p[2] = code
                p[3] = f"{px:.2f}"
                p[4] = "10.00"
                p[5] = "10.00"
                p[32] = f"{chg:.2f}"
                p[33] = "11.00" if i in (0, 1) else f"{px * 1.01:.2f}"
                p[34] = "9.80"
                p[37] = str(25000 * (1 + i))
                p[39] = str(15.0 + i)
                p[44] = "120.0"
                p[47] = "11.00"
                p[48] = "9.00"
                p[61] = "GP-A"
                lines.append(f'v_sh{code}="{"~".join(p)}";')
            return _FakeResp(text="\n".join(lines))

        if "fqkline/get?param=" in url or "kline/kline?param=" in url:
            param = url.split("param=", 1)[1]
            qq_code = param.split(",")[0]
            is_hfq = param.endswith(",hfq")
            base_px = 3900.0 if qq_code == "sh000300" else 50.0
            amt_wan = 180000000.0 if qq_code == "sh000985" else 6500000.0
            rows = []
            for idx, dt in enumerate(self.dates):
                c = base_px * (1.0 + 0.0012 * idx)
                rows.append([dt, f"{c*0.996:.2f}", f"{c:.2f}", f"{c*1.008:.2f}", f"{c*0.992:.2f}", "150000", {}, "1.5", f"{amt_wan:.1f}"])
            day_key = "hfqday" if is_hfq else "day"
            return _FakeResp(json_data={"code": 0, "data": {qq_code: {day_key: rows}}})

        if "RPTA_WEB_TREASURYYIELD" in url:
            if "pageNumber=1&" not in url:
                return _FakeResp(json_data={"result": {"data": []}})
            data = [
                {
                    "SOLAR_DATE": f"{dt} 00:00:00",
                    "EMM00166466": 1.82 - 0.0005 * i,
                    "EMM00166469": 2.05 - 0.0005 * i,
                    "EMG00001310": 4.20 + 0.0004 * i,
                }
                for i, dt in enumerate(reversed(self.dates[:45]))
            ]
            return _FakeResp(json_data={"result": {"data": data}})

        if "RPTA_RZRQ_LSHJ" in url:
            if "pageNumber=1&" not in url:
                return _FakeResp(json_data={"result": {"data": []}})
            data = [
                {"DIM_DATE": f"{dt} 00:00:00", "RZMRE": 1.15e11, "LTSZ": 7.6e13, "RZJME": 3.2e9}
                for dt in reversed(self.dates[:45])
            ]
            return _FakeResp(json_data={"result": {"data": data}})

        if "NewForexService.getDayKLine" in url:
            segs = [f"{dt},7.20,7.19,7.22,7.21" for dt in self.dates]
            return _FakeResp(text=f'var _fx=("{"|".join(segs)}");')

        if "hq.sinajs.cn/list=rt_hkHSAHP" in url:
            return _FakeResp(text='var hq_str_rt_hkHSAHP="HSAHP,HSAHP,136.1,136.5,136.4,135.4,136.05,-0.45,-0.33";')

        if "hq.sinajs.cn/list=OP_UP_" in url:
            return _FakeResp(
                text=(
                    'var hq_str_OP_UP_5103002612="CON_OP_10001";\n'
                    'var hq_str_OP_DOWN_5103002612="CON_OP_10002";\n'
                    'var hq_str_OP_UP_5880002612="CON_OP_10003";\n'
                    'var hq_str_OP_DOWN_5880002612="CON_OP_10004";\n'
                )
            )

        if "hq.sinajs.cn/list=CON_OP_" in url:
            op_p = ["0"] * 45
            op_p[5] = "35000"
            op_p[41] = "18000"
            op_s = ",".join(op_p)
            return _FakeResp(
                text=(
                    f'var hq_str_CON_OP_10001="{op_s}";\n'
                    'var hq_str_CON_SO_10001="300ETF购,,,,18000,0.26,1.1,-0.3,0.2,0.185,0.1,0.1,X";\n'
                    f'var hq_str_CON_OP_10002="{op_s}";\n'
                    'var hq_str_CON_SO_10002="300ETF沽,,,,16000,-0.25,1.1,-0.3,0.2,0.205,0.1,0.1,X";\n'
                    f'var hq_str_CON_OP_10003="{op_s}";\n'
                    'var hq_str_CON_SO_10003="科创50购,,,,21000,0.28,1.1,-0.3,0.2,0.295,0.1,0.1,X";\n'
                    f'var hq_str_CON_OP_10004="{op_s}";\n'
                    'var hq_str_CON_SO_10004="科创50沽,,,,19000,-0.27,1.1,-0.3,0.2,0.280,0.1,0.1,X";\n'
                )
            )

        if "stock2.finance.sina.com.cn" in url:
            items = [
                {
                    "d": dt,
                    "o": str(round(6000 + i * 3.0, 2)),
                    "h": str(round(6030 + i * 3.0, 2)),
                    "l": str(round(5980 + i * 3.0, 2)),
                    "c": str(round(6010 + i * 3.0, 2)),
                    "v": "145000",
                    "p": "240000",
                }
                for i, dt in enumerate(self.dates)
            ]
            return _FakeResp(text=f"var _X=({json.dumps(items)});")

        if "www.csindex.com.cn/csindex-home/perf/index-perf" in url:
            long_dts = [d.strftime("%Y%m%d") for d in pd.bdate_range("2025-05-01", periods=320)]
            is_tr = "indexCode=H00922" in url
            rows = []
            for i, d_ymd in enumerate(long_dts):
                p_close = 5000.0 * (1.0 + 0.0004 * i)
                tr_mult = 1.0 + 0.048 * (i / 244.0) if is_tr else 1.0
                rows.append(
                    {
                        "tradeDate": d_ymd,
                        "close": round(p_close * tr_mult, 2),
                        "peg": round(14.5 + 0.008 * i, 2),
                        "consNumber": 5050 + (i % 50),
                    }
                )
            return _FakeResp(json_data={"code": "200", "data": rows})

        if "www.cffex.com.cn/sj/ccpm/" in url:
            xml_txt = """<?xml version="1.0" encoding="GBK"?>
            <positionRank>
              <data><datatypeid>1</datatypeid><volume>152000</volume></data>
              <data><datatypeid>2</datatypeid><volume>178000</volume></data>
            </positionRank>"""
            return _FakeResp(text=xml_txt, status_code=200)

        return _FakeResp(json_data={})


def test_live_source_helpers_and_full_mocked_sync(tmp_path: Path, monkeypatch) -> None:
    assert _ticker_to_qq_code("600519.SH") == "sh600519"
    assert _ticker_to_qq_code("300308.SZ") == "sz300308"
    assert _ticker_to_qq_code("000985.CSI") == "sh000985"
    assert _parse_qq_kline_payload({}, "sh000300").empty
    assert _parse_sina_futures_jsonp("invalid").empty

    f_ym, f_dte, q_ym, q_dte = _active_cffex_contracts(date(2026, 12, 1))
    assert f_ym == "2612" and f_dte >= 15 and q_ym == "2703" and q_dte > f_dte
    assert _seasonal_expected_div_pts(date(2026, 5, 20), 4000.0, 30, "IF") > _seasonal_expected_div_pts(
        date(2026, 11, 20), 4000.0, 30, "IF"
    )

    store = SQLiteStore(tmp_path / "live_unit.db")
    store.init_schema()
    cfg = load_app_config()
    uni = UniverseStore(cfg, store)

    src = LiveMarketSource(lookback_bars=90)
    fake_client = _FakeLiveHTTPClient(n_bars=90)
    monkeypatch.setattr(src, "_new_client", lambda: fake_client)

    telemetry = src.sync_all(store, uni.list_assets(), fast_incremental=False)
    assert telemetry["latest_trade_date"] == fake_client.dates[-1]
    assert telemetry["all_a_stock_count"] > 0

    mb = store.read_market_breadth()
    assert len(mb) == 90
    div_idx = store.read_index_bars(["000922.CSI"])
    assert not div_idx["ma20_breadth_pct"].isna().any()
    futs = store.read_futures_daily(["IM", "TL", "NHCI", "CU"])
    assert {"IM", "TL", "NHCI", "CU"} <= set(futs["symbol"].unique())
    opts = store.read_options_daily(["510300.SH"])
    assert not opts.empty


def test_dynamic_breakpoint_resume_and_smart_ttl_offhours_policy() -> None:
    # 1. Dynamic breakpoint resume (compute_incremental_lmt)
    assert compute_incremental_lmt(0, None, lookback_bars=420, today=date(2026, 12, 1)) == 420
    assert compute_incremental_lmt(100, "2026-12-01", lookback_bars=420, today=date(2026, 12, 1)) == 420
    assert compute_incremental_lmt(260, "2026-12-01", lookback_bars=420, today=date(2026, 12, 1)) == 2
    assert compute_incremental_lmt(260, "2026-11-30", lookback_bars=420, today=date(2026, 12, 1)) == 3
    assert compute_incremental_lmt(260, "2026-11-24", lookback_bars=420, today=date(2026, 12, 1)) == 7

    # 2. Smart TTL & Off-Hours policy
    cst = timezone(timedelta(hours=8))
    synced_intraday = datetime(2026, 12, 1, 10, 15, 0, tzinfo=cst).astimezone(timezone.utc)
    hit_10s, r_10s = evaluate_live_cache_policy(
        260, "2026-12-01", synced_intraday, now_cst=datetime(2026, 12, 1, 10, 15, 12, tzinfo=cst)
    )
    assert hit_10s is True and r_10s == "intraday_ttl_hit"

    hit_45s, r_45s = evaluate_live_cache_policy(
        260, "2026-12-01", synced_intraday, now_cst=datetime(2026, 12, 1, 10, 15, 45, tzinfo=cst)
    )
    assert hit_45s is False and r_45s == "intraday_live_refresh"

    # Morning snapshot at 10:15 should NOT block the first post-close sync at 16:00!
    hit_close_stale, r_close_stale = evaluate_live_cache_policy(
        260, "2026-12-01", synced_intraday, now_cst=datetime(2026, 12, 1, 16, 0, 0, tzinfo=cst)
    )
    assert hit_close_stale is False and r_close_stale == "post_close_needs_final_sync"

    # Once synced after 15:01 close, both evening and weekend loads hit local SQLite cache instantly
    synced_post_close = datetime(2026, 12, 1, 15, 10, 0, tzinfo=cst).astimezone(timezone.utc)
    hit_eve, r_eve = evaluate_live_cache_policy(
        260, "2026-12-01", synced_post_close, now_cst=datetime(2026, 12, 1, 20, 30, 0, tzinfo=cst)
    )
    assert hit_eve is True and r_eve == "post_close_cached"

    synced_fri_close = datetime(2026, 12, 4, 15, 15, 0, tzinfo=cst).astimezone(timezone.utc)
    hit_sat, r_sat = evaluate_live_cache_policy(
        260, "2026-12-04", synced_fri_close, now_cst=datetime(2026, 12, 5, 11, 0, 0, tzinfo=cst)
    )
    assert hit_sat is True and r_sat == "off_hours_up_to_date"
