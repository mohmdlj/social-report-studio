"""Executive multi-sheet Excel (.xlsx) workbook with live formulas, native charts, and data bars."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from exporters.html_builder import resolve_palette


def _fill(hex_c: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_c.lstrip("#"))


def _thin_border() -> Border:
    s = Side(border_style="thin", color="CBD5E1")
    return Border(left=s, right=s, top=s, bottom=s)


def export_xlsx(
    *,
    title: str,
    analytics: dict[str, Any],
    posts: list[dict[str, Any]],
    brand: dict[str, Any],
    out_path: Path,
    tz_name: str = "Asia/Beirut",
) -> Path:
    """Create executive multi-sheet Excel workbook with dynamic formulas & native charts."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pal = resolve_palette(brand)
    pri = pal["primary"].lstrip("#")
    sec = pal["secondary"].lstrip("#")
    acc = pal["accent"].lstrip("#")
    is_rtl = brand.get("language", "ar") in ("ar", "bilingual")

    wb = Workbook()
    # ---- Sheet 1: Summary ----
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.views.sheetView[0].showGridLines = False
    if is_rtl:
        ws_sum.views.sheetView[0].rightToLeft = True

    ws_sum.merge_cells("A1:F1")
    ws_sum["A1"] = title
    ws_sum["A1"].font = Font(name="Segoe UI", size=16, bold=True, color="FFFFFF")
    ws_sum["A1"].fill = _fill(pri)
    ws_sum["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws_sum.row_dimensions[1].height = 38

    ws_sum.merge_cells("A2:F2")
    ws_sum["A2"] = f"{brand.get('org_name','')}  |  {analytics['date_from']} to {analytics['date_to']}  |  {tz_name}".strip(" |")
    ws_sum["A2"].font = Font(name="Segoe UI", size=10, color="E2E8F0")
    ws_sum["A2"].fill = _fill(sec)
    ws_sum["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws_sum.row_dimensions[2].height = 22

    # KPI table powered by live formulas referencing 'All Posts'!
    n_posts = len(posts)
    last_row = max(2, n_posts + 1)
    kpi_defs = [
        ("Total Posts", f"=COUNTA('All Posts'!C2:C{last_row})", "#,##0"),
        ("Total Views", f"=SUM('All Posts'!G2:G{last_row})", "#,##0"),
        ("Avg Views / Post", f"=IFERROR(AVERAGE('All Posts'!G2:G{last_row}),0)", "#,##0"),
        ("Total Likes", f"=SUM('All Posts'!H2:H{last_row})", "#,##0"),
        ("Total Comments", f"=SUM('All Posts'!I2:I{last_row})", "#,##0"),
        ("Total Reactions", f"=SUM('All Posts'!J2:J{last_row})", "#,##0"),
        ("Total Interactions", f"=SUM('All Posts'!K2:K{last_row})", "#,##0"),
        ("Engagement Rate (vs Views)", f"=IFERROR(B10/B5,0)", "0.00%"),
    ]
    ws_sum["A4"] = "Metric"
    ws_sum["B4"] = "Value"
    for col in ("A", "B"):
        c = ws_sum[f"{col}4"]
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center", vertical="center")
    for idx, (label, formula, num_fmt) in enumerate(kpi_defs, start=5):
        ws_sum[f"A{idx}"] = label
        ws_sum[f"A{idx}"].font = Font(name="Segoe UI", size=10, bold=True, color="0F172A")
        ws_sum[f"A{idx}"].fill = _fill("F8FAFC" if idx % 2 == 0 else "FFFFFF")
        ws_sum[f"A{idx}"].border = _thin_border()
        cell = ws_sum[f"B{idx}"]
        cell.value = formula
        cell.number_format = num_fmt
        cell.font = Font(name="Segoe UI", size=11, bold=True, color=pri)
        cell.fill = _fill("F8FAFC" if idx % 2 == 0 else "FFFFFF")
        cell.border = _thin_border()
        cell.alignment = Alignment(horizontal="right", vertical="center")
    # Fix engagement rate row reference (Total Views = B6, Total Interactions = B11)
    ws_sum["B12"].value = "=IFERROR(B11/B6,0)"

    # Format Breakdown mini-table
    ws_sum["D4"] = "Format"
    ws_sum["E4"] = "Count"
    ws_sum["F4"] = "Total Views"
    for col in ("D", "E", "F"):
        c = ws_sum[f"{col}4"]
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center", vertical="center")
    for i, f in enumerate(analytics.get("formats", []), start=5):
        ws_sum[f"D{i}"] = f["type"].title()
        ws_sum[f"E{i}"] = f"=COUNTIF('All Posts'!D2:D{last_row},\"{f['type']}\")"
        ws_sum[f"F{i}"] = f"=SUMIF('All Posts'!D2:D{last_row},\"{f['type']}\",'All Posts'!G2:G{last_row})"
        ws_sum[f"F{i}"].number_format = "#,##0"
        for col in ("D", "E", "F"):
            ws_sum[f"{col}{i}"].border = _thin_border()
            ws_sum[f"{col}{i}"].fill = _fill("F8FAFC" if i % 2 == 0 else "FFFFFF")

    for col, w in [("A", 28), ("B", 20), ("C", 4), ("D", 16), ("E", 12), ("F", 18)]:
        ws_sum.column_dimensions[col].width = w

    # Native Format Bar Chart on Summary
    fmt_n = len(analytics.get("formats", []))
    if fmt_n > 0:
        bc = BarChart()
        bc.type = "col"
        bc.title = "Posts by Format"
        bc.style = 10
        data_ref = Reference(ws_sum, min_col=5, min_row=4, max_row=4 + fmt_n)
        cats_ref = Reference(ws_sum, min_col=4, min_row=5, max_row=4 + fmt_n)
        bc.add_data(data_ref, titles_from_data=True)
        bc.set_categories(cats_ref)
        bc.legend = None
        bc.series[0].graphicalProperties.solidFill = pri
        bc.width = 16
        bc.height = 9
        ws_sum.add_chart(bc, "A14")

    # ---- Sheet 2: Daily Stats ----
    ws_day = wb.create_sheet("Daily Stats")
    ws_day.freeze_panes = "A2"
    headers_day = ["Date", "Posts", "Views", "Likes", "Comments", "Reactions", "Total Interactions"]
    ws_day.append(headers_day)
    for col_i in range(1, len(headers_day) + 1):
        c = ws_day.cell(1, col_i)
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center")

    daily = analytics.get("daily", [])
    for r_i, d in enumerate(daily, start=2):
        ws_day.append([d["date"], d["posts"], d["views"], d["likes"], d["comments"], d["reactions"], f"=D{r_i}+E{r_i}+F{r_i}"])
        for c_i in range(2, 8):
            ws_day.cell(r_i, c_i).number_format = "#,##0"
    for col_i, w in enumerate([14, 10, 15, 13, 13, 13, 19], 1):
        ws_day.column_dimensions[get_column_letter(col_i)].width = w

    if len(daily) > 0:
        lc = LineChart()
        lc.title = "Daily Views Trend"
        lc.style = 10
        lc.y_axis.title = "Views"
        data_ref = Reference(ws_day, min_col=3, min_row=1, max_row=1 + len(daily))
        cats_ref = Reference(ws_day, min_col=1, min_row=2, max_row=1 + len(daily))
        lc.add_data(data_ref, titles_from_data=True)
        lc.set_categories(cats_ref)
        lc.series[0].graphicalProperties.line.solidFill = pri
        lc.series[0].graphicalProperties.line.width = 25000
        lc.legend = None
        lc.width = 21
        lc.height = 10
        ws_day.add_chart(lc, "I2")

        vc = BarChart()
        vc.title = "Daily Publishing Volume"
        vc.style = 10
        d_ref2 = Reference(ws_day, min_col=2, min_row=1, max_row=1 + len(daily))
        vc.add_data(d_ref2, titles_from_data=True)
        vc.set_categories(cats_ref)
        vc.series[0].graphicalProperties.solidFill = acc
        vc.legend = None
        vc.width = 21
        vc.height = 9
        ws_day.add_chart(vc, "I22")

    # ---- Sheet 3: All Posts ----
    ws_all = wb.create_sheet("All Posts")
    ws_all.freeze_panes = "A2"
    all_headers = [
        "Platform", "Page", "Post ID", "Type", "Date/Time", "Date",
        "Views", "Likes", "Comments", "Reactions", "Total Interactions",
        "Eng % (Views)", "Hashtags", "Link", "Caption",
    ]
    ws_all.append(all_headers)
    for col_i in range(1, len(all_headers) + 1):
        c = ws_all.cell(1, col_i)
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center")

    for r_i, p in enumerate(posts, start=2):
        url = p.get("url", "")
        ws_all.append([
            p.get("platform", ""),
            f"@{p.get('page_handle','')}",
            p.get("post_id", ""),
            p.get("post_type", ""),
            p.get("datetime_local", ""),
            p.get("date_key", ""),
            p.get("views") if p.get("views") is not None else 0,
            int(p.get("likes") or 0),
            int(p.get("comments") or 0),
            int(p.get("reactions") or 0),
            f"=H{r_i}+I{r_i}+J{r_i}",
            f"=IF(G{r_i}>0,K{r_i}/G{r_i},0)",
            " ".join(p.get("hashtags") or []),
            f'=HYPERLINK("{url}","Open Post")' if url else "",
            (p.get("caption") or "").replace("\r\n", " ").replace("\n", " "),
        ])
        for ci in (7, 8, 9, 10, 11):
            ws_all.cell(r_i, ci).number_format = "#,##0"
        ws_all.cell(r_i, 12).number_format = "0.00%"
        ws_all.cell(r_i, 14).font = Font(color="0284C7", underline="single", bold=True)

    ws_all.auto_filter.ref = f"A1:O{max(1, len(posts) + 1)}"
    if len(posts) > 0:
        ws_all.conditional_formatting.add(f"G2:G{len(posts)+1}", DataBarRule(start_type="num", start_value=0, end_type="max", color=sec))
        ws_all.conditional_formatting.add(f"K2:K{len(posts)+1}", DataBarRule(start_type="num", start_value=0, end_type="max", color=acc))

    for col_i, w in enumerate([11, 16, 14, 11, 17, 12, 13, 11, 11, 11, 18, 13, 24, 12, 55], 1):
        ws_all.column_dimensions[get_column_letter(col_i)].width = w

    # ---- Sheet 4: Top Posts ----
    ws_top = wb.create_sheet("Top Posts")
    ws_top.freeze_panes = "A2"
    top_h = ["Rank", "Date", "Platform", "Type", "Views", "Likes", "Comments", "Reactions", "Interactions", "Link", "Caption"]
    ws_top.append(top_h)
    for col_i in range(1, len(top_h) + 1):
        c = ws_top.cell(1, col_i)
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center")
    for idx, tp in enumerate(analytics.get("top_by_views", [])[:15], start=1):
        ti = int(tp.get("likes") or 0) + int(tp.get("comments") or 0) + int(tp.get("reactions") or 0)
        url = tp.get("url", "")
        ws_top.append([
            idx,
            tp.get("date_key", ""),
            tp.get("platform", ""),
            tp.get("post_type", ""),
            tp.get("views") or 0,
            tp.get("likes", 0),
            tp.get("comments", 0),
            tp.get("reactions", 0),
            ti,
            f'=HYPERLINK("{url}","Open")' if url else "",
            (tp.get("caption") or "").replace("\n", " ")[:240],
        ])
        for ci in (5, 6, 7, 8, 9):
            ws_top.cell(idx + 1, ci).number_format = "#,##0"
        ws_top.cell(idx + 1, 10).font = Font(color="0284C7", underline="single", bold=True)
    for col_i, w in enumerate([7, 13, 12, 11, 13, 11, 11, 11, 14, 10, 52], 1):
        ws_top.column_dimensions[get_column_letter(col_i)].width = w

    # ---- Sheet 5: Hashtags ----
    ws_ht = wb.create_sheet("Hashtags")
    ws_ht.freeze_panes = "A2"
    ws_ht.append(["Hashtag", "Posts Count", "Total Views", "Total Interactions"])
    for col_i in range(1, 5):
        c = ws_ht.cell(1, col_i)
        c.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
        c.fill = _fill(pri)
        c.alignment = Alignment(horizontal="center")
    hts = analytics.get("hashtags", [])
    if hts:
        for h in hts:
            ws_ht.append([h["tag"], h["count"], h["views"], h["interactions"]])
    else:
        ws_ht.append(["No hashtags (#) detected in this period", 0, 0, 0])
    for col_i, w in enumerate([28, 14, 16, 18], 1):
        ws_ht.column_dimensions[get_column_letter(col_i)].width = w

    wb.save(str(out_path))
    return out_path
