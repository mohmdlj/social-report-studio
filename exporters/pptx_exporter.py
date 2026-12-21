"""Modern widescreen 16:9 PowerPoint (.pptx) executive presentation exporter."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from exporters.chart_mpl import generate_all_charts
from exporters.html_builder import resolve_palette
from pipeline.text_normalize import format_compact


def _rgb(hex_c: str) -> RGBColor:
    h = hex_c.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _set_bg(slide, hex_c: str):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = _rgb(hex_c)


def _add_slide_header(slide, text: str, pri_hex: str, acc_hex: str):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.12))
    bar.fill.solid()
    bar.fill.fore_color.rgb = _rgb(acc_hex)
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.3), Inches(12.1), Inches(0.65))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.name = "Segoe UI"
    r.font.size = Pt(24)
    r.font.bold = True
    r.font.color.rgb = _rgb(pri_hex)


def export_pptx(
    *,
    title: str,
    analytics: dict[str, Any],
    posts: list[dict[str, Any]],
    brand: dict[str, Any],
    sections: dict[str, bool],
    out_path: Path,
    tz_name: str = "Asia/Beirut",
) -> Path:
    """Create a polished 16:9 widescreen executive presentation deck."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pal = resolve_palette(brand)
    pri, sec, acc = pal["primary"], pal["secondary"], pal["accent"]
    lang = brand.get("language", "ar")
    is_rtl = lang in ("ar", "bilingual")
    t = lambda ar_s, en_s: ar_s if lang == "ar" else (f"{ar_s} / {en_s}" if lang == "bilingual" else en_s)
    k = analytics["kpis"]
    profiles = analytics.get("profiles", [])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Cover Slide
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1, pri)
    accent_bar = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(6.95), Inches(13.333), Inches(0.55))
    accent_bar.fill.solid()
    accent_bar.fill.fore_color.rgb = _rgb(acc)
    accent_bar.line.fill.background()

    if brand.get("logo_path") and os.path.exists(brand["logo_path"]):
        try:
            s1.shapes.add_picture(brand["logo_path"], Inches(10.8), Inches(0.65), height=Inches(1.1))
        except Exception:
            pass

    tb = s1.shapes.add_textbox(Inches(0.85), Inches(1.9), Inches(11.6), Inches(3.2))
    tf = tb.text_frame
    tf.word_wrap = True
    if brand.get("org_name"):
        po = tf.paragraphs[0]
        ro = po.add_run()
        ro.text = brand["org_name"]
        ro.font.name = "Segoe UI"
        ro.font.size = Pt(16)
        ro.font.bold = True
        ro.font.color.rgb = RGBColor(186, 230, 253)
        pt = tf.add_paragraph()
    else:
        pt = tf.paragraphs[0]
    pt.space_before = Pt(8)
    rt = pt.add_run()
    rt.text = title
    rt.font.name = "Segoe UI"
    rt.font.size = Pt(38)
    rt.font.bold = True
    rt.font.color.rgb = RGBColor(255, 255, 255)

    pm = tf.add_paragraph()
    pm.space_before = Pt(18)
    rm = pm.add_run()
    handles = "  •  ".join(f"{p['platform'].title()} @{p['handle']}" for p in profiles)
    rm.text = f"{handles}   |   {analytics['date_from']} → {analytics['date_to']} ({tz_name})"
    rm.font.name = "Segoe UI"
    rm.font.size = Pt(15)
    rm.font.color.rgb = RGBColor(226, 232, 240)

    if brand.get("subtitle"):
        ps = tf.add_paragraph()
        ps.space_before = Pt(10)
        rs = ps.add_run()
        rs.text = brand["subtitle"]
        rs.font.name = "Segoe UI"
        rs.font.size = Pt(14)
        rs.font.color.rgb = RGBColor(203, 213, 225)

    fs = analytics.get("filter_summary") or {}
    if fs.get("active"):
        scope_bits = [f"Scope: {fs['matched']}/{fs['total']} posts"]
        if fs.get("hashtags"):
            scope_bits.append("Tags: " + ", ".join(fs["hashtags"]))
        if fs.get("include_keywords"):
            scope_bits.append("Keywords: " + ", ".join(fs["include_keywords"]))
        pf = tf.add_paragraph()
        pf.space_before = Pt(12)
        rf = pf.add_run()
        rf.text = "  •  ".join(scope_bits)
        rf.font.name = "Segoe UI"
        rf.font.size = Pt(12)
        rf.font.color.rgb = RGBColor(186, 230, 253)

    # Slide 2: KPI Hero Cards (2x3)
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2, "F8FAFC")
    _add_slide_header(s2, t("الخلاصة التنفيذية والمؤشرات الرئيسية", "Executive Summary & Key Metrics"), pri, acc)

    peak_v = k.get("peak_day_views") or {}
    peak_p = k.get("peak_day_posts") or {}
    peak_lbl = peak_v.get("date", "—") if peak_v.get("views", 0) > 0 else peak_p.get("date", "—")
    cards = [
        (t("إجمالي المنشورات", "Total Posts"), f"{k['total_posts']:,}", f"{k['avg_posts_per_day']} / day  •  {analytics['active_days']} active days", pri),
        (t("إجمالي المشاهدات", "Total Views"), format_compact(k["total_views"]) if k["posts_with_views"] else "—", f"{format_compact(k['avg_views_per_viewed'])} avg/tracked" if k["posts_with_views"] else "N/A", sec),
        (t("إجمالي التفاعلات", "Total Interactions"), f"{k['total_interactions']:,}", f"Likes/React: {k['total_likes']+k['total_reactions']:,} | Comments: {k['total_comments']:,}", acc),
        (t("معدل التفاعل", "Engagement Rate"), f"{k['engagement_rate_views_pct']}%" if k["total_views"] else "—", f"Avg interactions/post: {k['avg_interactions']}", "#2A9D8F"),
        (t("يوم الذروة", "Peak Day"), str(peak_lbl), f"{format_compact(peak_v.get('views',0))} views" if peak_v.get("views", 0) else f"{peak_p.get('posts',0)} posts", "#6C5B7B"),
        (t("الوسوم الفريدة", "Unique Hashtags"), f"{k['hashtag_count']:,}", t("بتطبيع عربي", "Arabic-normalized") if k["hashtag_count"] else t("لا توجد وسوم", "None detected"), "#475569"),
    ]
    for i, (lbl, val, sub, color) in enumerate(cards):
        col, row = i % 3, i // 3
        x = Inches(0.65 + col * 4.1)
        y = Inches(1.45 + row * 2.5)
        card = s2.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, Inches(3.85), Inches(2.1))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(255, 255, 255)
        card.line.color.rgb = RGBColor(226, 232, 240)
        strip = s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, Inches(3.85), Inches(0.1))
        strip.fill.solid()
        strip.fill.fore_color.rgb = _rgb(color)
        strip.line.fill.background()

        tf = card.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.22)
        tf.margin_top = Inches(0.25)
        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = lbl
        r0.font.name = "Segoe UI"
        r0.font.size = Pt(13)
        r0.font.bold = True
        r0.font.color.rgb = RGBColor(71, 85, 105)

        p1 = tf.add_paragraph()
        p1.space_before = Pt(12)
        r1 = p1.add_run()
        r1.text = val
        r1.font.name = "Segoe UI"
        r1.font.size = Pt(32)
        r1.font.bold = True
        r1.font.color.rgb = _rgb(color)

        p2 = tf.add_paragraph()
        p2.space_before = Pt(8)
        r2 = p2.add_run()
        r2.text = sub
        r2.font.name = "Segoe UI"
        r2.font.size = Pt(11)
        r2.font.color.rgb = RGBColor(100, 116, 139)

    # Chart Slides
    lk = "ar" if is_rtl else "en"
    with tempfile.TemporaryDirectory() as tmpdir:
        charts = generate_all_charts(analytics, Path(tmpdir), pal, lk)

        if "daily_posts" in charts or "daily_views" in charts:
            sc1 = prs.slides.add_slide(blank)
            _set_bg(sc1, "FFFFFF")
            _add_slide_header(sc1, t("وتيرة النشر والمشاهدات اليومية", "Publishing Volume & Daily Reach"), pri, acc)
            if "daily_posts" in charts and "daily_views" in charts:
                sc1.shapes.add_picture(str(charts["daily_posts"]), Inches(0.6), Inches(1.25), width=Inches(12.0), height=Inches(2.8))
                sc1.shapes.add_picture(str(charts["daily_views"]), Inches(0.6), Inches(4.25), width=Inches(12.0), height=Inches(2.8))
            else:
                one = charts.get("daily_posts") or charts.get("daily_views")
                sc1.shapes.add_picture(str(one), Inches(0.9), Inches(1.7), width=Inches(11.5))

        if "formats" in charts or "engagement" in charts:
            sc2 = prs.slides.add_slide(blank)
            _set_bg(sc2, "FFFFFF")
            _add_slide_header(sc2, t("تحليل الأنواع والتفاعلات اليومية", "Content Formats & Engagement"), pri, acc)
            if "formats" in charts and "engagement" in charts:
                sc2.shapes.add_picture(str(charts["formats"]), Inches(0.6), Inches(1.2), width=Inches(12.0), height=Inches(2.85))
                sc2.shapes.add_picture(str(charts["engagement"]), Inches(0.6), Inches(4.2), width=Inches(12.0), height=Inches(2.9))
            else:
                one = charts.get("formats") or charts.get("engagement")
                sc2.shapes.add_picture(str(one), Inches(0.9), Inches(1.7), width=Inches(11.5))

        if "heatmap" in charts:
            sc3 = prs.slides.add_slide(blank)
            _set_bg(sc3, "FFFFFF")
            _add_slide_header(sc3, t("خريطة أوقات النشر والوسوم", "Schedule Heatmap & Hashtags"), pri, acc)
            if "hashtags" in charts:
                sc3.shapes.add_picture(str(charts["heatmap"]), Inches(0.6), Inches(1.3), width=Inches(12.0), height=Inches(2.8))
                sc3.shapes.add_picture(str(charts["hashtags"]), Inches(0.6), Inches(4.25), width=Inches(12.0), height=Inches(2.8))
            else:
                sc3.shapes.add_picture(str(charts["heatmap"]), Inches(0.9), Inches(1.9), width=Inches(11.5))

    # Top 3 Showcase Slide (with real thumbnails!)
    top3 = analytics.get("top_by_views", [])[:3]
    if top3:
        st = prs.slides.add_slide(blank)
        _set_bg(st, "F8FAFC")
        _add_slide_header(st, t("أبرز 3 منشورات أداءً", "Top 3 Performing Posts"), pri, acc)
        for i, tp in enumerate(top3):
            x = Inches(0.65 + i * 4.1)
            card = st.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.35), Inches(3.85), Inches(5.5))
            card.fill.solid()
            card.fill.fore_color.rgb = RGBColor(255, 255, 255)
            card.line.color.rgb = RGBColor(203, 213, 225)
            lt = tp.get("local_thumb", "")
            if lt and os.path.exists(lt):
                try:
                    st.shapes.add_picture(lt, x + Inches(0.22), Inches(1.58), width=Inches(3.41), height=Inches(3.15))
                except Exception:
                    pass
            tb = st.shapes.add_textbox(x + Inches(0.2), Inches(4.9), Inches(3.45), Inches(1.8))
            tf = tb.text_frame
            tf.word_wrap = True
            p0 = tf.paragraphs[0]
            r0 = p0.add_run()
            vw = format_compact(tp["views"]) + " views" if tp.get("views") is not None else ""
            ti = int(tp.get("likes") or 0) + int(tp.get("comments") or 0) + int(tp.get("reactions") or 0)
            r0.text = f"#{i+1}  •  {tp.get('date_key','')}  •  {tp.get('post_type','').title()}"
            r0.font.name = "Segoe UI"
            r0.font.size = Pt(11)
            r0.font.bold = True
            r0.font.color.rgb = _rgb(pri)

            p1 = tf.add_paragraph()
            p1.space_before = Pt(4)
            r1 = p1.add_run()
            r1.text = f"{vw + '  |  ' if vw else ''}{ti:,} interactions"
            r1.font.name = "Segoe UI"
            r1.font.size = Pt(12)
            r1.font.bold = True
            r1.font.color.rgb = _rgb(acc)

            p2 = tf.add_paragraph()
            p2.space_before = Pt(6)
            r2 = p2.add_run()
            cap = (tp.get("caption") or "").replace("\n", " ").strip()
            r2.text = (cap[:110] + "…") if len(cap) > 110 else cap
            r2.font.name = "Segoe UI"
            r2.font.size = Pt(9.5)
            r2.font.color.rgb = RGBColor(71, 85, 105)

    # Insights & Methodology Closing Slide
    if analytics.get("insights"):
        si = prs.slides.add_slide(blank)
        _set_bg(si, "FFFFFF")
        _add_slide_header(si, t("الاستنتاجات والمنهجية", "Key Insights & Methodology"), pri, acc)
        tb = si.shapes.add_textbox(Inches(0.8), Inches(1.4), Inches(11.7), Inches(4.5))
        tf = tb.text_frame
        tf.word_wrap = True
        for idx, ins in enumerate(analytics["insights"]):
            p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            p.space_after = Pt(14)
            r = p.add_run()
            r.text = "• " + (ins["ar"] if is_rtl else ins["en"])
            r.font.name = "Segoe UI"
            r.font.size = Pt(16)
            r.font.color.rgb = RGBColor(30, 41, 59)
            if is_rtl:
                p.alignment = PP_ALIGN.RIGHT

    prs.save(str(out_path))
    return out_path
