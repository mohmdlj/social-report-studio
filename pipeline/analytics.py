"""Analytics engine: KPIs, daily trends, format comparison, heatmaps, hashtags, and period diffs."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

from pipeline.text_normalize import extract_hashtags, normalize_hashtag


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _interactions(p: Any) -> int:
    return int(_get(p, "likes", 0) or 0) + int(_get(p, "comments", 0) or 0) + int(_get(p, "reactions", 0) or 0)


def compute_analytics(
    posts: list[dict[str, Any]],
    date_from: str = "",
    date_to: str = "",
    profiles: list[dict[str, Any]] | None = None,
    compare_posts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute comprehensive, perceptually honest metrics from normalized post dicts."""
    profiles = profiles or []
    sorted_posts = sorted(posts, key=lambda p: _get(p, "datetime_local", "") or _get(p, "date_key", ""))

    tot_posts = len(sorted_posts)
    tot_views = sum(int(_get(p, "views") or 0) for p in sorted_posts)
    posts_with_views = [p for p in sorted_posts if _get(p, "views") is not None]
    n_with_views = len(posts_with_views)
    avg_views_per_viewed = round(tot_views / n_with_views) if n_with_views else 0

    tot_likes = sum(int(_get(p, "likes") or 0) for p in sorted_posts)
    tot_comments = sum(int(_get(p, "comments") or 0) for p in sorted_posts)
    tot_reactions = sum(int(_get(p, "reactions") or 0) for p in sorted_posts)
    tot_interactions = tot_likes + tot_comments + tot_reactions

    avg_interactions = round(tot_interactions / tot_posts, 1) if tot_posts else 0.0
    avg_likes = round(tot_likes / tot_posts, 1) if tot_posts else 0.0
    avg_comments = round(tot_comments / tot_posts, 1) if tot_posts else 0.0
    eng_rate_on_views = round((tot_interactions / tot_views) * 100, 2) if tot_views > 0 else 0.0

    # Date span
    if not date_from and sorted_posts:
        date_from = _get(sorted_posts[0], "date_key", "")
    if not date_to and sorted_posts:
        date_to = _get(sorted_posts[-1], "date_key", "")

    all_dates = _build_date_axis(date_from, date_to) if (date_from and date_to) else sorted({_get(p, "date_key", "") for p in sorted_posts if _get(p, "date_key")})

    # Daily aggregation
    by_day_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in sorted_posts:
        dk = _get(p, "date_key", "")
        if dk:
            by_day_map[dk].append(p)

    daily: list[dict[str, Any]] = []
    for dk in all_dates:
        items = by_day_map.get(dk, [])
        dv = sum(int(_get(x, "views") or 0) for x in items)
        dl = sum(int(_get(x, "likes") or 0) for x in items)
        dc = sum(int(_get(x, "comments") or 0) for x in items)
        dr = sum(int(_get(x, "reactions") or 0) for x in items)
        daily.append({
            "date": dk,
            "posts": len(items),
            "views": dv,
            "likes": dl,
            "comments": dc,
            "reactions": dr,
            "interactions": dl + dc + dr,
            "reels": sum(1 for x in items if _get(x, "post_type") == "reel"),
            "photos": sum(1 for x in items if _get(x, "post_type") == "photo"),
            "carousels": sum(1 for x in items if _get(x, "post_type") == "carousel"),
            "videos": sum(1 for x in items if _get(x, "post_type") == "video"),
            "text": sum(1 for x in items if _get(x, "post_type") == "text"),
        })

    active_days = sum(1 for d in daily if d["posts"] > 0)
    span_days = max(1, len(daily)) if daily else 1
    avg_posts_per_day = round(tot_posts / span_days, 2) if tot_posts else 0.0

    peak_day_posts = max(daily, key=lambda d: (d["posts"], d["views"], d["interactions"])) if daily else None
    peak_day_views = max(daily, key=lambda d: (d["views"], d["interactions"], d["posts"])) if daily else None

    # Format breakdown
    fmt_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in sorted_posts:
        fmt_map[(_get(p, "post_type") or "other").lower()].append(p)

    formats: list[dict[str, Any]] = []
    for ftype, items in sorted(fmt_map.items(), key=lambda kv: -len(kv[1])):
        fv = sum(int(_get(x, "views") or 0) for x in items)
        fvw_n = sum(1 for x in items if _get(x, "views") is not None)
        fi = sum(_interactions(x) for x in items)
        formats.append({
            "type": ftype,
            "count": len(items),
            "share_pct": round((len(items) / tot_posts) * 100, 1) if tot_posts else 0.0,
            "total_views": fv,
            "avg_views": round(fv / fvw_n) if fvw_n else 0,
            "total_interactions": fi,
            "avg_interactions": round(fi / len(items), 1) if items else 0.0,
        })

    # Platform breakdown
    plat_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in sorted_posts:
        plat_map[_get(p, "platform", "unknown")].append(p)

    platforms: list[dict[str, Any]] = []
    for plat, items in sorted(plat_map.items(), key=lambda kv: -len(kv[1])):
        pv = sum(int(_get(x, "views") or 0) for x in items)
        pi = sum(_interactions(x) for x in items)
        platforms.append({
            "platform": plat,
            "count": len(items),
            "share_pct": round((len(items) / tot_posts) * 100, 1) if tot_posts else 0.0,
            "views": pv,
            "likes": sum(int(_get(x, "likes") or 0) for x in items),
            "comments": sum(int(_get(x, "comments") or 0) for x in items),
            "reactions": sum(int(_get(x, "reactions") or 0) for x in items),
            "interactions": pi,
        })

    # Page breakdown (useful for multi-page campaign mode)
    page_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in sorted_posts:
        key = f"{_get(p, 'platform', '')}:@{_get(p, 'page_handle', '')}"
        page_map[key].append(p)
    pages_breakdown: list[dict[str, Any]] = []
    for key, items in sorted(page_map.items(), key=lambda kv: -sum(int(_get(x, "views") or 0) for x in kv[1])):
        plat, handle = key.split(":@", 1)
        pages_breakdown.append({
            "platform": plat,
            "handle": handle,
            "count": len(items),
            "views": sum(int(_get(x, "views") or 0) for x in items),
            "interactions": sum(_interactions(x) for x in items),
            "likes": sum(int(_get(x, "likes") or 0) for x in items),
            "comments": sum(int(_get(x, "comments") or 0) for x in items),
            "reactions": sum(int(_get(x, "reactions") or 0) for x in items),
        })

    # Publishing schedule heatmap: 7 days (0=Mon..6=Sun) x 24 hours
    heat_counts = [[0 for _ in range(24)] for _ in range(7)]
    heat_eng = [[0 for _ in range(24)] for _ in range(7)]
    for p in sorted_posts:
        dt_loc = _get(p, "datetime_local", "")
        if len(dt_loc) >= 16:
            try:
                dt_obj = datetime.strptime(dt_loc[:16], "%Y-%m-%d %H:%M")
                heat_counts[dt_obj.weekday()][dt_obj.hour] += 1
                heat_eng[dt_obj.weekday()][dt_obj.hour] += _interactions(p)
            except ValueError:
                pass

    # Hashtag frequency (Arabic-normalized grouping, keeping most common display form)
    ht_counts: dict[str, int] = defaultdict(int)
    ht_views: dict[str, int] = defaultdict(int)
    ht_inter: dict[str, int] = defaultdict(int)
    ht_forms: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for p in sorted_posts:
        tags = _get(p, "hashtags")
        if tags is None:
            tags = extract_hashtags(_get(p, "caption", ""))
        elif not tags:
            tags = extract_hashtags(_get(p, "caption", ""))
        seen_in_post: set[str] = set()
        for t in tags:
            norm_k = normalize_hashtag(t)
            if not norm_k or norm_k in seen_in_post:
                continue
            seen_in_post.add(norm_k)
            ht_counts[norm_k] += 1
            ht_views[norm_k] += int(_get(p, "views") or 0)
            ht_inter[norm_k] += _interactions(p)
            ht_forms[norm_k][t] += 1

    hashtags: list[dict[str, Any]] = []
    for nk, cnt in sorted(ht_counts.items(), key=lambda kv: (-kv[1], -ht_views[kv[0]])):
        display = max(ht_forms[nk].items(), key=lambda kv: kv[1])[0]
        hashtags.append({
            "key": nk,
            "tag": display,
            "count": cnt,
            "views": ht_views[nk],
            "interactions": ht_inter[nk],
        })

    # Top posts
    top_by_views = sorted(sorted_posts, key=lambda p: (int(_get(p, "views") or 0), _interactions(p)), reverse=True)[:15]
    top_by_interactions = sorted(sorted_posts, key=lambda p: (_interactions(p), int(_get(p, "views") or 0)), reverse=True)[:15]
    top_by_comments = sorted(sorted_posts, key=lambda p: (int(_get(p, "comments") or 0), int(_get(p, "views") or 0)), reverse=True)[:10]

    # Period comparison delta (optional)
    deltas: Optional[dict[str, Any]] = None
    if compare_posts is not None:
        c_tot = len(compare_posts)
        c_views = sum(int(_get(p, "views") or 0) for p in compare_posts)
        c_inter = sum(_interactions(p) for p in compare_posts)
        c_likes = sum(int(_get(p, "likes") or 0) for p in compare_posts)
        c_cmts = sum(int(_get(p, "comments") or 0) for p in compare_posts)
        deltas = {
            "posts_pct": _pct_delta(tot_posts, c_tot),
            "views_pct": _pct_delta(tot_views, c_views),
            "interactions_pct": _pct_delta(tot_interactions, c_inter),
            "likes_pct": _pct_delta(tot_likes, c_likes),
            "comments_pct": _pct_delta(tot_comments, c_cmts),
            "compare_posts": c_tot,
            "compare_views": c_views,
            "compare_interactions": c_inter,
        }

    # Automated narrative highlights (honest, data-grounded bullets)
    insights = _build_insights(
        tot_posts=tot_posts,
        tot_views=tot_views,
        n_with_views=n_with_views,
        tot_interactions=tot_interactions,
        formats=formats,
        peak_day_views=peak_day_views,
        peak_day_posts=peak_day_posts,
        hashtags=hashtags,
        top_by_views=top_by_views,
        span_days=span_days,
    )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "span_days": span_days,
        "active_days": active_days,
        "profiles": profiles,
        "kpis": {
            "total_posts": tot_posts,
            "posts_with_views": n_with_views,
            "total_views": tot_views,
            "avg_views_per_viewed": avg_views_per_viewed,
            "total_likes": tot_likes,
            "total_comments": tot_comments,
            "total_reactions": tot_reactions,
            "total_interactions": tot_interactions,
            "avg_likes": avg_likes,
            "avg_comments": avg_comments,
            "avg_interactions": avg_interactions,
            "avg_posts_per_day": avg_posts_per_day,
            "engagement_rate_views_pct": eng_rate_on_views,
            "hashtag_count": len(hashtags),
            "peak_day_posts": peak_day_posts,
            "peak_day_views": peak_day_views,
            "top_post_views": top_by_views[0] if top_by_views else None,
            "top_post_interactions": top_by_interactions[0] if top_by_interactions else None,
            "top_post_comments": top_by_comments[0] if top_by_comments else None,
        },
        "daily": daily,
        "formats": formats,
        "platforms": platforms,
        "pages": pages_breakdown,
        "heatmap": {
            "counts": heat_counts,
            "engagement": heat_eng,
            "max_count": max((max(row) for row in heat_counts), default=0),
        },
        "hashtags": hashtags[:30],
        "top_by_views": top_by_views,
        "top_by_interactions": top_by_interactions,
        "top_by_comments": top_by_comments,
        "deltas": deltas,
        "insights": insights,
    }


