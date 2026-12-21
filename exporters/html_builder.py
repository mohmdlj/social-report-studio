"""Single-source modern HTML/CSS/SVG report builder (Preview + Vector PDF + Interactive HTML)."""
from __future__ import annotations

import base64
import html
import mimetypes
import os
from pathlib import Path
from typing import Any

from config import COLOR_PALETTES
from exporters.chart_svg import (
    TYPE_LABELS,
    svg_daily_engagement_small_multiples,
    svg_daily_posts_bar,
    svg_daily_views_area,
    svg_format_breakdown,
    svg_heatmap,
    svg_horizontal_bars,
)
from pipeline.text_normalize import format_compact


def _esc(val: Any) -> str:
    return html.escape(str(val or ""))


def resolve_palette(brand: dict[str, Any]) -> dict[str, Any]:
    base = dict(COLOR_PALETTES.get(brand.get("palette_id", "ocean"), COLOR_PALETTES["ocean"]))
    base["series"] = list(base["series"])
    if brand.get("primary_color"):
        base["primary"] = brand["primary_color"]
        base["series"][0] = brand["primary_color"]
    if brand.get("accent_color"):
        base["accent"] = brand["accent_color"]
        base["series"][1] = brand["accent_color"]
    return base


def _img_to_data_uri(path_str: str) -> str:
    if not path_str or not os.path.exists(path_str):
        return ""
    try:
        mime = mimetypes.guess_type(path_str)[0] or "image/jpeg"
        raw = Path(path_str).read_bytes()
        return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception:
        return ""


def _t(lang: str, ar: str, en: str) -> str:
    if lang == "ar":
        return ar
    if lang == "bilingual":
        return f"{ar} / {en}"
    return en


def _badge_style(ptype: str) -> tuple[str, str]:
    return {
        "reel": ("#E0F2FE", "#0369A1"),
        "video": ("#EDE9FE", "#6D28D9"),
        "photo": ("#DCFCE7", "#15803D"),
        "carousel": ("#FEF3C7", "#B45309"),
        "text": ("#F1F5F9", "#334155"),
        "audio": ("#FCE7F3", "#BE185D"),
    }.get(ptype, ("#F1F5F9", "#334155"))


def _delta_pill(val: float | None, lang: str) -> str:
    if val is None:
        return ""
    arrow = "▲" if val >= 0 else "▼"
    bg, fg = ("#DCFCE7", "#166534") if val >= 0 else ("#FEE2E2", "#991B1B")
    sign = "+" if val > 0 else ""
    vs = "مقارنة بالفترة السابقة" if lang == "ar" else "vs prev period"
    return f'<span class="delta-pill" style="background:{bg};color:{fg}">{arrow} {sign}{val}% {vs}</span>'


