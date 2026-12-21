"""Pure-Python crisp vector SVG chart generators (perceptually honest, 0-baseline, CVD-safe)."""
from __future__ import annotations

import html
from typing import Any

from pipeline.text_normalize import format_compact

TYPE_LABELS = {
    "reel": {"en": "Reels", "ar": "ريلز"},
    "video": {"en": "Videos", "ar": "فيديو"},
    "photo": {"en": "Photos", "ar": "صور"},
    "carousel": {"en": "Carousels", "ar": "كاروسيل"},
    "text": {"en": "Text", "ar": "نصوص"},
    "audio": {"en": "Audio", "ar": "صوت"},
}

DAYS_SHORT = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "ar": ["إثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة", "سبت", "أحد"],
}


def _esc(s: Any) -> str:
    return html.escape(str(s or ""))


def _short_date(dk: str) -> str:
    return dk[5:] if len(dk) >= 10 else dk


def _nice_max(val: float) -> float:
    if val <= 0:
        return 10.0
    import math
    exp = math.floor(math.log10(val))
    frac = val / (10 ** exp)
    if frac <= 1:
        nice = 1
    elif frac <= 2:
        nice = 2
    elif frac <= 2.5:
        nice = 2.5
    elif frac <= 5:
        nice = 5
    else:
        nice = 10
    return nice * (10 ** exp)


