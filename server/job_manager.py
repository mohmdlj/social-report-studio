"""Background job orchestrator with Pause / Resume / Cancel and live progress state."""
from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Optional

from connectors.instagram import fetch_instagram_profile, make_browser_image_fetcher
from connectors.telegram import fetch_telegram_channel
from pipeline.media_cache import download_thumbnails
from pipeline.text_normalize import detect_page
from server import storage


class ActiveJob:
    def __init__(self, job_id: str):
        self.job_id = job_id
        self.status = "starting"
        self.progress = 0
        self.stage = "init"
        self.message = "Preparing job..."
        self.logs: list[str] = []
        self.error = ""
        self.post_count = 0
        self.cancel_event = threading.Event()
        self.resume_event = threading.Event()
        self.resume_event.set()  # not paused initially
        self._lock = threading.Lock()

    def update(self, **kw: Any) -> None:
        with self._lock:
            for k, v in kw.items():
                setattr(self, k, v)
            msg = kw.get("message")
            if msg:
                ts = time.strftime("%H:%M:%S")
                self.logs.append(f"[{ts}] {msg}")
                if len(self.logs) > 200:
                    self.logs = self.logs[-200:]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "job_id": self.job_id,
                "status": self.status,
                "paused": not self.resume_event.is_set(),
                "progress": self.progress,
                "stage": self.stage,
                "message": self.message,
                "post_count": self.post_count,
                "error": self.error,
                "logs": self.logs[-25:],
            }


_JOBS: dict[str, ActiveJob] = {}
_JOBS_LOCK = threading.Lock()


def get_job_state(job_id: str) -> Optional[dict[str, Any]]:
    with _JOBS_LOCK:
        aj = _JOBS.get(job_id)
    if aj:
        return aj.snapshot()
    saved = storage.get_job(job_id)
    if not saved:
        return None
    return {
        "job_id": job_id,
        "status": saved["status"],
        "paused": False,
        "progress": 100 if saved["status"] == "completed" else 0,
        "stage": saved["status"],
        "message": saved["error"] or f"{len(saved['posts'])} posts ready.",
        "post_count": len(saved["posts"]),
        "error": saved["error"],
        "logs": [],
    }


def pause_job(job_id: str) -> bool:
    with _JOBS_LOCK:
        aj = _JOBS.get(job_id)
    if not aj:
        return False
    aj.resume_event.clear()
    aj.update(status="paused", message="Paused by user.")
    return True


def resume_job(job_id: str) -> bool:
    with _JOBS_LOCK:
        aj = _JOBS.get(job_id)
    if not aj:
        return False
    aj.resume_event.set()
    aj.update(status="running", message="Resumed.")
    return True


def cancel_job(job_id: str) -> bool:
    with _JOBS_LOCK:
        aj = _JOBS.get(job_id)
    if not aj:
        return False
    aj.cancel_event.set()
    aj.resume_event.set()
    aj.update(status="cancelling", message="Cancelling...")
    return True


