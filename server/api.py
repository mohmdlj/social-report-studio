"""Narrow, token-authenticated localhost FastAPI server powering Social Report Studio."""
from __future__ import annotations

import os
import secrets
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from config import APP_NAME, APP_VERSION, COLOR_PALETTES, COMMON_TIMEZONES, DEFAULT_EXPORT_DIR, DEFAULT_TIMEZONE, FRONTEND_DIR, THUMBS_DIR
from connectors.instagram import detect_browser_channel, open_interactive_login, session_dir_for, verify_session
from exporters.docx_exporter import export_docx
from exporters.html_builder import build_report_html
from exporters.pdf_exporter import export_pdf
from exporters.pptx_exporter import export_pptx
from exporters.raw_exporter import export_csv, export_json
from exporters.xlsx_exporter import export_xlsx
from pipeline.analytics import compute_analytics
from pipeline.text_normalize import detect_page, expand_filename_template, extract_hashtags, extract_top_terms, matches_filters, normalize_hashtag
from server import dialogs, job_manager, storage
from server.schemas import (
    ExportRequest,
    FavoritePageRequest,
    LoginAccountRequest,
    OpenPathRequest,
    OpenUrlRequest,
    PreviewRequest,
    SaveTemplateRequest,
    StartJobRequest,
)

APP_TOKEN = os.environ.get("SRS_APP_TOKEN") or secrets.token_urlsafe(24)

app = FastAPI(title=APP_NAME, version=APP_VERSION, docs_url=None, redoc_url=None)


def require_token(request: Request, x_app_token: Optional[str] = Header(default=None)):
    tok = x_app_token or request.query_params.get("token")
    if not tok or not secrets.compare_digest(tok, APP_TOKEN):
        raise HTTPException(status_code=401, detail="Unauthorized local session token.")


