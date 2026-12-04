# -*- coding: utf-8 -*-
"""
2026 XAU 伦敦金 & 多资产波动率极值 · 15m/5m/1m 穿透与 AI 归因端口 (Web Portal Server)
端口：8765（可通过环境变量 PORT 覆盖）
"""

import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from data_engine import (
    DB_PATH,
    analyze_daily_volatility,
    analyze_intraday,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
PORT = int(os.environ.get("PORT", "8765"))

# 预置 2026 年 XAU 伦敦金前 30 大波动日 + 7.29 宏观与盘面复盘笔记
SEED_NOTES = {
    "2026-01-30": "【历史级暴跌 -10.13% / 振幅 $736.28】Trump 宣布提名前美联储理事 Kevin Warsh 出任美联储主席，市场瞬间逆转“货币贬值交易”，美元与美债收益率飙升；叠加多头极度拥挤与 CME 提高保证金引发连环强平，黄金从 $5,490 暴跌至 $4,754（白银单日暴跌超 30%）。",
    "2026-01-29": "【历史峰值见顶回落 / 振幅 $469.63】黄金冲高触及历史极值 $5,650.86 后遭遇巨量获利盘与高波动扫损，日内剧震 $469.63，收盘回落至 $5,479.54，为次日 1.30 暴跌埋下流动性脆弱伏笔。",
    "2026-01-28": "【抛物线主升浪 +6.71% / 振幅 $435.97】避险情绪与“去美元化/贬值交易”共振，买盘涌入推动金价单日暴涨 +$348.45（$5,193 → $5,541.45），创年初最大单日涨幅。",
    "2026-02-02": "【暴跌后深V洗盘 / 振幅 $431.27】1.30 历史崩盘后的首个周一，早盘下探 $4,463.73 引发抄底盘与空头回补，日内拉回至 $4,794.36（收涨 +0.84%），多空分歧极度剧烈。",
    "2026-03-03": "【三月流动性踩踏下跌 -4.06% / 振幅 $372.67】美联储维持高利率鹰派立场（年内零降息预期）推升 DXY 突破 100，叠加美股抛售引发机构追加保证金，流动性好的黄金遭无差别抛售（$5,360 → $5,142.55）。",
    "2026-03-23": "【中东外交反转深V / 振幅 $370.30】中东/伊朗局势升级引发早盘急跌至 $4,141.06，随后突发外交降温/暂缓打击能源设施消息，空头踩踏回补推动金价数小时内暴力拉回 $4,447.45。",
    "2026-02-06": "【恐慌后强力反弹 +5.16% / 振幅 $369.16】前日二次探底后，亚洲及欧美逢低买盘集中进场，金价从 $4,600.84 反弹至 $4,942.27（+$242.30），同步带动风险资产大幅回血。",
    "2026-02-05": "【二次探底杀跌 -6.58% / 振幅 $346.50】市场继续消化 Warsh 提名与强美元冲击，高杠杆多头再度遭清洗，金价从 $5,030.99 跌至 $4,699.98（-$331.01）。",
    "2026-03-19": "【三月鹰派抛压延续 -3.66% / 振幅 $344.42】美债实际收益率走高叠加大宗商品杠杆去化，金价冲高 $4,855.42 受阻后回落至 $4,652.38。",
    "2026-02-28": "【周末地缘避险冲高 / 振幅 $315.39 (周六)】传统休市时段受周末地缘消息刺激，链上黄金买盘一度将 PAXG 推高至 $5,600 附近，随后回落至 $5,369.78。",
    "2026-02-03": "【超跌修复 +3.51% / 振幅 $247.16】延续 2.02 止跌节奏，金价震荡上行收复 $4,962.85（+$168.48）。",
    "2026-02-04": "【$5,000 关口拉锯 / 振幅 $246.56】上冲 $5,118 遇阻回落至 $4,871.44，最终收于 $5,030.90，多空在整数关口激烈换手。",
    "2026-03-20": "【季末调仓与流动性收紧 -3.07% / 振幅 $242.39】机构季末风控降仓叠加强势美元压制，金价下探 $4,497.35 收于 $4,509.76。",
    "2026-03-24": "【反弹延续 +2.30% / 振幅 $235.53】延续 3.23 深V反转情绪，金价稳步回升至 $4,549.65。",
    "2026-04-02": "【复活节前获利回吐 -2.11% / 振幅 $232.57】节前流动性偏薄，金价从 $4,783.19 回落至 $4,668.14。",
    "2026-04-07": "【避险买盘回流 +3.56% / 振幅 $215.90】地缘与通胀对冲需求推动金价从 $4,596.24 拉升至 $4,809.74（+$165.94）。",
    "2026-03-31": "【季末空头回补 +3.88% / 振幅 $211.17】3 月暴跌收官日出现集中空头回补与季末配置买盘，金价从 $4,480.02 反弹至 $4,687.74（+$174.95）。",
    "2026-08-05": "【就业走弱预期爆发 +5.00% / 振幅 $208.69】美国就业放缓信号升温引发降息押注，金价单日大涨 +$203.93（$4,068.13 → $4,272.06）。",
    "2026-03-18": "【三月议息窗口承压 -3.28% / 振幅 $206.75】美联储高利率表态令无息黄金承压，从 $5,006.75 跌破 $4,830。",
    "2026-02-12": "【通胀数据冲击 -2.86% / 振幅 $206.27】美国通胀粘性超预期打击降息预期，金价从 $5,100.40 回落至 $4,928.02。",
    "2026-01-27": "【冲顶前加速突破 +2.67% / 振幅 $206.12】突破 $5,200 大关收于 $5,192.99，开启 1 月底加速赶顶行情。",
    "2026-02-17": "【高位震荡回落 -2.64% / 振幅 $205.76】$5,000 关口反复测试未果，回落至 $4,866.71。",
    "2026-06-11": "【六月宏观数据剧震反转 +4.02% / 振幅 $200.34】前日大跌后迅速收复失地，单日反弹 +$163.27 至 $4,215.12。",
    "2026-06-10": "【六月CPI/利率预期冲击 -3.94% / 振幅 $197.40】紧缩预期升温导致金价单日下挫 -$166.18，跌至 $4,052.10。",
    "2026-08-19": "【美债回购翻倍引爆财政主导行情 +3.71% / 振幅 $191.38】美国财政部将长债回购规模从 $20B 翻倍至 $40B 压制30年美债收益率，引爆“财政主导与货币贬值”交易，金价大涨 +$160.74 逼近 $4,518。",
    "2026-01-22": "【突破 $4,900 关口 +3.75% / 振幅 $191.20】一月主升浪关键突破日，单日拉升 +$179.93 收于 $4,979.98。",
    "2026-01-31": "【暴跌后周末余震 -1.72% / 振幅 $191.03 (周六)】1.30 崩盘后的周末惯性承压，下探至 $4,839.88。",
    "2026-02-01": "【周末流动性筑底 -1.77% / 振幅 $187.00 (周日)】继续下探至 $4,754.40，完成 2.02 反弹前的最后洗盘。",
    "2026-03-02": "【三月首日冲高回落 -1.41% / 振幅 $184.43】触及 $5,436.60 后遇阻回落至 $5,360.01。",
    "2026-03-26": "【反弹遇阻回吐 -2.02% / 振幅 $184.04】冲高 $4,545.11 后获利回吐，收于 $4,411.60。",
    "2026-07-29": "【7月 FOMC 议息夜 +1.48% / 振幅 $111.29】美联储主席 Warsh 主持会议以 9:3 维持利率在 3.50%-3.75%（3人投反对票主张加息25bp），声明强调地缘与能源通胀粘性；北京时间 07-30 02:00 决议落地瞬间放量拉升，全天最大单根 15m 振幅与成交额均精准落于 02:00。",
    "2026-02-20": "【避险买盘回暖 +2.37% / 振幅 $126.34】重返 $5,100 上方收于 $5,116.08（+$118.38）。",
    "2026-02-13": "【CPI后逢低买盘 +2.38% / 振幅 $131.66】迅速收复前日跌幅，重回 $5,045.26。",
    "2026-11-04": "【十一月波动放大 +2.93% / 振幅 $138.80】从 $3,945.98 反弹至 $4,061.47（+$115.49）。",
    "2026-11-19": "【十一月避险消退回调 -3.64% / 振幅 $168.09】跌破 $3,700 关口下探至 $3,584.45，收于 $3,600.49。",
    "2026-08-28": "【月末获利了结 -2.72% / 振幅 $176.44】8 月大涨后月末集中兑现利润，从 $4,586.61 回落至 $4,461.92。",
    "2026-01-20": "【一月加速起涨 +2.62% / 振幅 $164.23】突破 $4,800 整数关口收于 $4,806.70。",
    "2026-09-28": "【季末美元反弹压制 -2.80% / 振幅 $136.45】从 $4,258.53 回落至 $4,139.20。",
    "2026-02-18": "【震荡筑底反弹 +2.33% / 振幅 $148.04】从 $4,866.71 拉回 $4,979.96。",
    "2026-09-01": "【九月首日惯性下挫 -2.54% / 振幅 $125.54】延续 8 月底抛压跌至 $4,337.89。",
    "2026-10-30": "【十月末破位下行 -2.81% / 振幅 $132.17】跌破 $4,000 心理关口收于 $3,901.71。",
}


def _init_notes_table() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS event_notes (
                date_key TEXT NOT NULL,
                symbol TEXT NOT NULL,
                note TEXT NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (date_key, symbol)
            )
            """
        )
        for dt_key, note_text in SEED_NOTES.items():
            conn.execute(
                "INSERT OR IGNORE INTO event_notes (date_key, symbol, note) VALUES (?, ?, ?)",
                (dt_key, "ALL", note_text),
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                date_key TEXT NOT NULL,
                interval TEXT NOT NULL,
                time_local TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                mode TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


_init_notes_table()


def _build_local_ai_answer(
    symbol: str, date_str: str, interval: str, tz: int, question: str, note: str, intraday: dict, bar_info: dict = None
) -> str:
    s = intraday.get("summary") or {}
    if not s:
        return f"暂无 {symbol} 在 {date_str} 的日内数据，请先确认日期或刷新行情。"

    impulse = s.get("top_impulse_bars", [])
    top1 = impulse[0] if impulse else {}
    top2 = impulse[1] if len(impulse) > 1 else {}

    target_bar = bar_info or top1
    t_str = target_bar.get("time_local", "")
    session_hint = "全天常规时段"
    if t_str and " " in t_str:
        hh = int(t_str.split(" ")[1].split(":")[0])
        if 1 <= hh < 6:
            session_hint = "美东下午至 FOMC/美联储核心窗口（北京时间凌晨 01:00-06:00）"
        elif 20 <= hh <= 23 or hh == 0:
            session_hint = "欧美盘重叠与美国宏观数据发布窗口（北京时间 20:00-00:30）"
        elif 14 <= hh < 20:
            session_hint = "伦敦开盘至美盘前过渡时段（北京时间 14:00-20:00）"
        else:
            session_hint = "亚盘流动性时段（北京时间 08:00-14:00）"

    lines = [
        f"### 🤖 {symbol} · {date_str} ({interval}) 盘面与归因诊断",
        f"**您的问题**：{question}",
        "",
        f"**1. 当日整体结构**：开盘 `${s['open']:,.2f}` → 收盘 `${s['close']:,.2f}`（开收差 `{s['close'] - s['open']:+.2f}` / `{s['day_oc_pct']:+.2f}%`），日内最高 `${s['high']:,.2f}`（{s['high_time_local']}），最低 `${s['low']:,.2f}`（{s['low_time_local']}），全天振幅 **`{s['day_range_pct']}%`**（`${s['high'] - s['low']:,.2f}`）。",
        "",
    ]
    if bar_info:
        rng = bar_info.get("high", 0) - bar_info.get("low", 0)
        lines.append(
            f"**2. 选中 K 线精准剖析 ({bar_info.get('time_local')})**：处于 **{session_hint}**——开 `${bar_info.get('open',0):,.2f}`、高 `${bar_info.get('high',0):,.2f}`、低 `${bar_info.get('low',0):,.2f}`、收 `${bar_info.get('close',0):,.2f}`，单根波动区间 **`${rng:,.2f}` ({bar_info.get('bar_range_pct',0):.2f}%)**，实体涨跌 `{bar_info.get('bar_chg_pct',0):+.2f}%`，成交额 `${bar_info.get('quote_volume',0)/1e6:.2f}M`。"
        )
    else:
        lines.append(
            f"**2. 最大波动脉冲定位**：最强单根 `{interval}` 脉冲出现在 **`{top1.get('time_local', '-')}` (UTC+{tz})**，属于 **{session_hint}**——单根振幅达 **`${top1.get('range_abs', 0):,.2f}` ({top1.get('range_pct', 0)}%)**，实体涨跌 `{top1.get('chg_pct', 0):+.2f}%`，成交额 `${top1.get('vol_m', 0):.2f}M`。"
        )
        if top2:
            lines.append(
                f"次强脉冲出现在 **`{top2.get('time_local', '-')}`**（振幅 `${top2.get('range_abs', 0):,.2f}` / `{top2.get('range_pct', 0)}%`，成交额 `${top2.get('vol_m', 0):.2f}M`）。"
            )
    if note:
        lines.extend(["", f"**3. 关联宏观/事件归因**：{note}"])
    else:
        lines.extend(["", "**3. 关联宏观/事件归因**：当前日期暂无预置宏观笔记，可在下方笔记区补充，或点击顶部「⚙ 模型设置」配置大模型 API 获取深度分析。"])
    return "\n".join(lines)


def _call_external_llm(
    api_key: str, base_url: str, model: str, symbol: str, date_str: str, interval: str, tz: int, question: str, note: str, intraday: dict, bar_info: dict = None
) -> str:
    url = (base_url.rstrip("/") or "https://api.openai.com/v1") + "/chat/completions"
    s = intraday.get("summary") or {}
    bar_ctx = f"\n用户双击选中的单根K线：{json.dumps(bar_info, ensure_ascii=False)}" if bar_info else ""
    prompt = (
        f"你是一位资深黄金与多资产量化交易员。请结合以下精确行情数据与事件背景，用中文简练、专业地回答用户的提问。\n"
        f"标的：{symbol} | 日期：{date_str} (UTC{tz:+d}) | 周期：{interval}\n"
        f"日线汇总：{json.dumps(s, ensure_ascii=False)}{bar_ctx}\n"
        f"已有事件笔记：{note or '无'}\n"
        f"用户问题：{question}"
    )
    body = json.dumps(
        {
            "model": model or "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return res["choices"][0]["message"]["content"]


class PortalHandler(BaseHTTPRequestHandler):
    server_version = "CryptoVolPortal/1.2"

    def log_message(self, format: str, *args) -> None:
        pass

    def _send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, filepath: str, content_type: str) -> None:
        if not os.path.isfile(filepath):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        with open(filepath, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._send_file(
                os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8"
            )
            return

        if path == "/api/health":
            self._send_json({"ok": True, "service": "CryptoVolPortal", "port": PORT})
            return

        if path == "/api/volatility":
            try:
                symbol = qs.get("symbol", ["PAXGUSDT"])[0]
                start_date = qs.get("start", ["2026-01-01"])[0]
                end_date = qs.get("end", [""])[0] or None
                top_n = int(qs.get("top", ["30"])[0])
                source = qs.get("source", ["binance"])[0]
                refresh = qs.get("refresh", ["0"])[0] == "1"
                data = analyze_daily_volatility(
                    symbol=symbol,
                    start_date=start_date,
                    end_date=end_date,
                    top_n=top_n,
                    source=source,
                    force_refresh=refresh,
                )
                self._send_json({"ok": True, "data": data})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if path in ("/api/intraday", "/api/intraday15m"):
            try:
                symbol = qs.get("symbol", ["PAXGUSDT"])[0]
                date_str = qs.get("date", ["2026-07-29"])[0]
                interval = qs.get("interval", ["15m"])[0]
                tz = int(qs.get("tz", ["8"])[0])
                source = qs.get("source", ["binance"])[0]
                refresh = qs.get("refresh", ["0"])[0] == "1"
                data = analyze_intraday(
                    symbol=symbol,
                    date_str=date_str,
                    interval=interval,
                    tz_offset_hours=tz,
                    source=source,
                    force_refresh=refresh,
                )
                self._send_json({"ok": True, "data": data})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if path == "/api/notes":
            date_str = qs.get("date", [""])[0]
            symbol = qs.get("symbol", ["PAXGUSDT"])[0].upper()
            with sqlite3.connect(DB_PATH) as conn:
                if date_str:
                    rows = conn.execute(
                        "SELECT date_key, symbol, note, updated_at FROM event_notes WHERE date_key=? AND (symbol=? OR symbol='ALL') ORDER BY CASE WHEN symbol='ALL' THEN 1 ELSE 0 END",
                        (date_str, symbol),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT date_key, symbol, note, updated_at FROM event_notes ORDER BY date_key DESC"
                    ).fetchall()
            items = [
                {"date": r[0], "symbol": r[1], "note": r[2], "updated_at": r[3]}
                for r in rows
            ]
            self._send_json({"ok": True, "notes": items})
            return

        if path == "/api/ai_history":
            symbol = qs.get("symbol", ["PAXGUSDT"])[0].upper()
            date_str = qs.get("date", [""])[0]
            with sqlite3.connect(DB_PATH) as conn:
                if date_str:
                    rows = conn.execute(
                        "SELECT id, symbol, date_key, interval, time_local, question, answer, mode, created_at FROM ai_history WHERE symbol=? AND date_key=? ORDER BY id DESC",
                        (symbol, date_str),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT id, symbol, date_key, interval, time_local, question, answer, mode, created_at FROM ai_history WHERE symbol=? ORDER BY id DESC LIMIT 50",
                        (symbol,),
                    ).fetchall()
            items = [
                {
                    "id": r[0], "symbol": r[1], "date": r[2], "interval": r[3],
                    "time_local": r[4], "question": r[5], "answer": r[6],
                    "mode": r[7], "created_at": r[8],
                }
                for r in rows
            ]
            self._send_json({"ok": True, "history": items})
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"

        if parsed.path == "/api/notes":
            try:
                payload = json.loads(raw)
                date_str = payload.get("date", "").strip()
                symbol = payload.get("symbol", "ALL").strip().upper() or "ALL"
                note = payload.get("note", "").strip()
                if not date_str:
                    self._send_json({"ok": False, "error": "Missing date"}, status=400)
                    return
                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO event_notes (date_key, symbol, note, updated_at)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                        """,
                        (date_str, symbol, note),
                    )
                    conn.commit()
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/ai_models":
            try:
                payload = json.loads(raw)
                base_url = (payload.get("base_url", "") or "https://api.openai.com/v1").rstrip("/")
                api_key = payload.get("api_key", "").strip()
                req = urllib.request.Request(
                    f"{base_url}/models",
                    headers={"Authorization": f"Bearer {api_key}"} if api_key else {},
                    method="GET",
                )
                with urllib.request.urlopen(req, timeout=12) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                models = [m.get("id") for m in res.get("data", []) if m.get("id")]
                self._send_json({"ok": True, "models": sorted(models)})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        if parsed.path == "/api/ai_ask":
            try:
                payload = json.loads(raw)
                symbol = payload.get("symbol", "PAXGUSDT")
                date_str = payload.get("date", "2026-07-29")
                interval = payload.get("interval", "15m")
                tz = int(payload.get("tz", 8))
                question = payload.get("question", "为什么这一天波动这么大？").strip()
                bar_info = payload.get("bar_info")
                api_key = payload.get("api_key", "").strip() or os.environ.get("OPENAI_API_KEY", "")
                base_url = payload.get("base_url", "").strip() or os.environ.get("OPENAI_BASE_URL", "")
                model = payload.get("model", "").strip() or os.environ.get("AI_MODEL", "")

                intraday = analyze_intraday(symbol=symbol, date_str=date_str, interval=interval, tz_offset_hours=tz)
                with sqlite3.connect(DB_PATH) as conn:
                    row = conn.execute(
                        "SELECT note FROM event_notes WHERE date_key=? AND (symbol=? OR symbol='ALL') ORDER BY CASE WHEN symbol='ALL' THEN 1 ELSE 0 END LIMIT 1",
                        (date_str, symbol.upper()),
                    ).fetchone()
                note = row[0] if row else ""

                if api_key or (base_url and "127.0.0.1" in base_url):
                    try:
                        ans = _call_external_llm(api_key, base_url, model, symbol, date_str, interval, tz, question, note, intraday, bar_info)
                        mode = f"llm ({model or 'gpt-4o-mini'})"
                    except Exception as llm_err:
                        ans = f"⚠️ 外部 AI 接口调用失败（{llm_err}），已自动降级为内置定量归因：\n\n" + _build_local_ai_answer(symbol, date_str, interval, tz, question, note, intraday, bar_info)
                        mode = "builtin-fallback"
                else:
                    ans = _build_local_ai_answer(symbol, date_str, interval, tz, question, note, intraday, bar_info)
                    mode = "builtin"

                t_local = (bar_info or {}).get("time_local", "整天")
                with sqlite3.connect(DB_PATH) as conn:
                    conn.execute(
                        """
                        INSERT INTO ai_history (symbol, date_key, interval, time_local, question, answer, mode)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (symbol.upper(), date_str, interval, t_local, question, ans, mode),
                    )
                    conn.commit()

                self._send_json({"ok": True, "answer": ans, "mode": mode})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, status=500)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), PortalHandler)
    print(f"CryptoVolPortal listening on http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
