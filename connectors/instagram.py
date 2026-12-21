"""Instagram persistent-session browser login & scraper (Playwright using installed Edge/Chrome)."""
from __future__ import annotations

import base64
import html
import os
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from config import DEFAULT_TIMEZONE, IG_DEFAULT_MAX_POSTS, IG_MAX_DELAY_SEC, IG_MIN_DELAY_SEC, SESSIONS_DIR
from connectors.base import CancelCheck, PauseWait, PostRecord, ProfileInfo, ProgressCallback
from pipeline.text_normalize import extract_hashtags, parse_count, sanitize_filename


def detect_browser_channel() -> Optional[str]:
    """Prefer installed Google Chrome or Microsoft Edge so zero 300MB download is needed."""
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    edge_paths = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    if any(os.path.exists(p) for p in chrome_paths):
        return "chrome"
    if any(os.path.exists(p) for p in edge_paths):
        return "msedge"
    return None


def session_dir_for(account_id: str) -> Path:
    d = SESSIONS_DIR / f"ig_{sanitize_filename(account_id, 'default')}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _launch_context(playwright, user_data_dir: Path, headless: bool = True):
    channel = detect_browser_channel()
    kwargs = dict(
        user_data_dir=str(user_data_dir),
        headless=headless,
        viewport={"width": 1280, "height": 860},
        locale="en-US",
        args=["--disable-blink-features=AutomationControlled"],
    )
    if channel:
        kwargs["channel"] = channel
    try:
        return playwright.chromium.launch_persistent_context(**kwargs)
    except Exception:
        # Fallback if selected channel isn't usable
        kwargs.pop("channel", None)
        return playwright.chromium.launch_persistent_context(**kwargs)


def open_interactive_login(account_id: str, timeout_sec: int = 300) -> dict:
    """Open a real visible browser window for the user to log into Instagram (handles 2FA natively).

    Waits until the user closes the window or sessionid cookie appears and user leaves login page.
    """
    from playwright.sync_api import sync_playwright

    prof_dir = session_dir_for(account_id)
    logged_in = False
    username = ""

    with sync_playwright() as pw:
        ctx = _launch_context(pw, prof_dir, headless=False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://www.instagram.com/accounts/login/", wait_until="domcontentloaded", timeout=45000)

            deadline = time.time() + timeout_sec
            while time.time() < deadline:
                try:
                    if page.is_closed():
                        break
                    cookies = ctx.cookies("https://www.instagram.com")
                    cookie_names = {c.get("name") for c in cookies}
                    url = page.url or ""
                    if "sessionid" in cookie_names and "/accounts/login" not in url and "/challenge" not in url:
                        logged_in = True
                        # Try reading ds_user_id or navigating briefly to confirm username
                        try:
                            txt = page.evaluate("""() => {
                                const links = Array.from(document.querySelectorAll('a[href^="/"]'));
                                for (const a of links) {
                                    const label = (a.innerText || a.getAttribute('aria-label') || '').toLowerCase();
                                    if (label.includes('profile')) return a.getAttribute('href') || '';
                                }
                                return '';
                            }""")
                            if txt and txt.strip("/"):
                                username = txt.strip("/").split("/")[0]
                        except Exception:
                            pass
                        # Give user 2 seconds so cookies flush cleanly
                        time.sleep(2.0)
                        break
                except Exception:
                    break
                time.sleep(1.0)
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    return {"ok": logged_in, "username": username, "session_dir": str(prof_dir)}


def verify_session(account_id: str) -> dict:
    """Quickly verify whether the saved persistent Instagram session is still logged in."""
    from playwright.sync_api import sync_playwright

    prof_dir = session_dir_for(account_id)
    if not any(prof_dir.iterdir()):
        return {"connected": False, "reason": "No saved session found."}

    with sync_playwright() as pw:
        ctx = _launch_context(pw, prof_dir, headless=True)
        try:
            cookies = ctx.cookies("https://www.instagram.com")
            cookie_map = {c.get("name"): c.get("value", "") for c in cookies}
            if "sessionid" not in cookie_map or not cookie_map["sessionid"]:
                return {"connected": False, "reason": "Session cookie missing or signed out."}
            page = ctx.new_page()
            page.goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=30000)
            time.sleep(1.5)
            url = page.url or ""
            if "/accounts/login" in url or "/challenge" in url:
                return {"connected": False, "reason": "Instagram requested re-login or verification."}
            return {"connected": True, "reason": "Active session verified."}
        except Exception as e:
            return {"connected": False, "reason": str(e)}
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def _parse_meta_desc(md: str) -> tuple[int, int, str]:
    if not md:
        return 0, 0, ""
    md = html.unescape(md)
    m = re.match(
        r'^([\d.,KMkm]+)\s+likes?,\s*([\d.,KMkm]+)\s+comments?\s*-\s*[^:]+:\s*"(.*)"\s*\.?\s*$',
        md,
        re.S,
    )
    if m:
        return parse_count(m.group(1)), parse_count(m.group(2)), m.group(3).strip()
    likes = parse_count(m.group(1)) if (m := re.search(r"([\d.,KMkm]+)\s+likes?", md)) else 0
    comments = parse_count(m.group(1)) if (m := re.search(r"([\d.,KMkm]+)\s+comments?", md)) else 0
    mq = re.search(r':\s*"(.*)"\s*\.?\s*$', md, re.S)
    caption = mq.group(1).strip() if mq else ""
    return likes, comments, caption