def start_collection_job(payload: dict[str, Any]) -> str:
    """Validate URLs, persist job row, and launch collection on a background thread."""
    pages = [detect_page(u) for u in payload["page_urls"] if (u or "").strip()]
    if not pages:
        raise ValueError("Please provide at least one valid Instagram or Telegram link.")

    has_ig = any(p["platform"] == "instagram" for p in pages)
    ig_account_id = payload.get("instagram_account_id")
    if has_ig and not ig_account_id:
        accounts = [a for a in storage.list_accounts() if a["platform"] == "instagram" and a["status"] == "connected"]
        if accounts:
            ig_account_id = accounts[0]["id"]
        else:
            raise ValueError("Please sign in to an Instagram account under Accounts before fetching Instagram pages.")

    job_id = str(uuid.uuid4())[:10]
    aj = ActiveJob(job_id)
    with _JOBS_LOCK:
        _JOBS[job_id] = aj

    options = {
        "filters": payload.get("filters", {}),
        "brand": payload.get("brand", {}),
        "sections": payload.get("sections", {}),
        "max_posts_per_page": payload.get("max_posts_per_page", 250),
        "download_thumbs": payload.get("download_thumbs", True),
        "instagram_account_id": ig_account_id,
        "compare_job_id": payload.get("compare_job_id"),
    }
    storage.save_job(
        job_id=job_id,
        title=payload["title"],
        pages=pages,
        date_from=payload["date_from"],
        date_to=payload["date_to"],
        tz_name=payload["tz_name"],
        options=options,
        status="running",
    )

    def _run():
        all_profiles: list[dict[str, Any]] = []
        all_posts: dict[str, dict[str, Any]] = {}
        try:
            n_pages = len(pages)
            aj.update(status="running", progress=3, message=f"Starting collection across {n_pages} page(s)...")

            def _pause_wait():
                while not aj.resume_event.is_set():
                    if aj.cancel_event.is_set():
                        return
                    time.sleep(0.25)

            for idx, pg in enumerate(pages):
                if aj.cancel_event.is_set():
                    break
                _pause_wait()
                base_pct = int((idx / n_pages) * 72) + 4
                span_pct = max(5, int(72 / n_pages))

                def _cb(ev: dict[str, Any], _b=base_pct, _s=span_pct):
                    msg = ev.get("message", "")
                    found = ev.get("found", 0)
                    stage = ev.get("stage", "fetching")
                    pct = _b + int(_s * 0.5)
                    if ev.get("total_candidates"):
                        pct = _b + int(_s * (0.3 + 0.7 * (ev.get("checked", 0) / max(ev["total_candidates"], 1))))
                    aj.update(progress=min(76, pct), stage=stage, message=msg, post_count=len(all_posts) + found)

                if pg["platform"] == "telegram":
                    prof, recs = fetch_telegram_channel(
                        handle=pg["handle"],
                        date_from=payload["date_from"],
                        date_to=payload["date_to"],
                        tz_name=payload["tz_name"],
                        max_posts=payload.get("max_posts_per_page", 250),
                        progress_cb=_cb,
                        cancel_check=aj.cancel_event.is_set,
                        pause_wait=_pause_wait,
                    )
                else:
                    prof, recs = fetch_instagram_profile(
                        handle=pg["handle"],
                        date_from=payload["date_from"],
                        date_to=payload["date_to"],
                        account_id=ig_account_id or "default",
                        tz_name=payload["tz_name"],
                        include_pinned=bool(payload.get("filters", {}).get("include_pinned", False)),
                        max_posts=payload.get("max_posts_per_page", 250),
                        progress_cb=_cb,
                        cancel_check=aj.cancel_event.is_set,
                        pause_wait=_pause_wait,
                    )

                all_profiles.append(prof.to_dict())
                for r in recs:
                    all_posts[r.unique_key] = r.to_dict()
                aj.update(post_count=len(all_posts), message=f"Finished {pg['platform'].title()} @{pg['handle']}: {len(recs)} posts in range.")

            posts_list = sorted(all_posts.values(), key=lambda x: x.get("datetime_local", ""))

            # Download thumbnails with authenticated fallback for IG 403s
            if payload.get("download_thumbs", True) and posts_list and not aj.cancel_event.is_set():
                aj.update(stage="thumbnails", progress=78, message=f"Downloading {len(posts_list)} thumbnails...")
                fb = make_browser_image_fetcher(ig_account_id) if (has_ig and ig_account_id) else None
                try:
                    t_stats = download_thumbnails(
                        posts_list,
                        max_workers=8,
                        progress_cb=lambda d, tot: aj.update(
                            progress=78 + int(19 * (d / max(tot, 1))),
                            message=f"Downloading thumbnails ({d}/{tot})...",
                        ),
                        browser_fetch_fallback=fb,
                    )
                    aj.update(message=f"Thumbnails ready: {t_stats['ok']} downloaded, {t_stats['cached']} cached, {t_stats['failed']} failed.")
                finally:
                    if fb and hasattr(fb, "close"):
                        fb.close()

            final_status = "cancelled" if aj.cancel_event.is_set() else "completed"
            storage.save_job(
                job_id=job_id,
                title=payload["title"],
                pages=pages,
                date_from=payload["date_from"],
                date_to=payload["date_to"],
                tz_name=payload["tz_name"],
                options=options,
                status=final_status,
                profiles=all_profiles,
                posts=posts_list,
            )
            aj.update(
                status=final_status,
                progress=100,
                stage=final_status,
                post_count=len(posts_list),
                message=f"Done! {len(posts_list)} posts collected." if final_status == "completed" else f"Cancelled ({len(posts_list)} posts saved).",
            )
        except Exception as e:
            err_msg = str(e)
            storage.save_job(
                job_id=job_id,
                title=payload["title"],
                pages=pages,
                date_from=payload["date_from"],
                date_to=payload["date_to"],
                tz_name=payload["tz_name"],
                options=options,
                status="failed",
                profiles=all_profiles,
                posts=list(all_posts.values()),
                error=err_msg,
            )
            aj.update(status="failed", error=err_msg, message=f"Error: {err_msg}")

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return job_id