def svg_daily_posts_bar(daily: list[dict[str, Any]], primary: str, accent: str, lang: str = "ar") -> str:
    """Vertical bar chart of daily publishing volume with peak highlight & avg line."""
    if not daily:
        return ""
    w, h = 680, 230
    pad_l, pad_r, pad_t, pad_b = 46, 20, 28, 42
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    vals = [d["posts"] for d in daily]
    max_v = _nice_max(max(vals))
    avg_v = sum(vals) / len(vals) if vals else 0
    peak_idx = vals.index(max(vals)) if vals else -1

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Daily publishing volume">']
    # Gridlines & y ticks
    for i in range(5):
        frac = i / 4
        y = pad_t + ch - frac * ch
        yv = max_v * frac
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#E2E8F0" stroke-width="1"/>')
        lbl = f"{int(round(yv))}"
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10" fill="#64748B">{lbl}</text>')

    # Bars
    n = len(daily)
    step = cw / max(n, 1)
    bw = max(4.0, min(28.0, step * 0.66))
    label_every = 1 if n <= 12 else (2 if n <= 24 else 4)
    for i, d in enumerate(daily):
        bh = (d["posts"] / max_v) * ch if max_v > 0 else 0
        x = pad_l + i * step + (step - bw) / 2
        y = pad_t + ch - bh
        color = accent if i == peak_idx and d["posts"] > 0 else primary
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(bh, 0):.1f}" rx="3" fill="{color}">'
            f'<title>{_esc(d["date"])}: {d["posts"]}</title></rect>'
        )
        if d["posts"] > 0 and (n <= 18 or i == peak_idx):
            parts.append(f'<text x="{x + bw / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" font-size="9.5" font-weight="600" fill="{color}">{d["posts"]}</text>')
        if i % label_every == 0 or i == n - 1:
            parts.append(f'<text x="{x + bw / 2:.1f}" y="{pad_t + ch + 16:.1f}" text-anchor="middle" font-size="9.5" fill="#64748B">{_short_date(d["date"])}</text>')

    # Avg dashed line (white pill behind label so it never overlaps tall bars)
    if avg_v > 0:
        ay = pad_t + ch - (avg_v / max_v) * ch
        avg_lbl = f"متوسط {avg_v:.1f}" if lang == "ar" else f"Avg {avg_v:.1f}"
        parts.append(f'<line x1="{pad_l}" y1="{ay:.1f}" x2="{w - pad_r}" y2="{ay:.1f}" stroke="#64748B" stroke-width="1.2" stroke-dasharray="4,3"/>')
        parts.append(f'<rect x="{pad_l + 4}" y="{ay - 17:.1f}" width="64" height="14" rx="4" fill="#FFFFFF" fill-opacity="0.92"/>')
        parts.append(f'<text x="{pad_l + 36}" y="{ay - 6.5:.1f}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#475569">{_esc(avg_lbl)}</text>')

    parts.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#94A3B8" stroke-width="1"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_daily_views_area(daily: list[dict[str, Any]], primary: str, accent: str, lang: str = "ar") -> str:
    """Area + line chart of daily reach/views with peak callout."""
    vals = [d["views"] for d in daily]
    if not daily or max(vals) == 0:
        return ""
    w, h = 680, 230
    pad_l, pad_r, pad_t, pad_b = 58, 22, 30, 42
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    max_v = _nice_max(max(vals))
    n = len(daily)
    step = cw / max(n - 1, 1)

    pts = []
    for i, d in enumerate(daily):
        x = pad_l + (i * step if n > 1 else cw / 2)
        y = pad_t + ch - (d["views"] / max_v) * ch
        pts.append((x, y, d))

    line_d = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y, _) in enumerate(pts))
    area_d = f"M{pts[0][0]:.1f},{pad_t + ch:.1f} " + " ".join(f"L{x:.1f},{y:.1f}" for x, y, _ in pts) + f" L{pts[-1][0]:.1f},{pad_t + ch:.1f} Z"
    peak_i = vals.index(max(vals))
    px, py, pd = pts[peak_i]

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Daily views trend">']
    for i in range(5):
        frac = i / 4
        y = pad_t + ch - frac * ch
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#E2E8F0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10" fill="#64748B">{format_compact(max_v * frac)}</text>')

    parts.append(f'<path d="{area_d}" fill="{primary}" fill-opacity="0.14"/>')
    parts.append(f'<path d="{line_d}" fill="none" stroke="{primary}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')

    label_every = 1 if n <= 12 else (2 if n <= 24 else 4)
    for i, (x, y, d) in enumerate(pts):
        dot_r = 5 if i == peak_i else 2.8
        dot_c = accent if i == peak_i else primary
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{dot_r}" fill="{dot_c}" stroke="#FFFFFF" stroke-width="1.2">'
            f'<title>{_esc(d["date"])}: {d["views"]:,}</title></circle>'
        )
        if i % label_every == 0 or i == n - 1:
            parts.append(f'<text x="{x:.1f}" y="{pad_t + ch + 16:.1f}" text-anchor="middle" font-size="9.5" fill="#64748B">{_short_date(d["date"])}</text>')

    # Peak annotation badge
    anchor = "end" if px > w * 0.72 else ("start" if px < w * 0.25 else "middle")
    tx = px - 8 if anchor == "end" else (px + 8 if anchor == "start" else px)
    parts.append(
        f'<text x="{tx:.1f}" y="{max(14, py - 10):.1f}" text-anchor="{anchor}" font-size="10" font-weight="700" fill="{accent}">'
        f'{format_compact(pd["views"])} ({_short_date(pd["date"])})</text>'
    )
    parts.append(f'<line x1="{pad_l}" y1="{pad_t + ch}" x2="{w - pad_r}" y2="{pad_t + ch}" stroke="#94A3B8" stroke-width="1"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_daily_engagement_small_multiples(daily: list[dict[str, Any]], primary: str, secondary: str, accent: str, lang: str = "ar") -> str:
    """Two aligned small-multiple bar charts (Likes+Reactions vs Comments) — avoids dual y-axes."""
    if not daily:
        return ""
    likes_vals = [d["likes"] + d["reactions"] for d in daily]
    cmt_vals = [d["comments"] for d in daily]
    if max(likes_vals, default=0) == 0 and max(cmt_vals, default=0) == 0:
        return ""

    t1 = "الإعجابات والتفاعلات اليومية" if lang == "ar" else "Daily Likes & Reactions"
    t2 = "التعليقات اليومية" if lang == "ar" else "Daily Comments"
    blocks = []
    if max(likes_vals) > 0:
        blocks.append(_mini_bar_svg(daily, likes_vals, secondary, t1))
    if max(cmt_vals) > 0:
        blocks.append(_mini_bar_svg(daily, cmt_vals, accent, t2))
    return '<div class="small-multiples">' + "".join(blocks) + "</div>"


def _mini_bar_svg(daily: list[dict[str, Any]], vals: list[int], color: str, title: str) -> str:
    w, h = 680, 138
    pad_l, pad_r, pad_t, pad_b = 54, 18, 26, 26
    cw, ch = w - pad_l - pad_r, h - pad_t - pad_b
    max_v = _nice_max(max(vals))
    n = len(daily)
    step = cw / max(n, 1)
    bw = max(3.5, min(24.0, step * 0.65))
    label_every = 1 if n <= 12 else (2 if n <= 24 else 4)

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="{_esc(title)}">']
    parts.append(f'<text x="{pad_l}" y="15" font-size="11" font-weight="700" fill="#1E293B">{_esc(title)}</text>')
    for i in (0, 0.5, 1.0):
        y = pad_t + ch - i * ch
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{w - pad_r}" y2="{y:.1f}" stroke="#E2E8F0" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 8}" y="{y + 3.5:.1f}" text-anchor="end" font-size="9.5" fill="#64748B">{format_compact(max_v * i)}</text>')
    for i, (d, v) in enumerate(zip(daily, vals)):
        bh = (v / max_v) * ch if max_v > 0 else 0
        x = pad_l + i * step + (step - bw) / 2
        y = pad_t + ch - bh
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{color}">'
            f'<title>{_esc(d["date"])}: {v:,}</title></rect>'
        )
        if i % label_every == 0 or i == n - 1:
            parts.append(f'<text x="{x + bw / 2:.1f}" y="{pad_t + ch + 14:.1f}" text-anchor="middle" font-size="8.8" fill="#64748B">{_short_date(d["date"])}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_format_breakdown(formats: list[dict[str, Any]], series: list[str], lang: str = "ar") -> str:
    """Horizontal stacked share bar + sorted average-views performance bar chart."""
    if not formats:
        return ""
    lk = "ar" if lang == "ar" else "en"
    w = 680

    # Stacked share bar (part-to-whole, perceptually cleaner than pie)
    bar_x, bar_y, bar_w, bar_h = 18, 26, w - 36, 30
    parts = [f'<svg viewBox="0 0 {w} 112" class="chart-svg" role="img" aria-label="Content format share">']
    title_txt = "توزيع أنواع المحتوى (نسبة من الإجمالي)" if lk == "ar" else "Content Format Share (% of Total Posts)"
    parts.append(f'<text x="{bar_x}" y="16" font-size="11" font-weight="700" fill="#1E293B">{_esc(title_txt)}</text>')

    cur_x = float(bar_x)
    legend_x = float(bar_x)
    for i, f in enumerate(formats):
        seg_w = (f["share_pct"] / 100.0) * bar_w
        c = series[i % len(series)]
        lbl = TYPE_LABELS.get(f["type"], {}).get(lk, f["type"].title())
        parts.append(f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{max(seg_w, 1):.1f}" height="{bar_h}" fill="{c}" stroke="#FFFFFF" stroke-width="1.5"/>')
        if seg_w >= 46:
            parts.append(
                f'<text x="{cur_x + seg_w / 2:.1f}" y="{bar_y + 19}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#FFFFFF">{f["share_pct"]}%</text>'
            )
        cur_x += seg_w
        # Legend row
        lx = legend_x
        ly = bar_y + bar_h + 26
        parts.append(f'<rect x="{lx:.1f}" y="{ly - 9}" width="11" height="11" rx="2.5" fill="{c}"/>')
        txt = f"{lbl}: {f['count']} ({f['share_pct']}%)"
        parts.append(f'<text x="{lx + 16:.1f}" y="{ly}" font-size="10.5" fill="#334155">{_esc(txt)}</text>')
        legend_x += max(118, len(txt) * 6.5 + 24)
        if legend_x > w - 110:
            legend_x = float(bar_x)
    parts.append("</svg>")

    # Secondary bar: avg views OR avg interactions by format
    has_views = any(f["avg_views"] > 0 for f in formats)
    metric_key = "avg_views" if has_views else "avg_interactions"
    metric_title = (
        ("متوسط المشاهدات لكل مادة حسب النوع" if lk == "ar" else "Average Views per Post by Format")
        if has_views
        else ("متوسط التفاعلات لكل مادة حسب النوع" if lk == "ar" else "Average Interactions per Post by Format")
    )
    ranked = sorted(formats, key=lambda x: -x[metric_key])
    max_v = _nice_max(max((r[metric_key] for r in ranked), default=1))
    rh = 32
    h2 = 34 + len(ranked) * rh + 12
    p2 = [f'<svg viewBox="0 0 {w} {h2}" class="chart-svg" role="img" aria-label="{_esc(metric_title)}">']
    p2.append(f'<text x="18" y="18" font-size="11" font-weight="700" fill="#1E293B">{_esc(metric_title)}</text>')
    lbl_w, right_pad = 110, 74
    bw_max = w - lbl_w - right_pad
    for i, f in enumerate(ranked):
        y = 34 + i * rh
        lbl = TYPE_LABELS.get(f["type"], {}).get(lk, f["type"].title())
        bw = (f[metric_key] / max_v) * bw_max if max_v > 0 else 0
        c = series[i % len(series)]
        p2.append(f'<text x="{lbl_w - 10}" y="{y + 15}" text-anchor="end" font-size="10.5" font-weight="600" fill="#334155">{_esc(lbl)}</text>')
        p2.append(f'<rect x="{lbl_w}" y="{y + 2}" width="{bw_max}" height="18" rx="4" fill="#F1F5F9"/>')
        p2.append(f'<rect x="{lbl_w}" y="{y + 2}" width="{max(bw, 2 if f[metric_key] else 0):.1f}" height="18" rx="4" fill="{c}"/>')
        val_txt = f"{f[metric_key]:,}" if isinstance(f[metric_key], int) else f"{f[metric_key]:,.1f}"
        p2.append(f'<text x="{lbl_w + bw + 8:.1f}" y="{y + 15}" font-size="10" font-weight="700" fill="#0F172A">{val_txt}</text>')
    p2.append("</svg>")
    return "\n".join(parts) + "\n" + "\n".join(p2)


def svg_horizontal_bars(items: list[tuple[str, float]], color: str, title: str, accent_first: str = "") -> str:
    """Sorted horizontal bar chart for Top 10 Posts or Top Hashtags."""
    if not items:
        return ""
    w = 680
    rh = 27
    h = 34 + len(items) * rh + 12
    lbl_w = 235
    right_pad = 78
    bw_max = w - lbl_w - right_pad
    max_v = _nice_max(max(v for _, v in items))

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="{_esc(title)}">']
    parts.append(f'<text x="16" y="18" font-size="11" font-weight="700" fill="#1E293B">{_esc(title)}</text>')
    for i, (label, val) in enumerate(items):
        y = 32 + i * rh
        short_lbl = label if len(label) <= 36 else label[:34] + "…"
        bw = (val / max_v) * bw_max if max_v > 0 else 0
        bar_c = accent_first if (i == 0 and accent_first) else color
        parts.append(f'<text x="{lbl_w - 10}" y="{y + 14}" text-anchor="end" direction="rtl" unicode-bidi="plaintext" font-size="9.6" fill="#334155">{_esc(short_lbl)}</text>')
        parts.append(f'<rect x="{lbl_w}" y="{y + 2}" width="{bw_max}" height="16" rx="3" fill="#F1F5F9"/>')
        parts.append(f'<rect x="{lbl_w}" y="{y + 2}" width="{max(bw, 2 if val > 0 else 0):.1f}" height="16" rx="3" fill="{bar_c}"/>')
        parts.append(f'<text x="{lbl_w + bw + 8:.1f}" y="{y + 14}" font-size="9.6" font-weight="700" fill="#0F172A">{format_compact(val)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def svg_heatmap(heatmap: dict[str, Any], primary: str, lang: str = "ar") -> str:
    """7x24 publishing schedule heatmap using a single-hue sequential scale."""
    counts = heatmap.get("counts", [])
    max_c = heatmap.get("max_count", 0)
    if not counts or max_c == 0:
        return ""
    lk = "ar" if lang == "ar" else "en"
    days = DAYS_SHORT[lk]
    w, h = 680, 198
    pad_l, pad_t = 58, 28
    cw = (w - pad_l - 16) / 24
    ch = 21

    parts = [f'<svg viewBox="0 0 {w} {h}" class="chart-svg" role="img" aria-label="Publishing schedule heatmap">']
    for hr in range(0, 24, 2):
        x = pad_l + hr * cw + cw / 2
        parts.append(f'<text x="{x:.1f}" y="{pad_t - 8}" text-anchor="middle" font-size="9" fill="#64748B">{hr:02d}</text>')

    for d_i in range(7):
        y = pad_t + d_i * ch
        parts.append(f'<text x="{pad_l - 8}" y="{y + 14}" text-anchor="end" font-size="9.8" font-weight="600" fill="#334155">{_esc(days[d_i])}</text>')
        for hr in range(24):
            val = counts[d_i][hr]
            x = pad_l + hr * cw
            if val == 0:
                fill, op = "#F1F5F9", 1.0
            else:
                fill = primary
                op = 0.22 + 0.78 * (val / max_c)
            parts.append(
                f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{cw - 2:.1f}" height="{ch - 2:.1f}" rx="3" fill="{fill}" fill-opacity="{op:.2f}">'
                f'<title>{_esc(days[d_i])} {hr:02d}:00 — {val}</title></rect>'
            )
            if val > 0 and max_c <= 15:
                tc = "#FFFFFF" if op >= 0.58 else "#0F172A"
                parts.append(f'<text x="{x + cw / 2:.1f}" y="{y + 14}" text-anchor="middle" font-size="8.2" font-weight="600" fill="{tc}">{val}</text>')
    parts.append("</svg>")
    return "\n".join(parts)
