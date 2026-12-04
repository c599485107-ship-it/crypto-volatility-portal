# -*- coding: utf-8 -*-
"""
2026 伦敦金 (PAXG/USDT) 波动率多章节长视频自动生成器
读取 cache.db 真实行情数据 -> 分段生成 AI 中文配音与动态图表 -> ffmpeg 无损拼接为长视频
"""

import os
import subprocess
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

from data_engine import analyze_daily_volatility, analyze_intraday

OUT_DIR = "video_output"
FINAL_MP4 = "2026_XAU_review_long.mp4"
VOICE = "zh-CN-YunxiNeural"
FPS = 24


def setup_fonts() -> None:
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def make_tts(text: str, mp3_path: str) -> float:
    subprocess.run(
        ["edge-tts", "--voice", VOICE, "--text", text, "--write-media", mp3_path],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dur_str = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp3_path]
    ).decode().strip()
    return max(3.0, float(dur_str))


def mux_audio_video(silent_mp4: str, mp3_path: str, out_mp4: str) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", silent_mp4, "-i", mp3_path,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-ar", "44100", "-ac", "2", "-shortest", out_mp4,
            "-loglevel", "error",
        ],
        check=True,
    )


def render_bar_segment(top_days, text: str, seg_idx: int) -> str:
    mp3 = os.path.join(OUT_DIR, f"voice_{seg_idx}.mp3")
    silent = os.path.join(OUT_DIR, f"silent_{seg_idx}.mp4")
    out = os.path.join(OUT_DIR, f"seg_{seg_idx}.mp4")

    dur = make_tts(text, mp3)
    frames = int(dur * FPS)

    dates = [d["date"][5:] for d in top_days][::-1]
    vals = [d["range_abs"] for d in top_days][::-1]

    fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=100, facecolor="#0f172a")
    ax.set_facecolor("#0f172a")
    ax.set_xlim(0, max(vals) * 1.18)
    ax.tick_params(colors="#cbd5e1", labelsize=13)
    for s in ax.spines.values():
        s.set_color("#334155")
    ax.set_title("2026 PAXG/USDT 年度单日振幅 Top 5（美元）", color="#f8fafc", fontsize=22, pad=18)
    bars = ax.barh(dates, [0] * len(vals), color="#38bdf8", height=0.55)

    def update(i):
        ratio = min(1.0, (i + 1) / max(1, int(frames * 0.65)))
        for b, v in zip(bars, vals):
            b.set_width(v * ratio)
        return bars

    FuncAnimation(fig, update, frames=frames, blit=False).save(silent, fps=FPS)
    plt.close(fig)
    mux_audio_video(silent, mp3, out)
    return out


def render_intraday_segment(date_str: str, title: str, text: str, seg_idx: int, color: str = "#f59e0b") -> str:
    mp3 = os.path.join(OUT_DIR, f"voice_{seg_idx}.mp3")
    silent = os.path.join(OUT_DIR, f"silent_{seg_idx}.mp4")
    out = os.path.join(OUT_DIR, f"seg_{seg_idx}.mp4")

    dur = make_tts(text, mp3)
    frames = int(dur * FPS)

    intra = analyze_intraday("PAXGUSDT", date_str, interval="15m")
    bars = intra.get("bars", [])
    closes = [b["close"] for b in bars]
    times = [b["time_local"] for b in bars]
    n = len(closes)

    fig, ax = plt.subplots(figsize=(12.8, 7.2), dpi=100, facecolor="#0f172a")
    ax.set_facecolor("#0f172a")
    ax.set_xlim(0, max(1, n - 1))
    ax.set_ylim(min(closes) * 0.997, max(closes) * 1.003)
    step = max(1, n // 8)
    ax.set_xticks(range(0, n, step))
    ax.set_xticklabels([times[k] for k in range(0, n, step)], color="#94a3b8", fontsize=11)
    ax.tick_params(axis="y", colors="#cbd5e1", labelsize=12)
    for s in ax.spines.values():
        s.set_color("#334155")
    ax.set_title(title, color="#f8fafc", fontsize=21, pad=18)
    line, = ax.plot([], [], color=color, linewidth=3)

    def update(i):
        idx = max(2, int((i + 1) / max(1, int(frames * 0.8)) * n))
        idx = min(n, idx)
        line.set_data(range(idx), closes[:idx])
        return (line,)

    FuncAnimation(fig, update, frames=frames, blit=False).save(silent, fps=FPS)
    plt.close(fig)
    mux_audio_video(silent, mp3, out)
    return out


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    setup_fonts()

    print("1/4 读取 2026 PAXGUSDT 波动率极值榜单...")
    vol = analyze_daily_volatility("PAXGUSDT", "2026-01-01", "2026-12-04", top_n=5)
    top = vol["top_range"]
    d1, d2 = top[0], top[1]

    segments = []
    print("2/4 渲染第 1 段：年度总览与 Top 5 榜单...")
    t0 = (
        f"2026年黄金波动率极值复盘。"
        f"全年共统计{vol['total_days']}个交易日，其中单日振幅最大的是{d1['date']}，"
        f"日内波动高达{d1['range_abs']:.0f}美元，振幅达到{d1['range_pct']:.2f}%。"
    )
    segments.append(render_bar_segment(top, t0, 0))

    print(f"3/4 渲染第 2 段：冠军日 {d1['date']} 15分钟穿透...")
    t1 = (
        f"我们先来看波动冠军日，{d1['date']}的15分钟级别盘面穿透。"
        f"当天最高冲至{d1['high']:.0f}美元，最低下探{d1['low']:.0f}美元，单日振幅{d1['range_abs']:.0f}美元，脉冲极为剧烈。"
    )
    segments.append(
        render_intraday_segment(d1["date"], f"第1名极值日：{d1['date']} · 15m 盘面脉冲", t1, 1, "#f59e0b")
    )

    print(f"4/4 渲染第 3 段：亚军日 {d2['date']} 15分钟穿透与总结...")
    t2 = (
        f"再看第二名，{d2['date']}，日内振幅同样达到{d2['range_abs']:.0f}美元，涨跌幅{d2['close_chg_pct']:.2f}%。"
        f"以上就是2026年黄金极值复盘的自动分段长视频演示，感谢观看。"
    )
    segments.append(
        render_intraday_segment(d2["date"], f"第2名极值日：{d2['date']} · 15m 盘面脉冲", t2, 2, "#34d399")
    )

    list_path = os.path.join(OUT_DIR, "concat_list.txt")
    with open(list_path, "w", encoding="utf-8") as f:
        for seg in segments:
            f.write(f"file '{os.path.basename(seg)}'\n")

    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path, "-c", "copy", FINAL_MP4, "-loglevel", "error"],
        check=True,
    )
    print(f"✅ 合成成功！长视频已生成：{os.path.abspath(FINAL_MP4)}")


if __name__ == "__main__":
    main()