def _filter_posts(
    posts: list[dict[str, Any]],
    filters: dict[str, Any],
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> list[dict[str, Any]]:
    out = []
    pages_filter = {x.lower() for x in (filters.get("pages_filter") or []) if x.strip()}
    for p in posts:
        if p.get("pinned") and not filters.get("include_pinned", False):
            continue
        dk = p.get("date_key", "")
        if date_from and dk and dk < date_from and not (p.get("pinned") and filters.get("include_pinned", False)):
            continue
        if date_to and dk and dk > date_to and not (p.get("pinned") and filters.get("include_pinned", False)):
            continue
        if pages_filter:
            pkey = f"{p.get('platform','')}:{p.get('page_handle','')}".lower()
            if pkey not in pages_filter:
                continue
        ti = int(p.get("likes") or 0) + int(p.get("comments") or 0) + int(p.get("reactions") or 0)
        if matches_filters(
            post_text=p.get("caption", ""),
            post_type=p.get("post_type", ""),
            hashtags=filters.get("hashtags", []),
            hashtag_mode=filters.get("hashtag_mode", "any"),
            exclude_hashtags=filters.get("exclude_hashtags", []),
            include_keywords=filters.get("include_keywords", []),
            keyword_mode=filters.get("keyword_mode", "any"),
            exclude_keywords=filters.get("exclude_keywords", []),
            allowed_types=filters.get("content_types") or None,
            arabic_normalize=bool(filters.get("arabic_normalize", True)),
            views=p.get("views"),
            interactions=ti,
            min_views=int(filters.get("min_views") or 0),
            min_interactions=int(filters.get("min_interactions") or 0),
        ):
            out.append(p)
    return out


def _build_filter_summary(filters: dict[str, Any], matched: int, total: int, eff_from: str, eff_to: str, job_from: str, job_to: str) -> dict[str, Any]:
    tags = [t for t in (filters.get("hashtags") or []) if t.strip()]
    exc_tags = [t for t in (filters.get("exclude_hashtags") or []) if t.strip()]
    inc_kw = [k for k in (filters.get("include_keywords") or []) if k.strip()]
    exc_kw = [k for k in (filters.get("exclude_keywords") or []) if k.strip()]
    pages_f = [p for p in (filters.get("pages_filter") or []) if p.strip()]
    types_f = filters.get("content_types") or []
    all_types = {"reel", "video", "photo", "carousel", "text", "audio"}
    types_restricted = bool(types_f) and set(t.lower() for t in types_f) != all_types
    sub_date = (eff_from != job_from) or (eff_to != job_to)
    min_v = int(filters.get("min_views") or 0)
    min_i = int(filters.get("min_interactions") or 0)
    active = any([tags, exc_tags, inc_kw, exc_kw, pages_f, types_restricted, sub_date, min_v > 0, min_i > 0])
    return {
        "active": active,
        "matched": matched,
        "total": total,
        "date_from": eff_from,
        "date_to": eff_to,
        "sub_date": sub_date,
        "hashtags": tags,
        "hashtag_mode": filters.get("hashtag_mode", "any"),
        "exclude_hashtags": exc_tags,
        "include_keywords": inc_kw,
        "keyword_mode": filters.get("keyword_mode", "any"),
        "exclude_keywords": exc_kw,
        "content_types": types_f if types_restricted else [],
        "pages_filter": pages_f,
        "min_views": min_v,
        "min_interactions": min_i,
        "top_n": int(filters.get("top_n") or 10),
    }


def _prepare_report_context(
    job_id: str,
    title_override: Optional[str] = None,
    date_from_override: Optional[str] = None,
    date_to_override: Optional[str] = None,
    filters_override: Optional[dict[str, Any]] = None,
    brand_override: Optional[dict[str, Any]] = None,
    sections_override: Optional[dict[str, bool]] = None,
    compare_job_id: Optional[str] = None,
):
    job = storage.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Report job not found.")

    opts = job.get("options", {})
    filters = filters_override if filters_override is not None else opts.get("filters", {})
    brand = brand_override if brand_override is not None else opts.get("brand", {})
    sections = sections_override if sections_override is not None else opts.get("sections", {})
    title = title_override or job["title"]

    eff_from = date_from_override or job["date_from"]
    eff_to = date_to_override or job["date_to"]
    if eff_to < eff_from:
        eff_from, eff_to = eff_to, eff_from

    raw_posts = job.get("posts", [])
    filtered_posts = _filter_posts(raw_posts, filters, date_from=eff_from, date_to=eff_to)
    compare_posts = None
    cid = compare_job_id or opts.get("compare_job_id")
    if cid:
        cjob = storage.get_job(cid)
        if cjob:
            compare_posts = _filter_posts(cjob.get("posts", []), filters)

    analytics = compute_analytics(
        filtered_posts,
        date_from=eff_from,
        date_to=eff_to,
        profiles=job.get("profiles", []),
        compare_posts=compare_posts,
    )
    analytics["filter_summary"] = _build_filter_summary(
        filters, len(filtered_posts), len(raw_posts), eff_from, eff_to, job["date_from"], job["date_to"]
    )
    return job, title, brand, sections, filters, filtered_posts, analytics


# ---- Meta / Bootstrap ----
@app.get("/api/bootstrap", dependencies=[Depends(require_token)])
def bootstrap():
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "default_timezone": DEFAULT_TIMEZONE,
        "timezones": COMMON_TIMEZONES,
        "palettes": list(COLOR_PALETTES.values()),
        "default_export_dir": storage.get_setting("last_export_dir", str(DEFAULT_EXPORT_DIR)),
        "ui_lang": storage.get_setting("ui_lang", "en"),
        "browser_channel": detect_browser_channel() or "bundled-chromium",
        "accounts": storage.list_accounts(),
        "favorites": storage.list_favorites(),
        "templates": storage.list_templates(),
        "jobs": storage.list_jobs(30),
    }


@app.post("/api/settings/ui-lang", dependencies=[Depends(require_token)])
def set_ui_lang(payload: dict[str, str]):
    lang = payload.get("lang", "en")
    if lang not in ("en", "ar"):
        raise HTTPException(status_code=422, detail="Language must be 'en' or 'ar'.")
    storage.set_setting("ui_lang", lang)
    return {"ok": True, "lang": lang}


# ---- Accounts (Instagram persistent login) ----
@app.get("/api/accounts", dependencies=[Depends(require_token)])
def api_list_accounts():
    return {"accounts": storage.list_accounts()}


