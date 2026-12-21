"""Normalized data models and abstract connector interface."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Optional


@dataclass
class ProfileInfo:
    platform: str  # "instagram" | "telegram"
    handle: str
    display_name: str = ""
    url: str = ""
    verified: bool = False
    bio: str = ""
    category: str = ""
    followers: int = 0
    following: int = 0
    total_posts: int = 0
    avatar_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PostRecord:
    platform: str  # "instagram" | "telegram"
    page_handle: str
    post_id: str
    url: str
    post_type: str  # "reel" | "video" | "photo" | "carousel" | "text" | "audio"
    datetime_utc: str  # ISO 8601 UTC
    datetime_local: str  # YYYY-MM-DD HH:MM in target timezone
    date_key: str  # YYYY-MM-DD in target timezone
    caption: str = ""
    views: Optional[int] = None
    likes: int = 0
    comments: int = 0
    reactions: int = 0
    reactions_breakdown: list[dict[str, Any]] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)
    duration: str = ""
    thumbnail_url: str = ""
    local_thumb: str = ""
    pinned: bool = False

    @property
    def unique_key(self) -> str:
        return f"{self.platform}:{self.page_handle}:{self.post_id}"

    @property
    def total_interactions(self) -> int:
        return int(self.likes or 0) + int(self.comments or 0) + int(self.reactions or 0)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["unique_key"] = self.unique_key
        d["total_interactions"] = self.total_interactions
        return d


ProgressCallback = Callable[[dict[str, Any]], None]
CancelCheck = Callable[[], bool]
PauseWait = Callable[[], None]
