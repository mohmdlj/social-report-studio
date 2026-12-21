"""Public Telegram channel scraper via t.me/s/<channel> preview pages."""
from __future__ import annotations

import html
import re
import time
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from config import DEFAULT_TIMEZONE, TG_DEFAULT_MAX_PAGES
from connectors.base import CancelCheck, PauseWait, PostRecord, ProfileInfo, ProgressCallback
from pipeline.text_normalize import extract_hashtags, parse_count

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}


def _clean_text(node) -> str:
    if not node:
        return ""
    raw = str(node)
    raw = re.sub(r"<br\s*/?>", "\n", raw, flags=re.I)
    raw = re.sub(r"<[^>]+>", "", raw)
    return html.unescape(raw).strip()


def _extract_bg_url(style_str: str) -> str:
    if not style_str:
        return ""
    m = re.search(r"background-image:\s*url\(['\"]?([^'\")]+)['\"]?\)", style_str)
    return m.group(1) if m else ""


def _parse_profile(soup: BeautifulSoup, handle: str) -> ProfileInfo:
    title_el = soup.select_one(".tgme_channel_info_header_title")
    bio_el = soup.select_one(".tgme_channel_info_description")
    avatar_el = soup.select_one(".tgme_page_photo_image img")
    counters = soup.select(".tgme_channel_info_counter")
    followers = 0
    total_posts = 0
    for c in counters:
        val_el = c.select_one(".counter_value")
        type_el = c.select_one(".counter_type")
        if not val_el or not type_el:
            continue
        label = type_el.get_text(strip=True).lower()
        num = parse_count(val_el.get_text(strip=True))
        if "subscriber" in label or "member" in label:
            followers = num
        elif "photo" in label or "video" in label or "post" in label:
            total_posts += num
    return ProfileInfo(
        platform="telegram",
        handle=handle,
        display_name=title_el.get_text(strip=True) if title_el else handle,
        url=f"https://t.me/{handle}",
        verified=bool(soup.select_one(".tgme_channel_info_header .verified-icon")),
        bio=_clean_text(bio_el),
        category="Public Telegram Channel",
        followers=followers,
        total_posts=total_posts,
        avatar_url=avatar_el.get("src", "") if avatar_el else "",
    )