def build_report_html(
    *,
    title: str,
    analytics: dict[str, Any],
    posts: list[dict[str, Any]],
    brand: dict[str, Any],
    sections: dict[str, bool],
    tz_name: str = "Asia/Beirut",
    interactive: bool = False,
    for_pdf: bool = False,
    inline_images: bool = True,
) -> str:
    """Build complete standalone HTML document used for Preview, PDF, and Interactive HTML."""
    lang = brand.get("language", "ar")
    is_rtl = lang in ("ar", "bilingual")
    dir_attr = "rtl" if is_rtl else "ltr"
    lk = "ar" if is_rtl else "en"
    pal = resolve_palette(brand)
    primary, secondary, accent, series = pal["primary"], pal["secondary"], pal["accent"], pal["series"]
    page_size = "210mm 297mm" if brand.get("page_size", "A4") == "A4" else "215.9mm 279.4mm"
    gallery_cols = int(brand.get("gallery_cols", 3) or 3)

    k = analytics["kpis"]
    daily = analytics.get("daily", [])
    formats = analytics.get("formats", [])
    hashtags = analytics.get("hashtags", [])
    deltas = analytics.get("deltas")
    profiles = analytics.get("profiles", [])
    date_from = analytics.get("date_from", "")
    date_to = analytics.get("date_to", "")

    logo_uri = _img_to_data_uri(brand.get("logo_path", "")) if inline_images else ""
    logo_html = f'<img src="{logo_uri}" alt="Logo" class="brand-logo">' if logo_uri else ""

    org_name = _esc(brand.get("org_name", ""))
    prepared_by = _esc(brand.get("prepared_by", ""))
    subtitle = _esc(brand.get("subtitle", ""))
    footer_note = _esc(brand.get("footer_note", ""))

    # Build profile pills
    profile_pills = []
    for pr in profiles:
        plat_lbl = "Instagram" if pr.get("platform") == "instagram" else "Telegram"
        fol = format_compact(pr.get("followers", 0)) if pr.get("followers") else ""
        ver = " ✓" if pr.get("verified") else ""
        extra = f" • {fol}" if fol else ""
        profile_pills.append(f'<span class="meta-pill">{_esc(plat_lbl)} @{_esc(pr.get("handle",""))}{ver}{extra}</span>')

    # --- Sections ---
    parts: list[str] = []

    # Filter / Custom Scope Pills Strip (shown whenever user filters by keywords, hashtags, types, sub-date, etc.)
    fs = analytics.get("filter_summary") or {}
    scope_strip = ""
    if fs.get("active"):
        spills = [f'<span class="scope-chip scope-count">{_t(lang, "النطاق المخصّص:", "Custom Scope:")} {fs["matched"]} / {fs["total"]} {_t(lang, "منشور", "posts")}</span>']
        if fs.get("sub_date"):
            spills.append(f'<span class="scope-chip">{_t(lang, "الفترة:", "Period:")} {_esc(fs["date_from"])} → {_esc(fs["date_to"])}</span>')
        if fs.get("hashtags"):
            mode_lbl = _t(lang, "الكل", "ALL") if fs.get("hashtag_mode") == "all" else _t(lang, "أي", "ANY")
            spills.append(f'<span class="scope-chip">{_t(lang, "وسوم", "Hashtags")} ({mode_lbl}): {_esc(", ".join(fs["hashtags"]))}</span>')
        if fs.get("exclude_hashtags"):
            spills.append(f'<span class="scope-chip scope-exc">{_t(lang, "استبعاد وسوم:", "Excl. tags:")} {_esc(", ".join(fs["exclude_hashtags"]))}</span>')
        if fs.get("include_keywords"):
            mode_lbl = _t(lang, "الكل", "ALL") if fs.get("keyword_mode") == "all" else _t(lang, "أي", "ANY")
            spills.append(f'<span class="scope-chip">{_t(lang, "كلمات مفتاحية", "Keywords")} ({mode_lbl}): {_esc(", ".join(fs["include_keywords"]))}</span>')
        if fs.get("exclude_keywords"):
            spills.append(f'<span class="scope-chip scope-exc">{_t(lang, "استبعاد:", "Exclude:")} {_esc(", ".join(fs["exclude_keywords"]))}</span>')
        if fs.get("content_types"):
            spills.append(f'<span class="scope-chip">{_t(lang, "الأنواع:", "Types:")} {_esc(", ".join(fs["content_types"]))}</span>')
        if fs.get("min_views", 0) > 0:
            spills.append(f'<span class="scope-chip">{_t(lang, "أدنى مشاهدة:", "Min views:")} {fs["min_views"]:,}</span>')
        if fs.get("min_interactions", 0) > 0:
            spills.append(f'<span class="scope-chip">{_t(lang, "أدنى تفاعل:", "Min interact:")} {fs["min_interactions"]:,}</span>')
        scope_strip = f'<div class="scope-strip">{"".join(spills)}</div>'

    # 1. Cover / Hero Banner
    if sections.get("cover", True):
        meta_line = [p for p in [
            (f"{_t(lang, 'إعداد:', 'Prepared by:')} {prepared_by}" if prepared_by else ""),
            (f"{org_name}" if org_name else ""),
            f"{_t(lang, 'التوقيت:', 'Timezone:')} {_esc(tz_name)}",
        ] if p]
        parts.append(f"""
        <header class="hero-banner">
          <div class="hero-top">
            <div class="hero-text">
              {f'<div class="hero-org">{org_name}</div>' if org_name else ''}
              <h1 class="hero-title">{_esc(title)}</h1>
              {f'<p class="hero-subtitle">{subtitle}</p>' if subtitle else ''}
            </div>
            {logo_html}
          </div>
          <div class="hero-pills">
            {''.join(profile_pills)}
            <span class="meta-pill accent-pill">{_esc(date_from)} → {_esc(date_to)}</span>
            <span class="meta-pill">{k['total_posts']:,} {_t(lang, 'منشوراً', 'Posts')}</span>
            <span class="meta-pill">{analytics['span_days']} {_t(lang, 'يوماً', 'Days')}</span>
          </div>
          <div class="hero-meta">{'  •  '.join(meta_line)}</div>
        </header>
        {scope_strip}
        """)
    elif scope_strip:
        parts.append(scope_strip)

    # 2. KPI Hero Cards
    if sections.get("kpis", True):
        peak_v = k.get("peak_day_views") or {}
        peak_p = k.get("peak_day_posts") or {}
        peak_label = peak_v.get("date", "—") if peak_v.get("views", 0) > 0 else peak_p.get("date", "—")
        peak_sub = (
            f"{format_compact(peak_v.get('views', 0))} {_t(lang, 'مشاهدة', 'views')} ({peak_v.get('posts', 0)} {_t(lang, 'مواد', 'posts')})"
            if peak_v.get("views", 0) > 0
            else f"{peak_p.get('posts', 0)} {_t(lang, 'منشوراً', 'posts')}"
        )
        cards = [
            (
                _t(lang, "إجمالي المنشورات", "Total Posts"),
                f"{k['total_posts']:,}",
                f"{k['avg_posts_per_day']} {_t(lang, 'منشور/يوم', 'posts/day')} • {analytics['active_days']} {_t(lang, 'يوم نشط', 'active days')}",
                _delta_pill(deltas["posts_pct"], lk) if deltas else "",
                primary,
            ),
            (
                _t(lang, "إجمالي المشاهدات", "Total Views"),
                format_compact(k["total_views"]) if k["posts_with_views"] else "—",
                f"{format_compact(k['avg_views_per_viewed'])} {_t(lang, 'متوسط/مادة', 'avg/post')} ({k['posts_with_views']} {_t(lang, 'مادة مرصودة', 'tracked')})" if k["posts_with_views"] else _t(lang, "غير متاحة", "Not available"),
                _delta_pill(deltas["views_pct"], lk) if deltas else "",
                secondary,
            ),
            (
                _t(lang, "إجمالي التفاعلات", "Total Interactions"),
                f"{k['total_interactions']:,}",
                f"{_t(lang, 'إعجاب/تفاعل:', 'Likes/React:')} {k['total_likes'] + k['total_reactions']:,} • {_t(lang, 'تعليقات:', 'Comments:')} {k['total_comments']:,}",
                _delta_pill(deltas["interactions_pct"], lk) if deltas else "",
                accent,
            ),
            (
                _t(lang, "معدل التفاعل / المشاهدات", "Engagement Rate"),
                f"{k['engagement_rate_views_pct']}%" if k["total_views"] else "—",
                f"{_t(lang, 'متوسط التفاعل/منشور:', 'Avg/post:')} {k['avg_interactions']}",
                "",
                "#2A9D8F",
            ),
            (
                _t(lang, "يوم الذروة", "Peak Day"),
                _esc(peak_label),
                peak_sub,
                "",
                "#6C5B7B",
            ),
            (
                _t(lang, "الوسوم الفريدة (#)", "Unique Hashtags"),
                f"{k['hashtag_count']:,}",
                _t(lang, "مجموعة بتطبيع عربي ذكي", "Arabic-normalized groups") if k["hashtag_count"] else _t(lang, "لا توجد وسوم في الأوصاف", "No hashtags used"),
                "",
                "#475569",
            ),
        ]
        cards_html = []
        for label, big, sub, delta, bar_color in cards:
            cards_html.append(f"""
            <div class="kpi-card" style="border-inline-start: 4px solid {bar_color};">
              <div class="kpi-label">{label}</div>
              <div class="kpi-value">{big}</div>
              <div class="kpi-sub">{sub}</div>
              {delta}
            </div>
            """)
        parts.append(f"""
        <section class="report-section">
          <h2 class="section-title"><span class="sec-num">1</span>{_t(lang, 'الخلاصة التنفيذية والمؤشرات الرقمية', 'Executive Summary & KPIs')}</h2>
          <div class="kpi-grid">{''.join(cards_html)}</div>
        </section>
        """)

    # 3. Key Insights Callout
    if sections.get("insights", True) and analytics.get("insights"):
        bullets = []
        for ins in analytics["insights"]:
            txt = ins["ar"] if is_rtl else ins["en"]
            if lang == "bilingual":
                txt = f"{ins['ar']} — {ins['en']}"
            bullets.append(f"<li>{_esc(txt)}</li>")
        parts.append(f"""
        <section class="report-section avoid-break">
          <div class="insight-box" style="border-inline-start: 4px solid {accent};">
            <div class="insight-title">{_t(lang, 'أبرز الملاحظات والاستنتاجات', 'Key Insights & Takeaways')}</div>
            <ul class="insight-list">{''.join(bullets)}</ul>
          </div>
        </section>
        """)

    # 4. Charts & Visualizations
    if sections.get("charts", True):
        chart_cards = []
        c_vol = svg_daily_posts_bar(daily, primary, accent, lk)
        if c_vol:
            chart_cards.append(f'<div class="chart-card"><h3>{_t(lang, "وتيرة النشر اليومي", "Daily Publishing Volume")}</h3>{c_vol}</div>')
        c_views = svg_daily_views_area(daily, primary, accent, lk)
        if c_views:
            chart_cards.append(f'<div class="chart-card"><h3>{_t(lang, "منحنى المشاهدات اليومية", "Daily Views Trend")}</h3>{c_views}</div>')
        c_eng = svg_daily_engagement_small_multiples(daily, primary, secondary, accent, lk)
        if c_eng:
            chart_cards.append(f'<div class="chart-card full-span"><h3>{_t(lang, "التفاعلات اليومية (مخططان منفصلان لصدق القياس)", "Daily Engagement Breakdown")}</h3>{c_eng}</div>')
        c_fmt = svg_format_breakdown(formats, series, lk)
        if c_fmt:
            chart_cards.append(f'<div class="chart-card full-span"><h3>{_t(lang, "تحليل أنواع المحتوى وأدائها", "Content Format Breakdown & Performance")}</h3>{c_fmt}</div>')

        top_items = []
        for idx, tp in enumerate(analytics.get("top_by_views", [])[:10], 1):
            val = float(tp.get("views") or 0) if tp.get("views") is not None else float(tp.get("likes", 0) + tp.get("comments", 0) + tp.get("reactions", 0))
            if val <= 0:
                continue
            cap = (tp.get("caption") or "").replace("\n", " ").strip()
            short_cap = (cap[:26] + "…") if len(cap) > 26 else (cap or tp.get("post_id", ""))
            top_items.append((f"{idx}. {tp.get('date_key','')[5:]} — {short_cap}", val))
        if top_items:
            t_title = _t(lang, "أعلى 10 منشورات مشاهدةً / تفاعلاً", "Top 10 Performing Posts")
            c_top = svg_horizontal_bars(top_items, secondary, t_title, accent_first=accent)
            chart_cards.append(f'<div class="chart-card full-span">{c_top}</div>')

        if chart_cards:
            parts.append(f"""
            <section class="report-section">
              <h2 class="section-title"><span class="sec-num">2</span>{_t(lang, 'الرسوم البيانية وتحليل الأداء', 'Performance Graphs & Analytics')}</h2>
              <div class="charts-grid">{''.join(chart_cards)}</div>
            </section>
            """)

    # 5. Heatmap & Hashtags
    extra_cards = []
    if sections.get("heatmap", True):
        c_hm = svg_heatmap(analytics.get("heatmap", {}), primary, lk)
        if c_hm:
            extra_cards.append(f'<div class="chart-card full-span"><h3>{_t(lang, "خريطة أوقات النشر (اليوم × الساعة)", "Publishing Schedule Heatmap (Day × Hour)")}</h3>{c_hm}</div>')
    if sections.get("hashtags", True):
        if hashtags:
            ht_items = [(h["tag"], float(h["count"])) for h in hashtags[:15]]
            c_ht = svg_horizontal_bars(ht_items, primary, _t(lang, "أبرز الوسوم (الهاشتاغ) استخداماً", "Top Hashtags Frequency"), accent_first=accent)
            extra_cards.append(f'<div class="chart-card full-span">{c_ht}</div>')
        else:
            extra_cards.append(f'<div class="empty-note">{_t(lang, "ملاحظة: لم تُستخدم أي وسوم (هاشتاغ #) في أوصاف منشورات هذه الفترة.", "Note: No hashtags (#) were detected in post captions during this period.")}</div>')
    if extra_cards:
        parts.append(f"""
        <section class="report-section">
          <div class="charts-grid">{''.join(extra_cards)}</div>
        </section>
        """)

    # 6. Daily Timeline Table (with inline mini data bars!)
    if sections.get("daily_table", True) and daily:
        max_dv = max((d["views"] for d in daily), default=1) or 1
        max_di = max((d["interactions"] for d in daily), default=1) or 1
        rows_html = []
        for d in daily:
            if d["posts"] == 0 and len(daily) > 31:
                continue
            vw_pct = round((d["views"] / max_dv) * 100, 1) if d["views"] else 0
            in_pct = round((d["interactions"] / max_di) * 100, 1) if d["interactions"] else 0
            peak_cls = ' class="peak-row"' if (k.get("peak_day_views") and d["date"] == k["peak_day_views"]["date"] and d["views"] > 0) else ""
            rows_html.append(f"""
            <tr{peak_cls}>
              <td class="mono">{_esc(d['date'])}</td>
              <td class="num"><strong>{d['posts']}</strong></td>
              <td class="num bar-cell">
                <div class="mini-bar-wrap"><div class="mini-bar" style="width:{vw_pct}%;background:{primary}18;border-inline-start:2.5px solid {primary}"></div><span>{d['views']:,}</span></div>
              </td>
              <td class="num">{d['likes'] + d['reactions']:,}</td>
              <td class="num">{d['comments']:,}</td>
              <td class="num bar-cell">
                <div class="mini-bar-wrap"><div class="mini-bar" style="width:{in_pct}%;background:{accent}18;border-inline-start:2.5px solid {accent}"></div><span>{d['interactions']:,}</span></div>
              </td>
            </tr>
            """)
        parts.append(f"""
        <section class="report-section">
          <h2 class="section-title"><span class="sec-num">3</span>{_t(lang, 'الجدول الزمني اليومي', 'Daily Breakdown Table')}</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>{_t(lang, 'التاريخ', 'Date')}</th>
                  <th>{_t(lang, 'المنشورات', 'Posts')}</th>
                  <th>{_t(lang, 'المشاهدات', 'Views')}</th>
                  <th>{_t(lang, 'الإعجابات/التفاعلات', 'Likes/React')}</th>
                  <th>{_t(lang, 'التعليقات', 'Comments')}</th>
                  <th>{_t(lang, 'إجمالي التفاعل', 'Interactions')}</th>
                </tr>
              </thead>
              <tbody>{''.join(rows_html)}</tbody>
            </table>
          </div>
        </section>
        """)

    # 7. Top Posts Table (honors custom Top N)
    top_n = int((analytics.get("filter_summary") or {}).get("top_n") or 10)
    if sections.get("top_posts", True) and analytics.get("top_by_views"):
        trows = []
        for idx, tp in enumerate(analytics["top_by_views"][:top_n], 1):
            bg, fg = _badge_style(tp.get("post_type", ""))
            tlbl = TYPE_LABELS.get(tp.get("post_type", ""), {}).get(lk, tp.get("post_type", ""))
            cap = (tp.get("caption") or "").replace("\n", " ").strip()
            snippet = (cap[:95] + "…") if len(cap) > 95 else cap
            ti = int(tp.get("likes") or 0) + int(tp.get("comments") or 0) + int(tp.get("reactions") or 0)
            vw = f"{tp['views']:,}" if tp.get("views") is not None else "—"
            trows.append(f"""
            <tr>
              <td class="num"><strong>{idx}</strong></td>
              <td class="mono">{_esc(tp.get('date_key',''))}</td>
              <td><span class="type-pill" style="background:{bg};color:{fg}">{_esc(tlbl)}</span></td>
              <td class="num"><strong>{vw}</strong></td>
              <td class="num">{ti:,}</td>
              <td class="cap-cell">{_esc(snippet)} <a href="{_esc(tp.get('url','#'))}" target="_blank" rel="noopener">{_t(lang,'[فتح]','[Open]')}</a></td>
            </tr>
            """)
        parts.append(f"""
        <section class="report-section">
          <h2 class="section-title"><span class="sec-num">4</span>{_t(lang, f'أبرز {top_n} منشورات أداءً', f'Top {top_n} Performing Posts')}</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>{_t(lang, 'التاريخ', 'Date')}</th>
                  <th>{_t(lang, 'النوع', 'Type')}</th>
                  <th>{_t(lang, 'المشاهدات', 'Views')}</th>
                  <th>{_t(lang, 'التفاعل', 'Interactions')}</th>
                  <th>{_t(lang, 'النص والرابط', 'Caption & Link')}</th>
                </tr>
              </thead>
              <tbody>{''.join(trows)}</tbody>
            </table>
          </div>
        </section>
        """)

    # 8. Full Posts Table (optional)
    if sections.get("all_posts_table", False) and posts:
        search_bar = (
            f'<input id="post-search" class="search-input" type="search" placeholder="{_t(lang, "ابحث في المنشورات...", "Search posts...")}">'
            if interactive else ""
        )
        frows = []
        for p in posts:
            bg, fg = _badge_style(p.get("post_type", ""))
            tlbl = TYPE_LABELS.get(p.get("post_type", ""), {}).get(lk, p.get("post_type", ""))
            cap = (p.get("caption") or "").replace("\n", " ").strip()
            snippet = (cap[:120] + "…") if len(cap) > 120 else cap
            ti = int(p.get("likes") or 0) + int(p.get("comments") or 0) + int(p.get("reactions") or 0)
            vw = f"{p['views']:,}" if p.get("views") is not None else "—"
            frows.append(f"""
            <tr data-search="{_esc((cap + ' ' + p.get('date_key','') + ' ' + p.get('post_type','')).lower())}">
              <td class="mono">{_esc(p.get('datetime_local',''))}</td>
              <td><span class="type-pill" style="background:{bg};color:{fg}">{_esc(tlbl)}</span></td>
              <td class="num">{vw}</td>
              <td class="num">{ti:,}</td>
              <td class="cap-cell">{_esc(snippet)} <a href="{_esc(p.get('url','#'))}" target="_blank" rel="noopener">↗</a></td>
            </tr>
            """)
        parts.append(f"""
        <section class="report-section">
          <div class="section-head-row">
            <h2 class="section-title"><span class="sec-num">5</span>{_t(lang, 'سجل المنشورات الكامل', 'All Posts Log')} ({len(posts)})</h2>
            {search_bar}
          </div>
          <div class="table-wrap">
            <table class="data-table" id="all-posts-tbl">
              <thead>
                <tr>
                  <th>{_t(lang, 'التاريخ والوقت', 'Date & Time')}</th>
                  <th>{_t(lang, 'النوع', 'Type')}</th>
                  <th>{_t(lang, 'المشاهدات', 'Views')}</th>
                  <th>{_t(lang, 'التفاعل', 'Interactions')}</th>
                  <th>{_t(lang, 'النص والرابط', 'Caption & Link')}</th>
                </tr>
              </thead>
              <tbody>{''.join(frows)}</tbody>
            </table>
          </div>
        </section>
        """)

    # 9. Thumbnail Gallery
    if sections.get("gallery", True) and posts:
        cards_g = []
        for p in posts:
            bg, fg = _badge_style(p.get("post_type", ""))
            tlbl = TYPE_LABELS.get(p.get("post_type", ""), {}).get(lk, p.get("post_type", ""))
            local_t = p.get("local_thumb", "")
            img_src = ""
            if inline_images and local_t:
                img_src = _img_to_data_uri(local_t)
            elif not inline_images and p.get("thumbnail_url"):
                img_src = p["thumbnail_url"]
            elif local_t:
                img_src = Path(local_t).as_uri()
            if img_src:
                media_html = f'<img src="{_esc(img_src)}" alt="{_esc(p.get("post_id",""))}" class="gal-img" loading="lazy">'
            else:
                media_html = f'<div class="gal-placeholder">{_esc(tlbl)}</div>'
            vw_txt = f"👁 {format_compact(p['views'])}" if p.get("views") is not None else ""
            lr_val = int(p.get("likes") or 0) + int(p.get("reactions") or 0)
            lr_txt = f"♥ {format_compact(lr_val)}" if lr_val else ""
            cm_txt = f"💬 {format_compact(p.get('comments', 0))}" if p.get("comments") else ""
            metrics_line = " &nbsp; ".join(x for x in (vw_txt, lr_txt, cm_txt) if x)
            cards_g.append(f"""
            <a class="gal-card" href="{_esc(p.get('url','#'))}" target="_blank" rel="noopener">
              <div class="gal-media">
                {media_html}
                <span class="gal-badge" style="background:{bg};color:{fg}">{_esc(tlbl)}</span>
              </div>
              <div class="gal-meta">
                <div class="gal-id">#{_esc(str(p.get('post_id',''))[:8])} • {_esc(p.get('datetime_local',''))}</div>
                <div class="gal-stats">{metrics_line or '—'}</div>
              </div>
            </a>
            """)
        parts.append(f"""
        <section class="report-section page-break-before">
          <h2 class="section-title"><span class="sec-num">G</span>{_t(lang, 'معرض المواد المنشورة', 'Posts Thumbnail Gallery')} ({len(posts)})</h2>
          <div class="gal-grid" style="grid-template-columns: repeat({gallery_cols}, minmax(0, 1fr));">{''.join(cards_g)}</div>
        </section>
        """)

    # Footer / Methodology
    default_note = _t(
        lang,
        f"ملاحظة منهجية: أُعدّ هذا التقرير آلياً عبر Social Report Studio بتوقيت {tz_name} للفترة {date_from} – {date_to}.",
        f"Methodology note: Generated automatically with Social Report Studio ({tz_name}) covering {date_from} – {date_to}.",
    )
    parts.append(f'<footer class="report-footer">{footer_note or default_note}</footer>')

    interactive_js = """
    <script>
      (function() {
        const inp = document.getElementById('post-search');
        if (!inp) return;
        inp.addEventListener('input', function() {
          const q = (inp.value || '').trim().toLowerCase();
          document.querySelectorAll('#all-posts-tbl tbody tr').forEach(tr => {
            const hay = tr.getAttribute('data-search') || '';
            tr.style.display = (!q || hay.includes(q)) ? '' : 'none';
          });
        });
      })();
    </script>
    """ if (interactive and not for_pdf) else ""

    print_anti_raster = "* { filter: none !important; backdrop-filter: none !important; }" if for_pdf else ""

    return f"""<!DOCTYPE html>
<html lang="{lk}" dir="{dir_attr}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{_esc(title)}</title>
  <style id="runtime-page-geometry">
    @page {{
      size: {page_size};
      margin: 12mm 10mm 14mm 10mm;
    }}
  </style>
  <style>
    :root {{
      --primary: {primary};
      --secondary: {secondary};
      --accent: {accent};
      --bg-tint: {pal['bg_tint']};
      --text: {pal['text']};
      --muted: {pal['muted']};
      --border: {pal['border']};
    }}
    * {{ box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    {print_anti_raster}
    body {{
      margin: 0;
      padding: {'0' if for_pdf else '20px'};
      background: {'#FFFFFF' if for_pdf else '#F1F5F9'};
      font-family: "Segoe UI", "Tahoma", "Arial", system-ui, sans-serif;
      color: var(--text);
      line-height: 1.5;
      font-variant-numeric: tabular-nums;
    }}
    .sheet {{
      max-width: {'none' if for_pdf else '1020px'};
      margin: 0 auto;
      background: #FFFFFF;
      padding: {'0' if for_pdf else '28px 32px'};
      border-radius: {'0' if for_pdf else '14px'};
      box-shadow: {'none' if for_pdf else '0 8px 30px rgba(15, 23, 42, 0.08)'};
    }}
    .hero-banner {{
      background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
      color: #FFFFFF;
      padding: 22px 26px;
      border-radius: 12px;
      margin-bottom: 20px;
      break-inside: avoid;
    }}
    .hero-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 18px; }}
    .hero-org {{ font-size: 12px; font-weight: 700; opacity: 0.88; margin-bottom: 4px; letter-spacing: 0.2px; }}
    .hero-title {{ margin: 0 0 6px 0; font-size: 22px; line-height: 1.3; font-weight: 800; }}
    .hero-subtitle {{ margin: 0; font-size: 12.5px; opacity: 0.92; }}
    .brand-logo {{ max-height: 58px; max-width: 120px; border-radius: 8px; background: rgba(255,255,255,0.95); padding: 4px; object-fit: contain; }}
    .hero-pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }}
    .meta-pill {{ background: rgba(255,255,255,0.18); border: 1px solid rgba(255,255,255,0.28); color: #FFFFFF; padding: 3px 10px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
    .accent-pill {{ background: var(--accent); border-color: var(--accent); }}
    .hero-meta {{ margin-top: 10px; font-size: 10.5px; opacity: 0.85; }}
    .scope-strip {{
      display: flex; flex-wrap: wrap; gap: 6px; margin: -8px 0 16px 0;
      padding: 8px 12px; background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 10px;
      break-inside: avoid;
    }}
    .scope-chip {{
      background: #E0F2FE; color: #0C4A6E; border-radius: 999px;
      padding: 2px 9px; font-size: 10px; font-weight: 700;
    }}
    .scope-chip.scope-count {{ background: var(--primary); color: #FFFFFF; }}
    .scope-chip.scope-exc {{ background: #FEE2E2; color: #991B1B; }}

    .report-section {{ margin-bottom: 22px; }}
    .page-break-before {{ page-break-before: always; break-before: page; }}
    .avoid-break {{ break-inside: avoid; }}
    .section-head-row {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }}
    .section-title {{
      display: flex; align-items: center; gap: 10px;
      margin: 0 0 12px 0; padding-bottom: 6px;
      border-bottom: 2px solid var(--primary);
      font-size: 15.5px; font-weight: 800; color: var(--primary);
      break-after: avoid;
    }}
    .sec-num {{
      display: inline-flex; align-items: center; justify-content: center;
      width: 24px; height: 24px; border-radius: 6px;
      background: var(--primary); color: #FFFFFF; font-size: 12px; font-weight: 700;
    }}

    .kpi-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }}
    .kpi-card {{
      background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px;
      padding: 13px 14px; break-inside: avoid;
    }}
    .kpi-label {{ font-size: 11px; color: var(--muted); font-weight: 600; }}
    .kpi-value {{ font-size: 22px; font-weight: 800; color: var(--text); margin: 4px 0 2px 0; }}
    .kpi-sub {{ font-size: 10.2px; color: #64748B; }}
    .delta-pill {{ display: inline-block; margin-top: 6px; padding: 2px 7px; border-radius: 999px; font-size: 9.5px; font-weight: 700; }}

    .insight-box {{
      background: var(--bg-tint); border: 1px solid #E2E8F0;
      border-radius: 10px; padding: 13px 16px;
    }}
    .insight-title {{ font-size: 12.5px; font-weight: 800; color: var(--primary); margin-bottom: 6px; }}
    .insight-list {{ margin: 0; padding-inline-start: 18px; font-size: 11.5px; color: #1E293B; }}
    .insight-list li {{ margin-bottom: 4px; }}

    .charts-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }}
    .chart-card {{
      background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 10px;
      padding: 12px 14px; break-inside: avoid;
    }}
    .chart-card.full-span {{ grid-column: 1 / -1; }}
    .chart-card h3 {{ margin: 0 0 6px 0; font-size: 11.5px; font-weight: 700; color: #1E293B; }}
    .chart-svg {{ width: 100%; height: auto; display: block; direction: ltr; }}
    .small-multiples {{ display: flex; flex-direction: column; gap: 6px; }}
    .empty-note {{
      grid-column: 1 / -1; background: #F8FAFC; border: 1px dashed #CBD5E1;
      border-radius: 8px; padding: 10px 14px; font-size: 11px; color: #64748B;
    }}

    .table-wrap {{ border: 1px solid #E2E8F0; border-radius: 10px; overflow: hidden; }}
    .data-table {{ width: 100%; border-collapse: collapse; font-size: 10.2px; }}
    .data-table thead {{ display: table-header-group; background: var(--primary); color: #FFFFFF; }}
    .data-table th {{ padding: 8px 9px; font-weight: 700; text-align: start; white-space: nowrap; }}
    .data-table td {{ padding: 6.5px 9px; border-top: 1px solid #E2E8F0; vertical-align: middle; }}
    .data-table tbody tr:nth-child(even) {{ background: #F8FAFC; }}
    .data-table tbody tr.peak-row {{ background: #FEF3C7; }}
    .data-table tr {{ break-inside: avoid; }}
    .num {{ text-align: center; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .mono {{ font-family: Consolas, "Segoe UI", monospace; font-size: 9.8px; white-space: nowrap; direction: ltr; display: inline-block; }}
    .cap-cell {{ max-width: 340px; line-height: 1.4; }}
    .cap-cell a {{ color: #0284C7; font-weight: 700; text-decoration: none; }}
    .type-pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 9.2px; font-weight: 700; white-space: nowrap; }}
    .bar-cell {{ min-width: 112px; }}
    .mini-bar-wrap {{ position: relative; padding: 3px 8px; text-align: end; }}
    .mini-bar {{ position: absolute; inset-block: 1px; inset-inline-start: 0; border-radius: 4px; z-index: 0; }}
    .mini-bar-wrap span {{ position: relative; z-index: 1; font-weight: 700; direction: ltr; display: inline-block; }}
    .search-input {{ padding: 6px 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12px; min-width: 220px; }}

    .gal-grid {{ display: grid; gap: 10px; }}
    .gal-card {{
      display: flex; flex-direction: column; text-decoration: none; color: inherit;
      border: 1px solid #E2E8F0; border-radius: 9px; overflow: hidden;
      background: #FFFFFF; break-inside: avoid;
    }}
    .gal-media {{ position: relative; width: 100%; aspect-ratio: 1 / 1; background: #F1F5F9; overflow: hidden; }}
    .gal-img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .gal-placeholder {{ width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; font-size: 12px; color: #64748B; font-weight: 700; }}
    .gal-badge {{ position: absolute; top: 6px; inset-inline-start: 6px; padding: 2px 7px; border-radius: 999px; font-size: 8.8px; font-weight: 700; }}
    .gal-meta {{ padding: 6px 8px; text-align: center; }}
    .gal-id {{ font-size: 8.5px; color: #64748B; direction: ltr; }}
    .gal-stats {{ font-size: 9px; font-weight: 700; color: #0F172A; margin-top: 2px; direction: ltr; }}

    .report-footer {{
      margin-top: 20px; padding-top: 10px; border-top: 1px solid #E2E8F0;
      font-size: 9.2px; color: #64748B; text-align: center;
    }}

    @media print {{
      body {{ padding: 0; background: #FFFFFF; }}
      .sheet {{ padding: 0; box-shadow: none; border-radius: 0; max-width: none; }}
      .search-input {{ display: none !important; }}
    }}
  </style>
</head>
<body>
  <main class="sheet">
    {''.join(parts)}
  </main>
  {interactive_js}
</body>
</html>
"""