def fetch_instagram_profile(
    handle: str,
    date_from: str,
    date_to: str,
    account_id: str,
    tz_name: str = DEFAULT_TIMEZONE,
    include_pinned: bool = False,
    max_posts: int = IG_DEFAULT_MAX_POSTS,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
    pause_wait: Optional[PauseWait] = None,
) -> tuple[ProfileInfo, list[PostRecord]]:
    """Fetch Instagram posts & Reels view counts within [date_from, date_to] inclusive.

    Uses the colleague's persistent logged-in browser session with polite pacing.
    """
    from playwright.sync_api import sync_playwright

    prof_dir = session_dir_for(account_id)
    tz = ZoneInfo(tz_name)
    profile = ProfileInfo(
        platform="instagram",
        handle=handle,
        display_name=handle,
        url=f"https://www.instagram.com/{handle}/",
    )
    posts_by_id: dict[str, PostRecord] = {}
    views_map: dict[str, int] = {}

    with sync_playwright() as pw:
        ctx = _launch_context(pw, prof_dir, headless=True)
        try:
            page = ctx.new_page()
            # 1. Load profile header
            if progress_cb:
                progress_cb({
                    "stage": "profile",
                    "platform": "instagram",
                    "handle": handle,
                    "message": f"Opening Instagram @{handle} profile...",
                })
            page.goto(f"https://www.instagram.com/{handle}/", wait_until="domcontentloaded", timeout=45000)
            time.sleep(2.2)

            if "/accounts/login" in (page.url or ""):
                raise RuntimeError("Instagram session expired or not signed in. Please sign in again under Accounts.")
            if "/challenge" in (page.url or ""):
                raise RuntimeError("Instagram requested a security verification. Open Accounts -> Re-login to complete it.")

            # Extract profile metadata from header & og:description
            meta = page.evaluate("""() => {
                const ogDesc = document.querySelector('meta[property="og:description"]')?.content || '';
                const ogImg = document.querySelector('meta[property="og:image"]')?.content || '';
                const ogTitle = document.querySelector('meta[property="og:title"]')?.content || '';
                const header = document.querySelector('header');
                const headerText = header ? header.innerText : '';
                const verified = !!document.querySelector('header svg[aria-label*="Verified"], header svg[title*="Verified"]');
                return { ogDesc, ogImg, ogTitle, headerText, verified };
            }""")
            profile.verified = bool(meta.get("verified"))
            profile.avatar_url = meta.get("ogImg", "")
            og_desc = meta.get("ogDesc", "")
            if m := re.search(r"([\d.,KMkm]+)\s+Followers", og_desc, re.I):
                profile.followers = parse_count(m.group(1))
            if m := re.search(r"([\d.,KMkm]+)\s+Following", og_desc, re.I):
                profile.following = parse_count(m.group(1))
            if m := re.search(r"([\d.,KMkm]+)\s+Posts", og_desc, re.I):
                profile.total_posts = parse_count(m.group(1))
            og_title = meta.get("ogTitle", "")
            if "(" in og_title:
                profile.display_name = og_title.split("(", 1)[0].strip()

            # 2. Scroll grid to collect unique candidate shortcodes
            grid_items: dict[str, dict] = {}
            no_growth_rounds = 0
            scroll_round = 0
            while scroll_round < 60 and len(grid_items) < max_posts + 25:
                if cancel_check and cancel_check():
                    break
                if pause_wait:
                    pause_wait()

                batch = page.evaluate("""() => {
                    const anchors = Array.from(document.querySelectorAll('main a[href*="/p/"], main a[href*="/reel/"]'));
                    return anchors.map(a => {
                        const href = a.getAttribute('href') || '';
                        const img = a.querySelector('img');
                        const svgs = Array.from(a.querySelectorAll('svg')).map(s => s.getAttribute('aria-label') || '').join(' ');
                        return { href, alt: img?.alt || '', aria: svgs };
                    });
                }""")
                before = len(grid_items)
                for it in batch:
                    m = re.search(r"/(p|reel)/([^/]+)/", it.get("href", ""))
                    if not m:
                        continue
                    kind, pid = m.group(1), m.group(2)
                    if pid not in grid_items:
                        grid_items[pid] = {
                            "id": pid,
                            "kind": kind,
                            "href": f"https://www.instagram.com/{handle}/{'reel' if kind == 'reel' else 'p'}/{pid}/",
                            "aria": it.get("aria", ""),
                            "alt": it.get("alt", ""),
                        }

                if progress_cb:
                    progress_cb({
                        "stage": "scanning_grid",
                        "platform": "instagram",
                        "handle": handle,
                        "found": len(grid_items),
                        "message": f"Instagram @{handle}: scanned {len(grid_items)} grid items (scroll {scroll_round + 1})...",
                    })

                if len(grid_items) == before:
                    no_growth_rounds += 1
                    if no_growth_rounds >= 4:
                        break
                else:
                    no_growth_rounds = 0

                # Heuristic: check if the last few items mention a month clearly before date_from
                # Actual cutoff check happens cleanly during post metadata fetching below
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                time.sleep(random.uniform(IG_MIN_DELAY_SEC, IG_MAX_DELAY_SEC))
                scroll_round += 1

            # 3. Visit Reels tab to gather view counts
            if not (cancel_check and cancel_check()):
                if progress_cb:
                    progress_cb({
                        "stage": "scanning_reels",
                        "platform": "instagram",
                        "handle": handle,
                        "message": f"Instagram @{handle}: reading Reels view counts...",
                    })
                try:
                    page.goto(f"https://www.instagram.com/{handle}/reels/", wait_until="domcontentloaded", timeout=40000)
                    time.sleep(2.0)
                    r_no_growth = 0
                    for _ in range(35):
                        if cancel_check and cancel_check():
                            break
                        rbatch = page.evaluate("""() => {
                            const out = [];
                            for (const a of document.querySelectorAll('a[href*="/reel/"]')) {
                                const href = a.getAttribute('href') || '';
                                const txt = (a.innerText || '').trim();
                                out.push({ href, txt });
                            }
                            return out;
                        }""")
                        rbefore = len(views_map)
                        for rb in rbatch:
                            m = re.search(r"/reel/([^/]+)/", rb.get("href", ""))
                            if not m:
                                continue
                            pid = m.group(1)
                            mv = re.search(r"([\d.,]+[KMkm]?)", rb.get("txt", ""))
                            if mv and pid not in views_map:
                                views_map[pid] = parse_count(mv.group(1))
                        if len(views_map) == rbefore:
                            r_no_growth += 1
                            if r_no_growth >= 3:
                                break
                        else:
                            r_no_growth = 0
                        if len(views_map) >= max_posts:
                            break
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        time.sleep(random.uniform(1.0, 2.0))
                except Exception:
                    pass

            # 4. Inspect each candidate post in-page (same-origin fetch first, fallback to navigation)
            candidates = list(grid_items.values())
            consecutive_old = 0
            for idx, cand in enumerate(candidates):
                if cancel_check and cancel_check():
                    break
                if pause_wait:
                    pause_wait()
                if len(posts_by_id) >= max_posts:
                    break

                pid = cand["id"]
                kind = cand["kind"]
                post_url = cand["href"]
                is_pinned = "pinned" in (cand.get("aria", "").lower())

                info = _fetch_post_metadata(page, post_url)
                if not info or not info.get("dt"):
                    continue

                try:
                    dt_utc = datetime.fromisoformat(info["dt"].replace("Z", "+00:00")).astimezone(timezone.utc)
                except ValueError:
                    continue
                dt_loc = dt_utc.astimezone(tz)
                day_key = dt_loc.strftime("%Y-%m-%d")

                if day_key < date_from:
                    if is_pinned and include_pinned:
                        pass
                    else:
                        if not is_pinned and idx >= 3:
                            consecutive_old += 1
                            if consecutive_old >= 4:
                                break
                        continue
                else:
                    consecutive_old = 0

                if day_key > date_to and not (is_pinned and include_pinned):
                    continue

                likes, comments, caption = _parse_meta_desc(info.get("metaDesc", ""))
                og_img = info.get("ogImg", "")
                aria = cand.get("aria", "")
                if kind == "reel" or "CLIP" in og_img or "reel" in aria.lower() or pid in views_map:
                    ptype = "reel"
                elif "CAROUSEL" in og_img or "carousel" in aria.lower():
                    ptype = "carousel"
                else:
                    ptype = "photo"

                posts_by_id[pid] = PostRecord(
                    platform="instagram",
                    page_handle=handle,
                    post_id=pid,
                    url=post_url,
                    post_type=ptype,
                    datetime_utc=dt_utc.isoformat().replace("+00:00", "Z"),
                    datetime_local=dt_loc.strftime("%Y-%m-%d %H:%M"),
                    date_key=day_key,
                    caption=caption,
                    views=views_map.get(pid),
                    likes=likes,
                    comments=comments,
                    reactions=0,
                    hashtags=extract_hashtags(caption),
                    thumbnail_url=og_img,
                    pinned=is_pinned,
                )

                if progress_cb:
                    progress_cb({
                        "stage": "fetching_posts",
                        "platform": "instagram",
                        "handle": handle,
                        "checked": idx + 1,
                        "total_candidates": len(candidates),
                        "found": len(posts_by_id),
                        "cursor_date": day_key,
                        "message": f"Instagram @{handle}: {len(posts_by_id)} posts collected (checked {idx + 1}/{len(candidates)}, date {day_key})",
                    })

                time.sleep(random.uniform(0.35, 0.9))
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    ordered = sorted(posts_by_id.values(), key=lambda p: p.datetime_local)
    return profile, ordered


