"""Parallel thumbnail downloader with Pillow RGB JPEG conversion and auth-fallback hook."""
from __future__ import annotations

import io
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Optional

import httpx
from PIL import Image

from config import THUMBS_DIR
from pipeline.text_normalize import sanitize_filename

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}


def thumb_dest(platform: str, post_id: str) -> Path:
    d = THUMBS_DIR / sanitize_filename(platform, "misc")
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{sanitize_filename(post_id, 'item')}.jpg"


def _save_as_jpeg(raw_bytes: bytes, dest: Path, max_side: int = 720) -> bool:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > max_side:
                ratio = max_side / max(w, h)
                im = im.resize((int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS)
            im.save(dest, "JPEG", quality=86, optimize=True)
        return True
    except Exception:
        return False


def download_thumbnails(
    posts: list[dict[str, Any]],
    max_workers: int = 8,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    browser_fetch_fallback: Optional[Callable[[str], Optional[bytes]]] = None,
) -> dict[str, int]:
    """Download missing thumbnails for posts in-place (sets `local_thumb`).

    Returns summary dict: {ok, cached, failed, skipped}.
    """
    stats = {"ok": 0, "cached": 0, "failed": 0, "skipped": 0}
    total = len(posts)
    if total == 0:
        return stats

    to_fetch: list[dict[str, Any]] = []
    for p in posts:
        existing = p.get("local_thumb", "")
        if existing and os.path.exists(existing) and os.path.getsize(existing) > 500:
            stats["cached"] += 1
            continue
        dest = thumb_dest(p.get("platform", "misc"), p.get("post_id", "item"))
        if dest.exists() and dest.stat().st_size > 500:
            p["local_thumb"] = str(dest)
            stats["cached"] += 1
            continue
        if not p.get("thumbnail_url"):
            stats["skipped"] += 1
            continue
        to_fetch.append(p)

    done = stats["cached"] + stats["skipped"]
    if progress_cb:
        progress_cb(done, total)

    def _fetch_one(p: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        url = p.get("thumbnail_url", "")
        platform = p.get("platform", "misc")
        dest = thumb_dest(platform, p.get("post_id", "item"))
        headers = dict(DEFAULT_HEADERS)
        if platform == "instagram":
            headers["Referer"] = "https://www.instagram.com/"
        elif platform == "telegram":
            headers["Referer"] = "https://t.me/"
        try:
            with httpx.Client(timeout=18.0, follow_redirects=True, headers=headers) as client:
                resp = client.get(url)
                if resp.status_code == 200 and _save_as_jpeg(resp.content, dest):
                    p["local_thumb"] = str(dest)
                    return p, True
        except Exception:
            pass
        return p, False

    failed_posts: list[dict[str, Any]] = []
    if to_fetch:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [pool.submit(_fetch_one, p) for p in to_fetch]
            for fut in as_completed(futs):
                p, ok = fut.result()
                done += 1
                if ok:
                    stats["ok"] += 1
                else:
                    failed_posts.append(p)
                if progress_cb:
                    progress_cb(done, total)

    # Optional authenticated in-browser fallback for HTTP 403 Instagram CDN images
    if failed_posts and browser_fetch_fallback:
        still_failed = 0
        for p in failed_posts:
            dest = thumb_dest(p.get("platform", "misc"), p.get("post_id", "item"))
            raw = None
            try:
                raw = browser_fetch_fallback(p.get("thumbnail_url", ""))
            except Exception:
                raw = None
            if raw and _save_as_jpeg(raw, dest):
                p["local_thumb"] = str(dest)
                stats["ok"] += 1
            else:
                still_failed += 1
        stats["failed"] = still_failed
    else:
        stats["failed"] = len(failed_posts)

    return stats
