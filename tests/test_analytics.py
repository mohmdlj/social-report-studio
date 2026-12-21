import json
from pathlib import Path
from pipeline.analytics import compute_analytics

REAL_IG = Path(r"C:\Users\semia\.gemini\antigravity\brain\1b8047c3-dc94-4038-bc5e-f63c9a95559e\scratch\iftiradiya_nov30_dec21.json")
THUMBS_DIR = Path(r"C:\Users\semia\.gemini\antigravity\brain\1b8047c3-dc94-4038-bc5e-f63c9a95559e\scratch\iftiradiya_full_thumbs_jpg")


def _load_real_ig_posts():
    raw = json.loads(REAL_IG.read_text(encoding="utf-8"))["posts"]
    out = []
    for p in raw:
        t = THUMBS_DIR / f"{p['id']}.jpg"
        out.append({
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
    return out


def test_real_iftiradiya_analytics():
    posts = _load_real_ig_posts()
    an = compute_analytics(
        posts,
        date_from="2026-11-30",
        date_to="2026-12-21",
        profiles=[{"platform": "instagram", "handle": "iftiradiya", "followers": 95949, "verified": True}],
    )
    k = an["kpis"]
    assert k["total_posts"] == 84
    assert k["posts_with_views"] == 51
    assert k["total_views"] == 3_171_640
    assert k["total_likes"] == 199_704
    assert k["total_comments"] == 7_197
    assert k["hashtag_count"] == 0
    assert k["peak_day_views"]["date"] == "2026-12-20"
    assert an["span_days"] == 22
    assert an["active_days"] == 22