def _fetch_post_metadata(page, post_url: str) -> Optional[dict]:
    """Fetch post HTML via same-origin logged-in fetch and extract dt / metaDesc / ogImg."""
    try:
        raw_html = page.evaluate(
            """async (url) => {
                try {
                    const r = await fetch(url, { credentials: 'include' });
                    if (!r.ok) return '';
                    return await r.text();
                } catch (e) {
                    return '';
                }
            }""",
            post_url,
        )
        if raw_html and "og:image" in raw_html:
            md_m = re.search(r'<meta[^>]+name="description"[^>]+content="([^"]*)"', raw_html, re.I)
            if not md_m:
                md_m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+name="description"', raw_html, re.I)
            img_m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]*)"', raw_html, re.I)
            if not img_m:
                img_m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="og:image"', raw_html, re.I)
            dt_m = re.search(r'"taken_at_timestamp"\s*:\s*(\d{9,12})', raw_html)
            dt_iso = ""
            if dt_m:
                dt_iso = datetime.fromtimestamp(int(dt_m.group(1)), tz=timezone.utc).isoformat().replace("+00:00", "Z")
            else:
                t_m = re.search(r'<time[^>]+datetime="([^"]+)"', raw_html, re.I)
                if t_m:
                    dt_iso = t_m.group(1)
            if dt_iso:
                return {
                    "dt": dt_iso,
                    "metaDesc": html.unescape(md_m.group(1)) if md_m else "",
                    "ogImg": html.unescape(img_m.group(1)) if img_m else "",
                }
    except Exception:
        pass

    # Fallback: direct navigation
    try:
        page.goto(post_url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(1.2)
        return page.evaluate("""() => {
            const t = document.querySelector('time[datetime]')?.getAttribute('datetime') || '';
            const md = document.querySelector('meta[name="description"]')?.content || '';
            const img = document.querySelector('meta[property="og:image"]')?.content || '';
            return { dt: t, metaDesc: md, ogImg: img };
        }""")
    except Exception:
        return None


def make_browser_image_fetcher(account_id: str):
    """Create a lazy authenticated image fetcher to recover HTTP 403 CDN thumbnails."""
    state = {"pw": None, "ctx": None, "page": None}

    def fetch_bytes(url: str) -> Optional[bytes]:
        if not url:
            return None
        from playwright.sync_api import sync_playwright

        if state["page"] is None:
            state["pw"] = sync_playwright().start()
            state["ctx"] = _launch_context(state["pw"], session_dir_for(account_id), headless=True)
            state["page"] = state["ctx"].new_page()
            state["page"].goto("https://www.instagram.com/", wait_until="domcontentloaded", timeout=30000)
        try:
            b64 = state["page"].evaluate(
                """async (u) => {
                    const r = await fetch(u, { credentials: 'omit' });
                    if (!r.ok) return '';
                    const buf = await r.arrayBuffer();
                    const bytes = new Uint8Array(buf);
                    let bin = '';
                    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
                    return btoa(bin);
                }""",
                url,
            )
            return base64.b64decode(b64) if b64 else None
        except Exception:
            return None

    def close():
        try:
            if state["ctx"]:
                state["ctx"].close()
        finally:
            try:
                if state["pw"]:
                    state["pw"].stop()
            except Exception:
                pass
            state["pw"] = state["ctx"] = state["page"] = None

    fetch_bytes.close = close  # type: ignore[attr-defined]
    return fetch_bytes