def fetch_telegram_channel(
    handle: str,
    date_from: str,
    date_to: str,
    tz_name: str = DEFAULT_TIMEZONE,
    max_pages: int = TG_DEFAULT_MAX_PAGES,
    max_posts: int = 1000,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
    pause_wait: Optional[PauseWait] = None,
) -> tuple[ProfileInfo, list[PostRecord]]:
    """Fetch all posts from a public Telegram channel within [date_from, date_to] inclusive."""
    tz = ZoneInfo(tz_name)
    posts_by_id: dict[str, PostRecord] = {}
    profile: Optional[ProfileInfo] = None

    url = f"https://t.me/s/{handle}"
    with httpx.Client(timeout=22.0, follow_redirects=True, headers=_HEADERS) as client:
        for page_idx in range(max_pages):
            if cancel_check and cancel_check():
                break
            if pause_wait:
                pause_wait()

            resp = client.get(url)
            if resp.status_code != 200:
                raise RuntimeError(f"Telegram returned HTTP {resp.status_code} for @{handle}. Make sure it is a public channel.")

            soup = BeautifulSoup(resp.text, "lxml")
            if profile is None:
                profile = _parse_profile(soup, handle)

            wraps = soup.select(".tgme_widget_message_wrap")
            if not wraps:
                if page_idx == 0:
                    raise RuntimeError(f"No public web preview found for Telegram channel @{handle}. It may be private or invalid.")
                break

            oldest_date_on_page = ""
            before_id: Optional[str] = None

            for w in wraps:
                msg = w.select_one(".tgme_widget_message")
                if not msg:
                    continue
                dp = msg.get("data-post", "")
                if "/" not in dp:
                    continue
                pid = dp.split("/", 1)[1]
                if before_id is None or (pid.isdigit() and before_id.isdigit() and int(pid) < int(before_id)):
                    before_id = pid

                time_el = w.select_one("time[datetime]")
                if not time_el:
                    continue
                dt_raw = time_el.get("datetime", "")
                try:
                    dt_utc = datetime.fromisoformat(dt_raw.replace("Z", "+00:00")).astimezone(timezone.utc)
                except ValueError:
                    continue
                dt_loc = dt_utc.astimezone(tz)
                day_key = dt_loc.strftime("%Y-%m-%d")
                if not oldest_date_on_page or day_key < oldest_date_on_page:
                    oldest_date_on_page = day_key

                if day_key < date_from or day_key > date_to:
                    continue

                text_el = w.select_one(".tgme_widget_message_text")
                caption = _clean_text(text_el)

                views_el = w.select_one(".tgme_widget_message_views")
                views = parse_count(views_el.get_text(strip=True)) if views_el else None

                reactions_breakdown = []
                total_reactions = 0
                for rx in w.select(".tgme_reaction"):
                    emoji_el = rx.select_one(".emoji b")
                    emoji_txt = emoji_el.get_text(strip=True) if emoji_el else ""
                    cnt_txt = rx.get_text(strip=True).replace(emoji_txt, "").strip()
                    cnt = parse_count(cnt_txt)
                    if cnt > 0:
                        reactions_breakdown.append({"emoji": emoji_txt or "👍", "count": cnt})
                        total_reactions += cnt

                # Determine type & thumbnail
                has_video = bool(w.select_one(".tgme_widget_message_video_player, video"))
                photo_els = w.select(".tgme_widget_message_photo_wrap")
                has_audio = bool(w.select_one(".tgme_widget_message_voice, audio"))
                dur_el = w.select_one(".message_video_duration")
                duration = dur_el.get_text(strip=True) if dur_el else ""

                if has_video:
                    post_type = "video"
                elif len(photo_els) > 1:
                    post_type = "carousel"
                elif len(photo_els) == 1:
                    post_type = "photo"
                elif has_audio:
                    post_type = "audio"
                else:
                    post_type = "text"

                thumb_url = ""
                for candidate in w.select(".tgme_widget_message_video_thumb, .tgme_widget_message_photo_wrap"):
                    u = _extract_bg_url(candidate.get("style", ""))
                    if u and "emoji" not in u:
                        thumb_url = u
                        break

                posts_by_id[pid] = PostRecord(
                    platform="telegram",
                    page_handle=handle,
                    post_id=pid,
                    url=f"https://t.me/{handle}/{pid}",
                    post_type=post_type,
                    datetime_utc=dt_utc.isoformat().replace("+00:00", "Z"),
                    datetime_local=dt_loc.strftime("%Y-%m-%d %H:%M"),
                    date_key=day_key,
                    caption=caption,
                    views=views,
                    likes=0,
                    comments=0,
                    reactions=total_reactions,
                    reactions_breakdown=reactions_breakdown,
                    hashtags=extract_hashtags(caption),
                    duration=duration,
                    thumbnail_url=thumb_url,
                )

            if progress_cb:
                progress_cb({
                    "stage": "fetching",
                    "platform": "telegram",
                    "handle": handle,
                    "page": page_idx + 1,
                    "found": len(posts_by_id),
                    "cursor_date": oldest_date_on_page,
                    "message": f"Telegram @{handle}: page {page_idx + 1}, {len(posts_by_id)} posts in range (reached {oldest_date_on_page or '...'})",
                })

            if len(posts_by_id) >= max_posts:
                break
            if not before_id or (oldest_date_on_page and oldest_date_on_page < date_from):
                break
            url = f"https://t.me/s/{handle}?before={before_id}"
            time.sleep(0.35)

    if profile is None:
        profile = ProfileInfo(platform="telegram", handle=handle, display_name=handle, url=f"https://t.me/{handle}")

    ordered = sorted(posts_by_id.values(), key=lambda p: p.datetime_local)
    return profile, ordered
