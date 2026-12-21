"""UTF-8 BOM CSV (Excel-safe Arabic) and formatted JSON raw exporters."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def export_csv(posts: list[dict[str, Any]], out_path: Path) -> Path:
    """Write posts to CSV with UTF-8 BOM so Microsoft Excel renders Arabic cleanly."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "platform", "page_handle", "post_id", "post_type",
        "datetime_local", "date_key", "views", "likes", "comments",
        "reactions", "total_interactions", "hashtags", "url", "caption",
    ]
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for p in posts:
            ti = int(p.get("likes") or 0) + int(p.get("comments") or 0) + int(p.get("reactions") or 0)
            writer.writerow({
                "platform": p.get("platform", ""),
                "page_handle": p.get("page_handle", ""),
                "post_id": p.get("post_id", ""),
                "post_type": p.get("post_type", ""),
                "datetime_local": p.get("datetime_local", ""),
                "date_key": p.get("date_key", ""),
                "views": "" if p.get("views") is None else p.get("views"),
                "likes": p.get("likes", 0),
                "comments": p.get("comments", 0),
                "reactions": p.get("reactions", 0),
                "total_interactions": ti,
                "hashtags": " ".join(p.get("hashtags") or []),
                "url": p.get("url", ""),
                "caption": (p.get("caption") or "").replace("\r\n", " ").replace("\n", " "),
            })
    return out_path


def export_json(
    posts: list[dict[str, Any]],
    analytics: dict[str, Any],
    meta: dict[str, Any],
    out_path: Path,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": meta,
        "summary": {k: v for k, v in analytics.items() if k not in ("top_by_views", "top_by_interactions", "top_by_comments")},
        "posts": posts,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out_path
