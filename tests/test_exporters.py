import json
from pathlib import Path
import fitz  # pymupdf
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from exporters.docx_exporter import export_docx
from exporters.html_builder import build_report_html
from exporters.pdf_exporter import export_pdf
from exporters.pptx_exporter import export_pptx
from exporters.raw_exporter import export_csv, export_json
from exporters.xlsx_exporter import export_xlsx
from pipeline.analytics import compute_analytics

REAL_IG = Path(r"C:\Users\semia\.gemini\antigravity\brain\1b8047c3-dc94-4038-bc5e-f63c9a95559e\scratch\iftiradiya_nov30_dec21.json")
THUMBS_DIR = Path(r"C:\Users\semia\.gemini\antigravity\brain\1b8047c3-dc94-4038-bc5e-f63c9a95559e\scratch\iftiradiya_full_thumbs_jpg")


def _sample_data(limit=12):
    raw = json.loads(REAL_IG.read_text(encoding="utf-8"))["posts"][-limit:]
    posts = []
    for p in raw:
        t = THUMBS_DIR / f"{p['id']}.jpg"
        posts.append({
            "platform": "instagram",
            "page_handle": "iftiradiya",
            "post_id": p["id"],
            "url": p["url"],
            "post_type": p["type"],
            "datetime_utc": p["datetime_utc"],
            "datetime_local": p["datetime_local"],
            "date_key": p["date_key"],
            "caption": p["caption"],
            "views": p["views"],
            "likes": p["likes"],
            "comments": p["comments"],
            "reactions": 0,
            "hashtags": [],
            "local_thumb": str(t) if t.exists() else "",
        })
    profiles = [{"platform": "instagram", "handle": "iftiradiya", "followers": 95949, "verified": True}]
    an = compute_analytics(posts, profiles=profiles)
    brand = {
        "org_name": "Media Insights Team",
        "prepared_by": "Social Report Studio Test",
        "subtitle": "Modern UI Verification Report",
        "palette_id": "ocean",
        "language": "ar",
        "page_size": "A4",
        "gallery_cols": 3,
    }
    sections = {
        "cover": True, "kpis": True, "insights": True, "charts": True,
        "heatmap": True, "hashtags": True, "daily_table": True,
        "top_posts": True, "all_posts_table": True, "gallery": True,
    }
    return posts, an, brand, sections


def test_all_7_exporters(tmp_path: Path):
    posts, an, brand, sections = _sample_data(12)
    title = "تقرير اختبار صفحة افتراضية (@iftiradiya)"

    # 1. HTML
    html_doc = build_report_html(title=title, analytics=an, posts=posts, brand=brand, sections=sections, interactive=True)
    html_path = tmp_path / "report.html"
    html_path.write_text(html_doc, encoding="utf-8")
    assert html_path.stat().st_size > 10_000
    assert "<svg" in html_doc

    # 2. Vector PDF
    pdf_path = export_pdf(title=title, analytics=an, posts=posts, brand=brand, sections=sections, out_path=tmp_path / "report.pdf")
    assert pdf_path.exists() and pdf_path.stat().st_size > 20_000
    with fitz.open(str(pdf_path)) as doc:
        assert len(doc) >= 2
        text_all = "".join(pg.get_text() for pg in doc)
        assert "iftiradiya" in text_all  # selectable vector text!

    # 3. DOCX
    docx_path = export_docx(title=title, analytics=an, posts=posts, brand=brand, sections=sections, out_path=tmp_path / "report.docx")
    assert docx_path.exists() and docx_path.stat().st_size > 30_000
    wd = Document(str(docx_path))
    assert len(wd.tables) >= 4

    # 4. XLSX
    xlsx_path = export_xlsx(title=title, analytics=an, posts=posts, brand=brand, out_path=tmp_path / "report.xlsx")
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 8_000
    wb = load_workbook(str(xlsx_path))
    assert set(wb.sheetnames) == {"Summary", "Daily Stats", "All Posts", "Top Posts", "Hashtags"}
    assert str(wb["Summary"]["B5"].value).startswith("=COUNTA")
    assert len(wb["Daily Stats"]._charts) == 2

    # 5. PPTX
    pptx_path = export_pptx(title=title, analytics=an, posts=posts, brand=brand, sections=sections, out_path=tmp_path / "report.pptx")
    assert pptx_path.exists() and pptx_path.stat().st_size > 30_000
    prs = Presentation(str(pptx_path))
    assert len(prs.slides) >= 5

    # 6. CSV (UTF-8 BOM)
    csv_path = export_csv(posts, tmp_path / "report.csv")
    assert csv_path.read_bytes().startswith(b"\xef\xbb\xbf")

    # 7. JSON
    json_path = export_json(posts, an, {"title": title}, tmp_path / "report.json")
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(loaded["posts"]) == 12
