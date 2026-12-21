"""Modern editable Word (.docx) exporter with RTL/LTR support, KPI cards, charts, tables, and gallery."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

import docx
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

from exporters.chart_mpl import generate_all_charts
from exporters.html_builder import resolve_palette
from pipeline.text_normalize import format_compact

TYPE_MAP = {
    "reel": ("ريلز", "Reel"),
    "video": ("فيديو", "Video"),
    "photo": ("صورة", "Photo"),
    "carousel": ("كاروسيل", "Carousel"),
    "text": ("نص", "Text"),
    "audio": ("صوت", "Audio"),
}


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _set_p_dir(p, is_rtl: bool, align=None):
    if align is None:
        align = WD_ALIGN_PARAGRAPH.RIGHT if is_rtl else WD_ALIGN_PARAGRAPH.LEFT
    p.alignment = align
    if is_rtl:
        p._p.get_or_add_pPr().append(OxmlElement("w:bidi"))


def _set_run(run, size=10, bold=False, color=(15, 23, 42), is_rtl=True, font="Segoe UI"):
    run.font.name = font
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor(*color)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:ascii"), font)
    rFonts.set(qn("w:hAnsi"), font)
    rFonts.set(qn("w:cs"), font)
    if is_rtl:
        rPr.append(OxmlElement("w:rtl"))


def _tbl_rtl(table, is_rtl: bool):
    if is_rtl:
        table._tbl.tblPr.append(OxmlElement("w:bidiVisual"))


def _cell_shd(cell, fill_hex: str):
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex.lstrip("#")}"/>'))


def _cell_mar(cell, top=60, bottom=60, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        n = OxmlElement(f"w:{m}")
        n.set(qn("w:w"), str(v))
        n.set(qn("w:type"), "dxa")
        tcMar.append(n)
    tcPr.append(tcMar)


def _tbl_borders(table, color="CBD5E1", sz="4"):
    c = color.lstrip("#")
    table._tbl.tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{c}"/>'
        f'</w:tblBorders>'
    ))


def _cell_accent_border(cell, hex_color: str, is_rtl: bool):
    side = "right" if is_rtl else "left"
    c = hex_color.lstrip("#")
    cell._tc.get_or_add_tcPr().append(parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:{side} w:val="single" w:sz="24" w:space="0" w:color="{c}"/>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'<w:{"left" if is_rtl else "right"} w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'</w:tcBorders>'
    ))


def _add_hyperlink(paragraph, url: str, text: str, size=8.3, color=(2, 132, 199), bold=True):
    r_id = paragraph.part.relate_to(url, docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    hl = OxmlElement("w:hyperlink")
    hl.set(qn("r:id"), r_id)
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for k in ("ascii", "hAnsi", "cs"):
        rf.set(qn(f"w:{k}"), "Segoe UI")
    rPr.append(rf)
    c = OxmlElement("w:color")
    c.set(qn("w:val"), "%02X%02X%02X" % color)
    rPr.append(c)
    for tag in ("w:sz", "w:szCs"):
        sz = OxmlElement(tag)
        sz.set(qn("w:val"), str(int(size * 2)))
        rPr.append(sz)
    if bold:
        rPr.append(OxmlElement("w:b"))
        rPr.append(OxmlElement("w:bCs"))
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)
    r.append(rPr)
    t = OxmlElement("w:t")
    t.text = text
    r.append(t)
    hl.append(r)
    paragraph._p.append(hl)


def _heading(doc, text: str, color_hex: str, is_rtl: bool, level: int = 1):
    p = doc.add_paragraph()
    _set_p_dir(p, is_rtl)
    p.paragraph_format.space_before = Pt(13 if level == 1 else 9)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p._p.get_or_add_pPr().append(parse_xml(
            f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="4" w:color="{color_hex.lstrip("#")}"/></w:pBdr>'
        ))
        _set_run(p.add_run(text), size=14.5, bold=True, color=_hex_to_rgb(color_hex), is_rtl=is_rtl)
    else:
        _set_run(p.add_run(text), size=11.5, bold=True, color=_hex_to_rgb(color_hex), is_rtl=is_rtl)
    return p


def _repeat_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def export_docx(
    *,
    title: str,
    analytics: dict[str, Any],
    posts: list[dict[str, Any]],
    brand: dict[str, Any],
    sections: dict[str, bool],
    out_path: Path,
    tz_name: str = "Asia/Beirut",
) -> Path:
    """Build modern, editable Word report with KPI cards, high-DPI charts, tables, and thumbnail gallery."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lang = brand.get("language", "ar")
    is_rtl = lang in ("ar", "bilingual")
    lk = "ar" if is_rtl else "en"
    t = lambda ar_s, en_s: ar_s if lang == "ar" else (f"{ar_s} / {en_s}" if lang == "bilingual" else en_s)

    pal = resolve_palette(brand)
    pri_hex, sec_hex, acc_hex = pal["primary"], pal["secondary"], pal["accent"]
    pri_rgb = _hex_to_rgb(pri_hex)
    k = analytics["kpis"]
    daily = analytics.get("daily", [])
    profiles = analytics.get("profiles", [])

    doc = Document()
    for sec in doc.sections:
        if brand.get("page_size", "A4") == "A4":
            sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        else:
            sec.page_width, sec.page_height = Cm(21.59), Cm(27.94)
        sec.top_margin = sec.bottom_margin = Cm(1.4)
        sec.left_margin = sec.right_margin = Cm(1.3)

    # 1. Cover / Banner
    if sections.get("cover", True):
        banner = doc.add_table(rows=1, cols=2 if (brand.get("logo_path") and os.path.exists(brand["logo_path"])) else 1)
        banner.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(banner, is_rtl)
        c0 = banner.cell(0, 0)
        _cell_shd(c0, pri_hex)
        _cell_mar(c0, 170, 170, 190, 190)
        c0.width = Cm(15.2 if len(banner.columns) == 2 else 18.4)
        p1 = c0.paragraphs[0]
        _set_p_dir(p1, is_rtl)
        p1.paragraph_format.space_after = Pt(3)
        if brand.get("org_name"):
            po = p1
            _set_run(po.add_run(brand["org_name"]), size=9.5, bold=True, color=(186, 230, 253), is_rtl=is_rtl)
            p1 = c0.add_paragraph()
            _set_p_dir(p1, is_rtl)
            p1.paragraph_format.space_after = Pt(3)
        _set_run(p1.add_run(title), size=16.5, bold=True, color=(255, 255, 255), is_rtl=is_rtl)
        if brand.get("subtitle"):
            ps = c0.add_paragraph()
            _set_p_dir(ps, is_rtl)
            ps.paragraph_format.space_after = Pt(2)
            _set_run(ps.add_run(brand["subtitle"]), size=9.5, color=(226, 232, 240), is_rtl=is_rtl)
        pm = c0.add_paragraph()
        _set_p_dir(pm, is_rtl)
        pm.paragraph_format.space_after = Pt(0)
        handles_txt = " • ".join(f"{pr['platform'].title()} @{pr['handle']}" for pr in profiles)
        meta_parts = [handles_txt, f"{analytics['date_from']} → {analytics['date_to']}", tz_name]
        if brand.get("prepared_by"):
            meta_parts.append(brand["prepared_by"])
        _set_run(pm.add_run("  |  ".join(x for x in meta_parts if x)), size=8.8, color=(186, 230, 253), is_rtl=is_rtl)

        if len(banner.columns) == 2:
            c1 = banner.cell(0, 1)
            c1.width = Cm(3.2)
            c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _cell_shd(c1, pri_hex)
            _cell_mar(c1, 100, 100, 80, 100)
            pl = c1.paragraphs[0]
            _set_p_dir(pl, is_rtl, WD_ALIGN_PARAGRAPH.CENTER)
            try:
                pl.add_run().add_picture(brand["logo_path"], width=Cm(2.3))
            except Exception:
                pass

    # Optional Custom Filter Scope Strip
    fs = analytics.get("filter_summary") or {}
    if fs.get("active"):
        sp = []
        sp.append(f"{t('النطاق:', 'Scope:')} {fs['matched']}/{fs['total']}")
        if fs.get("hashtags"):
            sp.append(f"{t('وسوم:', 'Hashtags:')} {', '.join(fs['hashtags'])}")
        if fs.get("include_keywords"):
            sp.append(f"{t('كلمات:', 'Keywords:')} {', '.join(fs['include_keywords'])}")
        if fs.get("exclude_keywords"):
            sp.append(f"{t('استبعاد:', 'Exclude:')} {', '.join(fs['exclude_keywords'])}")
        if fs.get("min_views", 0) > 0:
            sp.append(f"{t('أدنى مشاهدة:', 'Min views:')} {fs['min_views']:,}")
        p_fs = doc.add_paragraph()
        _set_p_dir(p_fs, is_rtl)
        p_fs.paragraph_format.space_before = Pt(4)
        p_fs.paragraph_format.space_after = Pt(2)
        _set_run(p_fs.add_run("  |  ".join(sp)), size=8.6, bold=True, color=_hex_to_rgb(sec_hex), is_rtl=is_rtl)

    # 2. Modern KPI Cards Grid (2x3)
    if sections.get("kpis", True):
        _heading(doc, t("1. الخلاصة التنفيذية والمؤشرات الرقمية", "1. Executive Summary & KPIs"), pri_hex, is_rtl)
        peak_v = k.get("peak_day_views") or {}
        peak_p = k.get("peak_day_posts") or {}
        peak_lbl = peak_v.get("date", "—") if peak_v.get("views", 0) > 0 else peak_p.get("date", "—")
        cards = [
            (t("إجمالي المنشورات", "Total Posts"), f"{k['total_posts']:,}", f"{k['avg_posts_per_day']}/day • {analytics['active_days']} active days", pri_hex),
            (t("إجمالي المشاهدات", "Total Views"), format_compact(k["total_views"]) if k["posts_with_views"] else "—", f"{format_compact(k['avg_views_per_viewed'])} avg/tracked" if k["posts_with_views"] else "—", sec_hex),
            (t("إجمالي التفاعلات", "Total Interactions"), f"{k['total_interactions']:,}", f"Likes/React: {k['total_likes']+k['total_reactions']:,} | Comments: {k['total_comments']:,}", acc_hex),
            (t("معدل التفاعل / المشاهدات", "Engagement Rate"), f"{k['engagement_rate_views_pct']}%" if k["total_views"] else "—", f"Avg/post: {k['avg_interactions']}", "#2A9D8F"),
            (t("يوم الذروة", "Peak Day"), peak_lbl, f"{format_compact(peak_v.get('views',0))} views" if peak_v.get("views", 0) else f"{peak_p.get('posts',0)} posts", "#6C5B7B"),
            (t("الوسوم الفريدة", "Unique Hashtags"), f"{k['hashtag_count']:,}", t("بتطبيع عربي", "Normalized") if k["hashtag_count"] else t("لا توجد وسوم", "None detected"), "#475569"),
        ]
        gt = doc.add_table(rows=2, cols=3)
        gt.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(gt, is_rtl)
        for i, (lbl, val, sub, accent_c) in enumerate(cards):
            cell = gt.rows[i // 3].cells[i % 3]
            cell.width = Cm(6.1)
            _cell_shd(cell, "F8FAFC")
            _cell_mar(cell, 90, 90, 110, 110)
            _cell_accent_border(cell, accent_c, is_rtl)
            pl = cell.paragraphs[0]
            _set_p_dir(pl, is_rtl)
            pl.paragraph_format.space_after = Pt(2)
            _set_run(pl.add_run(lbl), size=8.6, bold=True, color=(71, 85, 105), is_rtl=is_rtl)
            pv = cell.add_paragraph()
            _set_p_dir(pv, is_rtl)
            pv.paragraph_format.space_after = Pt(1)
            _set_run(pv.add_run(str(val)), size=15.5, bold=True, color=(15, 23, 42), is_rtl=False)
            ps = cell.add_paragraph()
            _set_p_dir(ps, is_rtl)
            ps.paragraph_format.space_after = Pt(0)
            _set_run(ps.add_run(sub), size=7.6, color=(100, 116, 139), is_rtl=is_rtl)

    # 3. Insights Callout
    if sections.get("insights", True) and analytics.get("insights"):
        ib = doc.add_table(rows=1, cols=1)
        ib.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(ib, is_rtl)
        ic = ib.cell(0, 0)
        ic.width = Cm(18.4)
        _cell_shd(ic, pal["bg_tint"])
        _cell_mar(ic, 90, 90, 120, 120)
        _cell_accent_border(ic, acc_hex, is_rtl)
        pt = ic.paragraphs[0]
        _set_p_dir(pt, is_rtl)
        pt.paragraph_format.space_after = Pt(3)
        _set_run(pt.add_run(t("أبرز الملاحظات والاستنتاجات", "Key Insights & Takeaways")), size=10.5, bold=True, color=pri_rgb, is_rtl=is_rtl)
        for ins in analytics["insights"]:
            p_b = ic.add_paragraph()
            _set_p_dir(p_b, is_rtl)
            p_b.paragraph_format.space_after = Pt(2)
            txt = ins["ar"] if lang == "ar" else (f"{ins['ar']} — {ins['en']}" if lang == "bilingual" else ins["en"])
            _set_run(p_b.add_run("• " + txt), size=9.2, color=(30, 41, 59), is_rtl=is_rtl)

    # 4. High-DPI Charts (rendered to temp dir)
    if sections.get("charts", True) or sections.get("heatmap", True) or sections.get("hashtags", True):
        with tempfile.TemporaryDirectory() as tmpdir:
            chart_paths = generate_all_charts(analytics, Path(tmpdir), pal, lk)
            wanted = []
            if sections.get("charts", True):
                wanted.extend(["daily_posts", "daily_views", "engagement", "formats"])
            if sections.get("heatmap", True):
                wanted.append("heatmap")
            if sections.get("hashtags", True):
                wanted.append("hashtags")
            present = [chart_paths[key] for key in wanted if key in chart_paths]
            if present:
                _heading(doc, t("2. الرسوم البيانية وتحليل الأداء", "2. Performance Graphs & Analytics"), pri_hex, is_rtl)
                for cp in present:
                    pi = doc.add_paragraph()
                    _set_p_dir(pi, is_rtl, WD_ALIGN_PARAGRAPH.CENTER)
                    pi.paragraph_format.space_before = Pt(3)
                    pi.paragraph_format.space_after = Pt(6)
                    pi.add_run().add_picture(str(cp), width=Cm(17.6))

    # 5. Daily Breakdown Table
    if sections.get("daily_table", True) and daily:
        _heading(doc, t("3. الجدول الزمني اليومي", "3. Daily Breakdown Table"), pri_hex, is_rtl)
        dt = doc.add_table(rows=1, cols=6)
        dt.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(dt, is_rtl)
        _tbl_borders(dt)
        headers = [t("التاريخ", "Date"), t("المنشورات", "Posts"), t("المشاهدات", "Views"), t("الإعجاب/التفاعل", "Likes/React"), t("التعليقات", "Comments"), t("الإجمالي", "Total")]
        widths = [Cm(3.6), Cm(2.2), Cm(3.4), Cm(3.4), Cm(2.5), Cm(3.3)]
        _repeat_header_row(dt.rows[0])
        for i, h in enumerate(headers):
            c = dt.rows[0].cells[i]
            c.width = widths[i]
            _cell_shd(c, pri_hex)
            _cell_mar(c, 55, 55, 60, 60)
            p = c.paragraphs[0]
            _set_p_dir(p, is_rtl, WD_ALIGN_PARAGRAPH.CENTER)
            _set_run(p.add_run(h), size=9.0, bold=True, color=(255, 255, 255), is_rtl=is_rtl)
        peak_d = (k.get("peak_day_views") or {}).get("date")
        for idx, d in enumerate(daily, 1):
            if d["posts"] == 0 and len(daily) > 31:
                continue
            row = dt.add_row()
            vals = [d["date"], str(d["posts"]), f"{d['views']:,}", f"{d['likes']+d['reactions']:,}", f"{d['comments']:,}", f"{d['interactions']:,}"]
            bg = "FEF3C7" if (peak_d and d["date"] == peak_d and d["views"] > 0) else ("F8FAFC" if idx % 2 == 0 else "FFFFFF")
            for i, v in enumerate(vals):
                c = row.cells[i]
                c.width = widths[i]
                _cell_shd(c, bg)
                _cell_mar(c, 42, 42, 55, 55)
                p = c.paragraphs[0]
                _set_p_dir(p, False, WD_ALIGN_PARAGRAPH.CENTER)
                _set_run(p.add_run(v), size=8.6, bold=(i in (1, 2)), color=(15, 23, 42), is_rtl=False)

    # 6. Top N Posts Table
    top_n = int((analytics.get("filter_summary") or {}).get("top_n") or 10)
    if sections.get("top_posts", True) and analytics.get("top_by_views"):
        _heading(doc, t(f"4. أبرز {top_n} منشورات أداءً", f"4. Top {top_n} Performing Posts"), pri_hex, is_rtl)
        tt = doc.add_table(rows=1, cols=5)
        tt.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(tt, is_rtl)
        _tbl_borders(tt)
        headers = ["#", t("التاريخ", "Date"), t("النوع", "Type"), t("مشاهدات / تفاعل", "Views / Interact"), t("النص والرابط", "Caption & Link")]
        widths = [Cm(0.9), Cm(2.4), Cm(2.0), Cm(3.5), Cm(9.6)]
        _repeat_header_row(tt.rows[0])
        for i, h in enumerate(headers):
            c = tt.rows[0].cells[i]
            c.width = widths[i]
            _cell_shd(c, pri_hex)
            _cell_mar(c, 50, 50, 55, 55)
            p = c.paragraphs[0]
            _set_p_dir(p, is_rtl, WD_ALIGN_PARAGRAPH.CENTER if i < 4 else (WD_ALIGN_PARAGRAPH.RIGHT if is_rtl else WD_ALIGN_PARAGRAPH.LEFT))
            _set_run(p.add_run(h), size=8.8, bold=True, color=(255, 255, 255), is_rtl=is_rtl)
        for idx, tp in enumerate(analytics["top_by_views"][:top_n], 1):
            row = tt.add_row()
            tlbl = TYPE_MAP.get(tp.get("post_type", ""), (tp.get("post_type", ""), tp.get("post_type", "")))[0 if is_rtl else 1]
            ti = int(tp.get("likes") or 0) + int(tp.get("comments") or 0) + int(tp.get("reactions") or 0)
            vw = f"{tp['views']:,}" if tp.get("views") is not None else "—"
            vals = [str(idx), tp.get("date_key", ""), tlbl, f"{vw} / {ti:,}"]
            bg = "F8FAFC" if idx % 2 == 0 else "FFFFFF"
            for i, v in enumerate(vals):
                c = row.cells[i]
                c.width = widths[i]
                _cell_shd(c, bg)
                _cell_mar(c, 42, 42, 50, 50)
                p = c.paragraphs[0]
                _set_p_dir(p, is_rtl and i == 2, WD_ALIGN_PARAGRAPH.CENTER)
                _set_run(p.add_run(v), size=8.3, bold=(i == 0), color=(30, 41, 59), is_rtl=(is_rtl and i == 2))
            cl = row.cells[4]
            cl.width = widths[4]
            _cell_shd(cl, bg)
            _cell_mar(cl, 42, 42, 55, 55)
            pl = cl.paragraphs[0]
            _set_p_dir(pl, is_rtl)
            cap = (tp.get("caption") or "").replace("\n", " ").strip()
            snippet = (cap[:90] + "…") if len(cap) > 90 else cap
            _set_run(pl.add_run(snippet + "  "), size=8.2, color=(51, 65, 85), is_rtl=is_rtl)
            _add_hyperlink(pl, tp.get("url", "#"), t("[فتح]", "[Open]"), size=8.0)

    # 7. Thumbnail Gallery
    if sections.get("gallery", True) and posts:
        doc.add_page_break()
        _heading(doc, f"{t('5. معرض المواد المنشورة', '5. Posts Thumbnail Gallery')} ({len(posts)})", pri_hex, is_rtl)
        cols = int(brand.get("gallery_cols", 3) or 3)
        cell_w = Cm(18.4 / cols)
        max_img_w = (18.4 / cols) - 0.7
        rows_n = (len(posts) + cols - 1) // cols
        gal = doc.add_table(rows=rows_n, cols=cols)
        gal.alignment = WD_TABLE_ALIGNMENT.CENTER
        _tbl_rtl(gal, is_rtl)
        _tbl_borders(gal, color="E2E8F0", sz="4")
        for idx, p in enumerate(posts):
            c = gal.rows[idx // cols].cells[idx % cols]
            c.width = cell_w
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            _cell_mar(c, 50, 50, 45, 45)
            _cell_shd(c, "FFFFFF")
            pi = c.paragraphs[0]
            _set_p_dir(pi, is_rtl, WD_ALIGN_PARAGRAPH.CENTER)
            pi.paragraph_format.space_after = Pt(2)
            tp = p.get("local_thumb", "")
            if tp and os.path.exists(tp):
                try:
                    with Image.open(tp) as im:
                        iw, ih = im.size
                    ratio = min(max_img_w / iw, 4.3 / ih)
                    pi.add_run().add_picture(tp, width=Cm(iw * ratio))
                except Exception:
                    _set_run(pi.add_run("[IMG]"), size=8, color=(148, 163, 184), is_rtl=False)
            pc = c.add_paragraph()
            _set_p_dir(pc, is_rtl, WD_ALIGN_PARAGRAPH.CENTER)
            pc.paragraph_format.space_after = Pt(1)
            tlbl = TYPE_MAP.get(p.get("post_type", ""), (p.get("post_type", ""), p.get("post_type", "")))[0 if is_rtl else 1]
            _add_hyperlink(pc, p.get("url", "#"), f"#{str(p.get('post_id',''))[:7]}", size=7.8)
            stats_s = f" | {tlbl}"
            if p.get("views") is not None:
                stats_s += f" | {format_compact(p['views'])}v"
            lr = int(p.get("likes") or 0) + int(p.get("reactions") or 0)
            if lr:
                stats_s += f" | {format_compact(lr)}♥"
            _set_run(pc.add_run(stats_s), size=7.2, color=(71, 85, 105), is_rtl=is_rtl)
            pd = c.add_paragraph()
            _set_p_dir(pd, False, WD_ALIGN_PARAGRAPH.CENTER)
            pd.paragraph_format.space_after = Pt(0)
            _set_run(pd.add_run(p.get("datetime_local", "")), size=7.0, color=(100, 116, 139), is_rtl=False)
        rem = len(posts) % cols
        if rem:
            for ec in range(rem, cols):
                cell = gal.rows[rows_n - 1].cells[ec]
                cell.width = cell_w
                _cell_shd(cell, "F8FAFC")

    # Footer Note
    pf = doc.add_paragraph()
    _set_p_dir(pf, is_rtl)
    pf.paragraph_format.space_before = Pt(12)
    note = brand.get("footer_note") or t(
        f"أُعدّ التقرير عبر Social Report Studio ({tz_name}) للفترة {analytics['date_from']} – {analytics['date_to']}.",
        f"Generated with Social Report Studio ({tz_name}) covering {analytics['date_from']} – {analytics['date_to']}.",
    )
    _set_run(pf.add_run(note), size=8.3, color=(100, 116, 139), is_rtl=is_rtl)

    doc.save(str(out_path))
    return out_path