@app.post("/api/accounts/instagram/login", dependencies=[Depends(require_token)])
def api_ig_login(req: LoginAccountRequest):
    aid = req.account_id or None
    existing = storage.upsert_account(label=req.label.strip(), platform="instagram", status="pending", account_id=aid)
    res = open_interactive_login(existing["id"], timeout_sec=300)
    status = "connected" if res["ok"] else "needs_login"
    storage.update_account_status(existing["id"], status, res.get("username", ""))
    return {"ok": res["ok"], "account": {**existing, "status": status, "username": res.get("username", "")}}


@app.post("/api/accounts/{account_id}/verify", dependencies=[Depends(require_token)])
def api_ig_verify(account_id: str):
    res = verify_session(account_id)
    storage.update_account_status(account_id, "connected" if res["connected"] else "needs_login")
    return res


@app.delete("/api/accounts/{account_id}", dependencies=[Depends(require_token)])
def api_delete_account(account_id: str):
    prof_dir = session_dir_for(account_id)
    if prof_dir.exists():
        shutil.rmtree(prof_dir, ignore_errors=True)
    storage.delete_account(account_id)
    return {"ok": True}


# ---- Favorites ----
@app.get("/api/favorites", dependencies=[Depends(require_token)])
def api_list_favorites():
    return {"favorites": storage.list_favorites()}


@app.post("/api/favorites", dependencies=[Depends(require_token)])
def api_add_favorite(req: FavoritePageRequest):
    try:
        info = detect_page(req.url)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    fav = storage.add_favorite(info["platform"], info["handle"], info["url"], req.label.strip())
    return {"favorite": fav}


@app.delete("/api/favorites/{fav_id}", dependencies=[Depends(require_token)])
def api_del_favorite(fav_id: str):
    storage.delete_favorite(fav_id)
    return {"ok": True}


# ---- Templates ----
@app.get("/api/templates", dependencies=[Depends(require_token)])
def api_list_templates():
    return {"templates": storage.list_templates()}


@app.post("/api/templates", dependencies=[Depends(require_token)])
def api_save_template(req: SaveTemplateRequest):
    tpl = storage.save_template(req.name.strip(), req.config, req.template_id)
    return {"template": tpl}


@app.delete("/api/templates/{template_id}", dependencies=[Depends(require_token)])
def api_del_template(template_id: str):
    storage.delete_template(template_id)
    return {"ok": True}


# ---- URL Helper ----
@app.post("/api/pages/detect", dependencies=[Depends(require_token)])
def api_detect_page(payload: dict[str, str]):
    try:
        return detect_page(payload.get("url", ""))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# ---- Collection Jobs ----
@app.post("/api/jobs/start", dependencies=[Depends(require_token)])
def api_start_job(req: StartJobRequest):
    try:
        job_id = job_manager.start_collection_job(req.model_dump())
        return {"job_id": job_id}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/api/jobs", dependencies=[Depends(require_token)])
def api_list_jobs():
    return {"jobs": storage.list_jobs(40)}


@app.get("/api/jobs/{job_id}/status", dependencies=[Depends(require_token)])
def api_job_status(job_id: str):
    st = job_manager.get_job_state(job_id)
    if not st:
        raise HTTPException(status_code=404, detail="Job not found.")
    return st


@app.post("/api/jobs/{job_id}/pause", dependencies=[Depends(require_token)])
def api_pause_job(job_id: str):
    return {"ok": job_manager.pause_job(job_id)}


@app.post("/api/jobs/{job_id}/resume", dependencies=[Depends(require_token)])
def api_resume_job(job_id: str):
    return {"ok": job_manager.resume_job(job_id)}


@app.post("/api/jobs/{job_id}/cancel", dependencies=[Depends(require_token)])
def api_cancel_job(job_id: str):
    return {"ok": job_manager.cancel_job(job_id)}


@app.delete("/api/jobs/{job_id}", dependencies=[Depends(require_token)])
def api_del_job(job_id: str):
    storage.delete_job(job_id)
    return {"ok": True}