def _pct_delta(curr: float, prev: float) -> Optional[float]:
    if prev == 0:
        return None if curr == 0 else 100.0
    return round(((curr - prev) / prev) * 100, 1)


def _build_date_axis(date_from: str, date_to: str) -> list[str]:
    try:
        d0 = datetime.strptime(date_from, "%Y-%m-%d").date()
        d1 = datetime.strptime(date_to, "%Y-%m-%d").date()
    except ValueError:
        return []
    if d1 < d0:
        d0, d1 = d1, d0
    # Cap huge accidental ranges at 366 days for chart legibility
    if (d1 - d0).days > 366:
        d0 = d1 - timedelta(days=366)
    out = []
    cur = d0
    while cur <= d1:
        out.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)
    return out


def _build_insights(
    *,
    tot_posts: int,
    tot_views: int,
    n_with_views: int,
    tot_interactions: int,
    formats: list[dict[str, Any]],
    peak_day_views: Optional[dict[str, Any]],
    peak_day_posts: Optional[dict[str, Any]],
    hashtags: list[dict[str, Any]],
    top_by_views: list[dict[str, Any]],
    span_days: int,
) -> list[dict[str, str]]:
    if tot_posts == 0:
        return []
    out: list[dict[str, str]] = []

    if formats:
        lead = formats[0]
        fmt_ar = {"reel": "الريلز", "photo": "الصور", "carousel": "الكاروسيل", "video": "الفيديو", "text": "المنشورات النصية"}.get(lead["type"], lead["type"])
        best_fmt = max((f for f in formats if f["avg_views"] > 0), key=lambda f: f["avg_views"], default=None)
        en = f"{lead['type'].title()}s dominate volume ({lead['count']} posts, {lead['share_pct']}% of total)."
        ar = f"تشكّل مادة {fmt_ar} النسبة الأكبر من النشر ({lead['count']} منشوراً بنسبة {lead['share_pct']}%)."
        if best_fmt:
            bf_ar = {"reel": "الريلز", "photo": "الصور", "carousel": "الكاروسيل", "video": "الفيديو", "text": "النص"}.get(best_fmt["type"], best_fmt["type"])
            en += f" Highest avg reach: {best_fmt['type'].title()} ({best_fmt['avg_views']:,} views/post)."
            ar += f" أعلى متوسط مشاهدة كان لـ {bf_ar} ({best_fmt['avg_views']:,} مشاهدة لكل مادة)."
        out.append({"en": en, "ar": ar})

    if peak_day_views and peak_day_views["views"] > 0 and tot_views > 0:
        share = round((peak_day_views["views"] / tot_views) * 100, 1)
        out.append({
            "en": f"Peak reach day was {peak_day_views['date']} with {peak_day_views['views']:,} views ({share}% of total views) across {peak_day_views['posts']} posts.",
            "ar": f"سُجّل أعلى انتشار يوم {peak_day_views['date']} بـ {peak_day_views['views']:,} مشاهدة ({share}% من إجمالي المشاهدات) عبر {peak_day_views['posts']} منشوراً.",
        })
    elif peak_day_posts and peak_day_posts["posts"] > 0:
        out.append({
            "en": f"Peak publishing day was {peak_day_posts['date']} with {peak_day_posts['posts']} posts.",
            "ar": f"سُجّل أعلى يوم نشر في {peak_day_posts['date']} بـ {peak_day_posts['posts']} منشوراً.",
        })

    if top_by_views:
        tp = top_by_views[0]
        tv = int(_get(tp, "views") or 0)
        ti = _interactions(tp)
        out.append({
            "en": f"Top performing post ({_get(tp, 'date_key', '')}, {_get(tp, 'post_type', '')}) reached {tv:,} views and {ti:,} interactions.",
            "ar": f"حصد المنشور الأعلى أداءً ({_get(tp, 'date_key', '')}) نحو {tv:,} مشاهدة و{ti:,} تفاعلاً.",
        })

    if hashtags:
        top3 = ", ".join(h["tag"] for h in hashtags[:3])
        out.append({
            "en": f"{len(hashtags)} unique hashtags detected (top: {top3}).",
            "ar": f"تم رصد {len(hashtags)} وسماً فريداً (الأبرز: {top3}).",
        })
    else:
        out.append({
            "en": "No hashtags (#) were detected in post captions during this period.",
            "ar": "لم يتم رصد أي وسوم (هاشتاغ #) في أوصاف المنشورات خلال هذه الفترة.",
        })

    return out
