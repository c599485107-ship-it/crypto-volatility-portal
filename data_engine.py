# -*- coding: utf-8 -*-
"""
2026 加密货币波动率极值与 15 分钟 K 线数据引擎
主数据源：Binance Spot Public API（支持全年 1d 与任意历史日 15m K 线，免 Key）
备选数据源：Bybit V5 Public API / Gate.io V4 Spot Public API
本地缓存：SQLite (cache.db)
"""

import datetime
import json
import os
import sqlite3
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cache.db")


def _init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS kline_cache (
                source TEXT NOT NULL,
                symbol TEXT NOT NULL,
                interval TEXT NOT NULL,
                date_key TEXT NOT NULL,
                payload TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (source, symbol, interval, date_key)
            )
            """
        )
        conn.commit()


_init_db()


def _http_get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CryptoVolPortal/1.0"
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_symbol(symbol: str, source: str = "binance") -> str:
    s = symbol.strip().upper().replace("-", "").replace("_", "").replace("/", "")
    if source == "gate":
        if s.endswith("USDT"):
            return f"{s[:-4]}_USDT"
        if s.endswith("USDC"):
            return f"{s[:-4]}_USDC"
        return s
    return s


def _fetch_binance_klines(
    symbol: str, interval: str, start_ms: int, end_ms: int, limit: int = 1000
) -> List[Dict[str, Any]]:
    sym = normalize_symbol(symbol, "binance")
    all_rows: List[Dict[str, Any]] = []
    cur_start = start_ms
    hosts = ["https://api.binance.com", "https://data-api.binance.vision"]

    while cur_start < end_ms:
        raw = None
        last_err: Optional[Exception] = None
        for host in hosts:
            url = (
                f"{host}/api/v3/klines"
                f"?symbol={sym}&interval={interval}&startTime={cur_start}&endTime={end_ms}&limit={limit}"
            )
            try:
                raw = _http_get_json(url)
                break
            except Exception as exc:
                last_err = exc
        if raw is None:
            raise last_err if last_err else RuntimeError("Binance klines fetch failed")
        if not raw:
            break
        for k in raw:
            all_rows.append(
                {
                    "ts": int(k[0]),
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume": float(k[5]),
                    "quote_volume": float(k[7]),
                }
            )
        last_ts = int(raw[-1][0])
        if len(raw) < limit or last_ts <= cur_start:
            break
        cur_start = last_ts + 1
    return all_rows


def _fetch_bybit_klines(
    symbol: str, interval: str, start_ms: int, end_ms: int, limit: int = 1000
) -> List[Dict[str, Any]]:
    sym = normalize_symbol(symbol, "bybit")
    iv_map = {"1d": "D", "15m": "15", "1h": "60", "5m": "5"}
    iv = iv_map.get(interval, interval)
    url = (
        f"https://api.bybit.com/v5/market/kline"
        f"?category=spot&symbol={sym}&interval={iv}&start={start_ms}&end={end_ms}&limit={limit}"
    )
    resp = _http_get_json(url)
    items = resp.get("result", {}).get("list", [])
    rows = []
    for k in reversed(items):
        rows.append(
            {
                "ts": int(k[0]),
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "quote_volume": float(k[6]),
            }
        )
    return rows


def get_klines_cached(
    symbol: str,
    interval: str,
    start_date: str,
    end_date: str,
    source: str = "binance",
    force_refresh: bool = False,
) -> List[Dict[str, Any]]:
    """
    按 UTC 日期范围获取 K 线（start_date, end_date 均为 YYYY-MM-DD）。
    """
    sym = normalize_symbol(symbol, source)
    date_key = f"{start_date}_{end_date}"
    now_ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    today_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    ttl = 120 if end_date >= today_utc else 86400 * 30

    stale_payload: Optional[str] = None
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT payload, updated_at FROM kline_cache WHERE source=? AND symbol=? AND interval=? AND date_key=?",
            (source, sym, interval, date_key),
        ).fetchone()
        if row:
            stale_payload = row[0]
            if not force_refresh and (now_ts - row[1]) < ttl:
                return json.loads(stale_payload)

    dt_start = datetime.datetime.strptime(start_date, "%Y-%m-%d").replace(
        tzinfo=datetime.timezone.utc
    )
    dt_end = datetime.datetime.strptime(end_date, "%Y-%m-%d").replace(
        tzinfo=datetime.timezone.utc
    ) + datetime.timedelta(days=1) - datetime.timedelta(milliseconds=1)

    start_ms = int(dt_start.timestamp() * 1000)
    end_ms = int(dt_end.timestamp() * 1000)

    try:
        if source == "bybit":
            data = _fetch_bybit_klines(sym, interval, start_ms, end_ms)
        else:
            data = _fetch_binance_klines(sym, interval, start_ms, end_ms)
    except Exception:
        try:
            if source != "bybit":
                data = _fetch_bybit_klines(sym, interval, start_ms, end_ms)
            else:
                raise
        except Exception:
            if stale_payload is not None:
                return json.loads(stale_payload)
            raise

    if data:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO kline_cache (source, symbol, interval, date_key, payload, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (source, sym, interval, date_key, json.dumps(data), now_ts),
            )
            conn.commit()
    return data


def analyze_daily_volatility(
    symbol: str = "BTCUSDT",
    start_date: str = "2026-01-01",
    end_date: Optional[str] = None,
    top_n: int = 30,
    source: str = "binance",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    if not end_date:
        end_date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    # 多取前一天以计算首日收盘涨跌幅
    prev_start = (
        datetime.datetime.strptime(start_date, "%Y-%m-%d") - datetime.timedelta(days=1)
    ).strftime("%Y-%m-%d")
    klines = get_klines_cached(
        symbol, "1d", prev_start, end_date, source=source, force_refresh=force_refresh
    )

    daily_rows: List[Dict[str, Any]] = []
    for i, k in enumerate(klines):
        dt_str = datetime.datetime.fromtimestamp(
            k["ts"] / 1000, tz=datetime.timezone.utc
        ).strftime("%Y-%m-%d")
        if dt_str < start_date:
            continue
        prev_close = klines[i - 1]["close"] if i > 0 else k["open"]
        o, h, l, c = k["open"], k["high"], k["low"], k["close"]
        range_abs = h - l
        range_pct = (range_abs / o * 100.0) if o else 0.0
        close_chg_pct = ((c - prev_close) / prev_close * 100.0) if prev_close else 0.0
        open_close_diff = c - o
        open_close_pct = ((c - o) / o * 100.0) if o else 0.0

        daily_rows.append(
            {
                "date": dt_str,
                "ts": k["ts"],
                "open": o,
                "high": h,
                "low": l,
                "close": c,
                "prev_close": prev_close,
                "volume": k["volume"],
                "quote_volume": k["quote_volume"],
                "range_abs": round(range_abs, 2),
                "range_pct": round(range_pct, 4),
                "close_chg_pct": round(close_chg_pct, 4),
                "abs_close_chg_pct": round(abs(close_chg_pct), 4),
                "open_close_diff": round(open_close_diff, 2),
                "abs_open_close_diff": round(abs(open_close_diff), 2),
                "open_close_pct": round(open_close_pct, 4),
            }
        )

    top_range = sorted(daily_rows, key=lambda x: x["range_abs"], reverse=True)[:top_n]
    top_close = sorted(daily_rows, key=lambda x: x["abs_open_close_diff"], reverse=True)[:top_n]

    return {
        "symbol": normalize_symbol(symbol, "binance"),
        "source": source,
        "start_date": start_date,
        "end_date": end_date,
        "total_days": len(daily_rows),
        "top_range": top_range,
        "top_close": top_close,
        "all_days": daily_rows,
    }


def analyze_intraday(
    symbol: str = "PAXGUSDT",
    date_str: str = "2026-07-29",
    interval: str = "15m",
    tz_offset_hours: int = 8,
    source: str = "binance",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """
    获取指定 UTC 日期的 15m / 5m / 1m K 线，并提取盘面关键极值与脉冲窗口。
    """
    if interval not in ("15m", "5m", "1m"):
        interval = "15m"
    bars = get_klines_cached(
        symbol, interval, date_str, date_str, source=source, force_refresh=force_refresh
    )
    tz = datetime.timezone(datetime.timedelta(hours=tz_offset_hours))

    enriched: List[Dict[str, Any]] = []
    for b in bars:
        dt_local = datetime.datetime.fromtimestamp(b["ts"] / 1000, tz=tz)
        dt_utc = datetime.datetime.fromtimestamp(b["ts"] / 1000, tz=datetime.timezone.utc)
        bar_range_pct = ((b["high"] - b["low"]) / b["open"] * 100.0) if b["open"] else 0.0
        bar_chg_pct = ((b["close"] - b["open"]) / b["open"] * 100.0) if b["open"] else 0.0
        enriched.append(
            {
                **b,
                "time_local": dt_local.strftime("%m-%d %H:%M"),
                "time_utc": dt_utc.strftime("%H:%M"),
                "bar_range_pct": round(bar_range_pct, 4),
                "bar_chg_pct": round(bar_chg_pct, 4),
            }
        )

    summary: Dict[str, Any] = {}
    if enriched:
        day_open = enriched[0]["open"]
        day_close = enriched[-1]["close"]
        high_bar = max(enriched, key=lambda x: x["high"])
        low_bar = min(enriched, key=lambda x: x["low"])
        max_vol_bar = max(enriched, key=lambda x: x["quote_volume"])
        max_range_bar = max(enriched, key=lambda x: x["bar_range_pct"])
        total_qvol = sum(x["quote_volume"] for x in enriched)
        top_impulse_bars = sorted(
            enriched, key=lambda x: x["high"] - x["low"], reverse=True
        )[:5]
        summary = {
            "open": day_open,
            "close": day_close,
            "high": high_bar["high"],
            "high_time_local": high_bar["time_local"],
            "high_time_utc": high_bar["time_utc"],
            "low": low_bar["low"],
            "low_time_local": low_bar["time_local"],
            "low_time_utc": low_bar["time_utc"],
            "day_range_pct": round((high_bar["high"] - low_bar["low"]) / day_open * 100.0, 2),
            "day_oc_pct": round((day_close - day_open) / day_open * 100.0, 2),
            "max_15m_range_pct": round(max_range_bar["bar_range_pct"], 2),
            "max_15m_range_time_local": max_range_bar["time_local"],
            "max_15m_range_time_utc": max_range_bar["time_utc"],
            "max_15m_chg_pct": round(max_range_bar["bar_chg_pct"], 2),
            "max_15m_vol_usd": round(max_vol_bar["quote_volume"], 2),
            "max_15m_vol_time_local": max_vol_bar["time_local"],
            "total_quote_volume": round(total_qvol, 2),
            "bar_count": len(enriched),
            "top_impulse_bars": [
                {
                    "time_local": x["time_local"],
                    "range_abs": round(x["high"] - x["low"], 2),
                    "range_pct": round(x["bar_range_pct"], 2),
                    "chg_pct": round(x["bar_chg_pct"], 2),
                    "vol_m": round(x["quote_volume"] / 1e6, 2),
                }
                for x in top_impulse_bars
            ],
        }

    return {
        "symbol": normalize_symbol(symbol, "binance"),
        "date": date_str,
        "interval": interval,
        "tz_offset_hours": tz_offset_hours,
        "summary": summary,
        "bars": enriched,
    }


def analyze_intraday_15m(
    symbol: str = "PAXGUSDT",
    date_str: str = "2026-07-29",
    tz_offset_hours: int = 8,
    source: str = "binance",
    force_refresh: bool = False,
) -> Dict[str, Any]:
    return analyze_intraday(
        symbol=symbol,
        date_str=date_str,
        interval="15m",
        tz_offset_hours=tz_offset_hours,
        source=source,
        force_refresh=force_refresh,
    )


if __name__ == "__main__":
    res = analyze_daily_volatility("BTCUSDT", "2026-01-01", top_n=30)
    print(f"Total days: {res['total_days']} ({res['start_date']} ~ {res['end_date']})")
    print("=== TOP 30 RANGE ===")
    for idx, r in enumerate(res["top_range"], 1):
        print(
            f"{idx:2d}. {r['date']} | Range: {r['range_pct']:6.2f}% (${r['range_abs']:8,.1f}) | "
            f"O:{r['open']:8,.1f} H:{r['high']:8,.1f} L:{r['low']:8,.1f} C:{r['close']:8,.1f} | "
            f"CloseChg: {r['close_chg_pct']:+6.2f}%"
        )
    print("\n=== TOP 30 CLOSE CHG ===")
    for idx, r in enumerate(res["top_close"], 1):
        print(
            f"{idx:2d}. {r['date']} | CloseChg: {r['close_chg_pct']:+6.2f}% | "
            f"Range: {r['range_pct']:6.2f}% (${r['range_abs']:8,.1f}) | "
            f"PrevC:{r['prev_close']:8,.1f} -> C:{r['close']:8,.1f}"
        )
    print("\n=== 2026-07-29 15m SUMMARY ===")
    d729 = analyze_intraday_15m("BTCUSDT", "2026-07-29", tz_offset_hours=8)
    print(json.dumps(d729["summary"], indent=2, ensure_ascii=False))
