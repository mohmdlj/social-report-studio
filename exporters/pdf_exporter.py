"""Deterministic vector PDF exporter using Playwright (system Chrome/Edge channel)."""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from connectors.instagram import detect_browser_channel
from exporters.html_builder import build_report_html


def export_pdf(
    *,
    title: str,
    analytics: dict[str, Any],
    posts: list[dict[str, Any]],
    brand: dict[str, Any],
    sections: dict[str, bool],
    out_path: Path,
    tz_name: str = "Asia/Beirut",
) -> Path:
    """Compile crisp, vector, tagged PDF from single-source HTML+SVG report."""
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_doc = build_report_html(
        title=title,
        analytics=analytics,
        posts=posts,
        brand=brand,
        sections=sections,
        tz_name=tz_name,
        interactive=False,
        for_pdf=True,
        inline_images=True,
    )

    page_size = brand.get("page_size", "A4")
    width_mm, height_mm = ("210mm", "297mm") if page_size == "A4" else ("215.9mm", "279.4mm")
    safe_title = html.escape(title[:80])
    dir_attr = "rtl" if brand.get("language", "ar") in ("ar", "bilingual") else "ltr"
    footer_tpl = (
        f'<div dir="{dir_attr}" style="width:100%;font-size:8px;color:#64748B;font-family:Segoe UI,Arial,sans-serif;'
        f'padding:0 12mm;display:flex;justify-content:space-between;">'
        f'<span>{safe_title}</span>'
        f'<span dir="ltr"><span class="pageNumber"></span> / <span class="totalPages"></span></span>'
        f'</div>'
    )

    channel = detect_browser_channel()
    with sync_playwright() as pw:
        launch_kw: dict[str, Any] = {
            "headless": True,
            "args": ["--disable-gpu", "--no-sandbox", "--font-render-hinting=none"],
        }
        if channel:
            launch_kw["channel"] = channel
        try:
            browser = pw.chromium.launch(**launch_kw)
        except Exception:
            launch_kw.pop("channel", None)
            browser = pw.chromium.launch(**launch_kw)
        try:
            ctx = browser.new_context(viewport={"width": 794, "height": 1123}, device_scale_factor=1.0)
            page = ctx.new_page()
            # Block external network noise during offline compilation
            page.route(
                "**/*",
                lambda route: route.continue_()
                if route.request.url.startswith(("data:", "about:", "file:"))
                else route.abort(),
            )
            page.set_content(html_doc, wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.pdf(
                path=str(out_path),
                width=width_mm,
                height=height_mm,
                print_background=True,
                prefer_css_page_size=True,
                tagged=True,
                display_header_footer=True,
                header_template="<div></div>",
                footer_template=footer_tpl,
                margin={"top": "11mm", "right": "10mm", "bottom": "14mm", "left": "10mm"},
            )
            ctx.close()
        finally:
            browser.close()

    return out_path