# ---- Dataset Facets (for smart clickable hashtags / keyword suggestions / sub-date bounds) ----
@app.get("/api/jobs/{job_id}/facets", dependencies=[Depends(require_token)])
def api_job_facets(job_id: str):
    job = storage.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Report job not found.")
    posts = job.get("posts", [])
    ht_counts: dict[str, int] = {}
    ht_display: dict[str, str] = {}
    type_counts: dict[str, int] = {}
    page_counts: dict[str, int] = {}
    captions: list[str] = []
    dates: list[str] = []
    for p in posts:
        if p.get("date_key"):
            dates.append(p["date_key"])
        pt = (p.get("post_type") or "other").lower()
        type_counts[pt] = type_counts.get(pt, 0) + 1
        pk = f"{p.get('platform','')}:{p.get('page_handle','')}"
        page_counts[pk] = page_counts.get(pk, 0) + 1
        cap = p.get("caption") or ""
        captions.append(cap)
        tags = p.get("hashtags") or extract_hashtags(cap)
        seen: set[str] = set()
        for tg in tags:
            nk = normalize_hashtag(tg)
            if nk and nk not in seen:
                seen.add(nk)
                ht_counts[nk] = ht_counts.get(nk, 0) + 1
                if nk not in ht_display:
                    ht_display[nk] = tg

    hashtags_out = [
        {"tag": ht_display[k], "count": v}
        for k, v in sorted(ht_counts.items(), key=lambda kv: -kv[1])[:25]
    ]
    return {
        "job_id": job_id,
        "title": job["title"],
        "total_posts": len(posts),
        "date_from": job["date_from"],
        "date_to": job["date_to"],
        "min_date": min(dates) if dates else job["date_from"],
        "max_date": max(dates) if dates else job["date_to"],
        "hashtags": hashtags_out,
        "suggested_keywords": extract_top_terms(captions, limit=16),
        "content_types": [{"type": k, "count": v} for k, v in sorted(type_counts.items(), key=lambda kv: -kv[1])],
        "pages": [{"key": k, "count": v} for k, v in sorted(page_counts.items(), key=lambda kv: -kv[1])],
        "options": job.get("options", {}),
    }


