"""High-DPI Arabic-shaped matplotlib PNG chart generator for DOCX and PPTX exports."""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    _HAS_AR = True
except Exception:
    _HAS_AR = False


def ar(text: str, lang: str = "ar") -> str:
    """Shape & reorder Arabic text cleanly for matplotlib rendering."""
    if not text:
        return ""
    if lang == "en" or not _HAS_AR:
        return str(text)
    if any("\u0600" <= ch <= "\u06FF" for ch in text):
        try:
            return get_display(arabic_reshaper.reshape(str(text)))
        except Exception:
            return str(text)
    return str(text)


def _setup_style():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "#FFFFFF",
        "axes.facecolor": "#FFFFFF",
    })


def generate_all_charts(
    analytics: dict[str, Any],
    out_dir: Path,
    palette: dict[str, Any],
    lang: str = "ar",
) -> dict[str, Path]:
    """Render high-DPI PNG charts to out_dir and return {chart_key: Path}."""
    _setup_style()
    out_dir.mkdir(parents=True, exist_ok=True)
    primary = palette["primary"]
    secondary = palette["secondary"]
    accent = palette["accent"]
    series = palette["series"]
    daily = analytics.get("daily", [])
    paths: dict[str, Path] = {}

    # 1. Daily Publishing Volume
    if daily:
        fig, ax = plt.subplots(figsize=(7.6, 3.0), dpi=220)
        xs = np.arange(len(daily))
        vals = [d["posts"] for d in daily]
        peak_i = int(np.argmax(vals)) if vals else 0
        colors = [accent if (i == peak_i and v > 0) else primary for i, v in enumerate(vals)]
        ax.bar(xs, vals, color=colors, width=0.68, zorder=3)
        avg_v = sum(vals) / max(len(vals), 1)
        if avg_v > 0:
            ax.axhline(avg_v, color="#64748B", linestyle="--", linewidth=1.1, zorder=2)
        ax.set_title(ar("وتيرة النشر اليومي" if lang == "ar" else "Daily Publishing Volume", lang), fontsize=12, fontweight="bold", color="#0F172A", pad=10)
        step = 1 if len(daily) <= 12 else (2 if len(daily) <= 24 else 4)
        ax.set_xticks(xs[::step])
        ax.set_xticklabels([daily[i]["date"][5:] for i in xs[::step]], fontsize=8, color="#475569", rotation=20)
        ax.tick_params(axis="y", labelsize=8.5, colors="#475569")
        ax.grid(axis="y", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax.set_ylim(bottom=0)
        fig.tight_layout()
        p = out_dir / "daily_posts.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["daily_posts"] = p

    # 2. Daily Views Trend
    if daily and max(d["views"] for d in daily) > 0:
        fig, ax = plt.subplots(figsize=(7.6, 3.0), dpi=220)
        xs = np.arange(len(daily))
        vals = [d["views"] for d in daily]
        ax.fill_between(xs, vals, color=primary, alpha=0.14, zorder=2)
        ax.plot(xs, vals, color=primary, linewidth=2.2, marker="o", markersize=4, zorder=3)
        peak_i = int(np.argmax(vals))
        ax.scatter([peak_i], [vals[peak_i]], color=accent, s=55, zorder=4)
        ax.annotate(
            f"{vals[peak_i]:,}",
            (peak_i, vals[peak_i]),
            textcoords="offset points",
            xytext=(0, 8),
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color=accent,
        )
        ax.set_title(ar("المشاهدات اليومية" if lang == "ar" else "Daily Views Trend", lang), fontsize=12, fontweight="bold", color="#0F172A", pad=10)
        step = 1 if len(daily) <= 12 else (2 if len(daily) <= 24 else 4)
        ax.set_xticks(xs[::step])
        ax.set_xticklabels([daily[i]["date"][5:] for i in xs[::step]], fontsize=8, color="#475569", rotation=20)
        ax.tick_params(axis="y", labelsize=8.5, colors="#475569")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K" if x >= 1000 else f"{int(x)}"))
        ax.grid(axis="y", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax.set_ylim(bottom=0, top=max(vals) * 1.18)
        fig.tight_layout()
        p = out_dir / "daily_views.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["daily_views"] = p

    # 3. Format Share & Avg Performance
    formats = analytics.get("formats", [])
    if formats:
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.0), dpi=220)
        type_ar = {"reel": "ريلز", "video": "فيديو", "photo": "صور", "carousel": "كاروسيل", "text": "نصوص", "audio": "صوت"}
        labels = [ar(type_ar.get(f["type"], f["type"]) if lang == "ar" else f["type"].title(), lang) for f in formats]
        counts = [f["count"] for f in formats]
        bar_colors = [series[i % len(series)] for i in range(len(formats))]
        ax1.barh(labels[::-1], counts[::-1], color=bar_colors[::-1], height=0.58, zorder=3)
        ax1.set_title(ar("عدد المنشورات حسب النوع" if lang == "ar" else "Posts by Format", lang), fontsize=10.5, fontweight="bold", color="#0F172A")
        ax1.grid(axis="x", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax1.tick_params(labelsize=8.5, colors="#334155")

        has_views = any(f["avg_views"] > 0 for f in formats)
        metric_vals = [f["avg_views"] if has_views else f["avg_interactions"] for f in formats]
        ax2.barh(labels[::-1], metric_vals[::-1], color=bar_colors[::-1], height=0.58, zorder=3)
        t2 = ("متوسط المشاهدات حسب النوع" if lang == "ar" else "Avg Views per Format") if has_views else ("متوسط التفاعل حسب النوع" if lang == "ar" else "Avg Interactions per Format")
        ax2.set_title(ar(t2, lang), fontsize=10.5, fontweight="bold", color="#0F172A")
        ax2.grid(axis="x", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax2.tick_params(labelsize=8.5, colors="#334155")
        ax2.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x/1000:.0f}K" if x >= 1000 else f"{int(x)}"))

        fig.tight_layout()
        p = out_dir / "formats.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["formats"] = p

    # 4. Daily Engagement (Likes/Reactions & Comments stacked subplots — NO dual axis)
    if daily and (any(d["likes"] + d["reactions"] > 0 for d in daily) or any(d["comments"] > 0 for d in daily)):
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.6, 3.6), dpi=220, sharex=True)
        xs = np.arange(len(daily))
        lr = [d["likes"] + d["reactions"] for d in daily]
        cm = [d["comments"] for d in daily]
        ax1.bar(xs, lr, color=secondary, width=0.65, zorder=3)
        ax1.set_title(ar("الإعجابات والتفاعلات اليومية" if lang == "ar" else "Daily Likes & Reactions", lang), fontsize=10, fontweight="bold", color="#0F172A")
        ax1.grid(axis="y", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax1.tick_params(axis="y", labelsize=8, colors="#475569")

        ax2.bar(xs, cm, color=accent, width=0.65, zorder=3)
        ax2.set_title(ar("التعليقات اليومية" if lang == "ar" else "Daily Comments", lang), fontsize=10, fontweight="bold", color="#0F172A")
        ax2.grid(axis="y", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax2.tick_params(axis="y", labelsize=8, colors="#475569")
        step = 1 if len(daily) <= 12 else (2 if len(daily) <= 24 else 4)
        ax2.set_xticks(xs[::step])
        ax2.set_xticklabels([daily[i]["date"][5:] for i in xs[::step]], fontsize=8, color="#475569", rotation=20)
        fig.tight_layout()
        p = out_dir / "engagement.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["engagement"] = p

    # 5. Heatmap
    hm = analytics.get("heatmap", {})
    counts = hm.get("counts", [])
    if counts and hm.get("max_count", 0) > 0:
        fig, ax = plt.subplots(figsize=(7.6, 2.7), dpi=220)
        mat = np.array(counts)
        cmap = matplotlib.colors.LinearSegmentedColormap.from_list("brand", ["#F1F5F9", primary])
        ax.imshow(mat, aspect="auto", cmap=cmap)
        days_lbl = ["إثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة", "سبت", "أحد"] if lang == "ar" else ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        ax.set_yticks(np.arange(7))
        ax.set_yticklabels([ar(d, lang) for d in days_lbl], fontsize=8.5, color="#334155")
        ax.set_xticks(np.arange(0, 24, 2))
        ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 2)], fontsize=8, color="#475569")
        ax.set_title(ar("خريطة أوقات النشر (اليوم × الساعة)" if lang == "ar" else "Publishing Schedule Heatmap (Day × Hour)", lang), fontsize=11, fontweight="bold", color="#0F172A", pad=8)
        fig.tight_layout()
        p = out_dir / "heatmap.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["heatmap"] = p

    # 6. Top Hashtags
    hashtags = analytics.get("hashtags", [])[:12]
    if hashtags:
        fig, ax = plt.subplots(figsize=(7.6, max(2.6, 0.32 * len(hashtags) + 0.9)), dpi=220)
        labels = [ar(h["tag"], lang) for h in hashtags][::-1]
        vals = [h["count"] for h in hashtags][::-1]
        ax.barh(labels, vals, color=secondary, height=0.6, zorder=3)
        ax.set_title(ar("أبرز الوسوم المستخدمة" if lang == "ar" else "Top Hashtags", lang), fontsize=11, fontweight="bold", color="#0F172A", pad=8)
        ax.grid(axis="x", color="#E2E8F0", linewidth=0.7, zorder=0)
        ax.tick_params(labelsize=8.5, colors="#334155")
        fig.tight_layout()
        p = out_dir / "hashtags.png"
        fig.savefig(p, dpi=220, facecolor="#FFFFFF")
        plt.close(fig)
        paths["hashtags"] = p

    return paths