@app.post("/api/reports/count", dependencies=[Depends(require_token)])
def api_count_matching(req: PreviewRequest):
    job = storage.get_job(req.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Report job not found.")
    raw = job.get("posts", [])
    filters = req.filters.model_dump() if req.filters else job.get("options", {}).get("filters", {})
    eff_from = req.date_from or job["date_from"]
    eff_to = req.date_to or job["date_to"]
    matched = _filter_posts(raw, filters, date_from=eff_from, date_to=eff_to)
    return {"matched": len(matched), "total": len(raw)}


# ---- Live Preview (1:1 WYSIWYG offline re-render) ----
@app.post("/api/reports/preview", dependencies=[Depends(require_token)], response_class=HTMLResponse)
def api_preview(req: PreviewRequest):
    job, title, brand, sections, _, posts, analytics = _prepare_report_context(
        req.job_id,
        title_override=req.title,
        date_from_override=req.date_from,
        date_to_override=req.date_to,
        filters_override=req.filters.model_dump() if req.filters else None,
        brand_override=req.brand.model_dump() if req.brand else None,
        sections_override=req.sections.model_dump() if req.sections else None,
        compare_job_id=req.compare_job_id,
    )
    html_out = build_report_html(
        title=title,
        analytics=analytics,
        posts=posts,
        brand=brand,
        sections=sections,
        tz_name=job["tz_name"],
        interactive=True,
        for_pdf=False,
        inline_images=True,
    )
    return HTMLResponse(content=html_out)


# ---- Multi-Format Export ----
@app.post("/api/reports/export", dependencies=[Depends(require_token)])
def api_export(req: ExportRequest):
    job, title, brand, sections, filters, posts, analytics = _prepare_report_context(
        req.job_id,
        title_override=req.title,
        date_from_override=req.date_from,
        date_to_override=req.date_to,
        filters_override=req.filters.model_dump() if req.filters else None,
        brand_override=req.brand.model_dump() if req.brand else None,
        sections_override=req.sections.model_dump() if req.sections else None,
        compare_job_id=req.compare_job_id,
    )
    out_dir = Path(req.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    storage.set_setting("last_export_dir", str(out_dir))

    eff_from = analytics.get("date_from") or job["date_from"]
    eff_to = analytics.get("date_to") or job["date_to"]
    pages = job.get("pages", [])
    page_slug = pages[0]["handle"] if len(pages) == 1 else f"campaign_{len(pages)}pages"
    stem = expand_filename_template(req.filename_template, page=page_slug, date_from=eff_from, date_to=eff_to)

    results: list[dict[str, Any]] = []
    for fmt in req.formats:
        dest = out_dir / f"{stem}.{fmt}"
        try:
            if fmt == "pdf":
                export_pdf(title=title, analytics=analytics, posts=posts, brand=brand, sections=sections, out_path=dest, tz_name=job["tz_name"])
            elif fmt == "docx":
                export_docx(title=title, analytics=analytics, posts=posts, brand=brand, sections=sections, out_path=dest, tz_name=job["tz_name"])
            elif fmt == "xlsx":
                export_xlsx(title=title, analytics=analytics, posts=posts, brand=brand, out_path=dest, tz_name=job["tz_name"])
            elif fmt == "pptx":
                export_pptx(title=title, analytics=analytics, posts=posts, brand=brand, sections=sections, out_path=dest, tz_name=job["tz_name"])
            elif fmt == "html":
                html_doc = build_report_html(
                    title=title, analytics=analytics, posts=posts, brand=brand,
                    sections=sections, tz_name=job["tz_name"], interactive=True, for_pdf=False, inline_images=True,
                )
                dest.write_text(html_doc, encoding="utf-8")
            elif fmt == "csv":
                export_csv(posts, dest)
            elif fmt == "json":
                meta = {"title": title, "date_from": job["date_from"], "date_to": job["date_to"], "tz_name": job["tz_name"], "exported_at": datetime.now().isoformat()}
                export_json(posts, analytics, meta, dest)
            results.append({"format": fmt, "ok": True, "path": str(dest), "size": dest.stat().st_size if dest.exists() else 0})
        except Exception as e:
            results.append({"format": fmt, "ok": False, "error": str(e), "path": str(dest)})

    return {"ok": any(r["ok"] for r in results), "output_dir": str(out_dir), "files": results}


# ---- Native OS Dialogs ----
@app.post("/api/dialogs/pick-folder", dependencies=[Depends(require_token)])
def api_pick_folder(payload: dict[str, str] = {}):
    chosen = dialogs.pick_folder(payload.get("initial_dir", ""))
    return {"path": chosen}


@app.post("/api/dialogs/pick-logo", dependencies=[Depends(require_token)])
def api_pick_logo():
    chosen = dialogs.pick_logo_image()
    return {"path": chosen}


@app.post("/api/dialogs/open-path", dependencies=[Depends(require_token)])
def api_open_path(req: OpenPathRequest):
    ok = dialogs.open_path_in_os(req.path)
    return {"ok": ok}


@app.post("/api/dialogs/open-url", dependencies=[Depends(require_token)])
def api_open_url(req: OpenUrlRequest):
    from urllib.parse import urlparse
    import webbrowser

    url = req.url.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in ("mdlj.me", "www.mdlj.me"):
        raise HTTPException(status_code=422, detail="Only approved HTTPS links are allowed.")
    webbrowser.open(url)
    return {"ok": True}


@app.post("/api/cache/clear-thumbs", dependencies=[Depends(require_token)])
def api_clear_thumbs():
    size_before = sum(f.stat().st_size for f in THUMBS_DIR.rglob("*") if f.is_file())
    shutil.rmtree(THUMBS_DIR, ignore_errors=True)
    THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "freed_bytes": size_before}


# ---- Frontend Static Serving (token injected into index.html) ----
@app.get("/", response_class=HTMLResponse)
def serve_index():
    idx_file = FRONTEND_DIR / "index.html"
    if not idx_file.exists():
        return HTMLResponse("<h1>Social Report Studio frontend missing</h1>", status_code=500)
    html_text = idx_file.read_text(encoding="utf-8").replace("__SRS_APP_TOKEN__", APP_TOKEN)
    return HTMLResponse(content=html_text)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
