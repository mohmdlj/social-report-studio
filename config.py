"""Central configuration, AppData paths, themes, and safe defaults."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Social Report Studio"
APP_SLUG = "SocialReportStudio"
APP_VERSION = "1.0.1"


def get_base_dir() -> Path:
    """Return app root directory (works both in dev and PyInstaller bundle)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def get_data_dir() -> Path:
    """Per-user local application data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data) / APP_SLUG
    else:
        base = Path.home() / f".{APP_SLUG.lower()}"
    base.mkdir(parents=True, exist_ok=True)
    return base


BASE_DIR = get_base_dir()
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = get_data_dir()
SESSIONS_DIR = DATA_DIR / "sessions"
CACHE_DIR = DATA_DIR / "cache"
THUMBS_DIR = CACHE_DIR / "thumbs"
LOGOS_DIR = DATA_DIR / "logos"
DB_PATH = CACHE_DIR / "social_reports.sqlite"
DEFAULT_EXPORT_DIR = Path.home() / "Documents" / "SocialReportStudio Exports"

for _d in (SESSIONS_DIR, CACHE_DIR, THUMBS_DIR, LOGOS_DIR, DEFAULT_EXPORT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Colorblind-safe, perceptually honest brand palettes
COLOR_PALETTES = {
    "ocean": {
        "id": "ocean",
        "name_en": "Ocean Navy",
        "name_ar": "أزرق محيطي",
        "primary": "#0B3D5C",
        "secondary": "#1D6FA5",
        "accent": "#E07A2F",
        "series": ["#0B3D5C", "#E07A2F", "#2A9D8F", "#6C5B7B", "#4E79A7", "#B07AA1"],
        "bg_tint": "#F1F5F9",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
    "emerald": {
        "id": "emerald",
        "name_en": "Forest Emerald",
        "name_ar": "أخضر زمردي",
        "primary": "#0F4C3A",
        "secondary": "#2A9D8F",
        "accent": "#D97706",
        "series": ["#0F4C3A", "#D97706", "#3B82F6", "#8B5CF6", "#10B981", "#64748B"],
        "bg_tint": "#F0FDF4",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
    "slate": {
        "id": "slate",
        "name_en": "Executive Slate",
        "name_ar": "رمادي تنفيذي",
        "primary": "#1E293B",
        "secondary": "#3B82F6",
        "accent": "#F59E0B",
        "series": ["#1E293B", "#3B82F6", "#F59E0B", "#14B8A6", "#8B5CF6", "#64748B"],
        "bg_tint": "#F8FAFC",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
    "indigo": {
        "id": "indigo",
        "name_en": "Royal Indigo",
        "name_ar": "نيلي ملكي",
        "primary": "#312E81",
        "secondary": "#4F46E5",
        "accent": "#0EA5E9",
        "series": ["#312E81", "#0EA5E9", "#F59E0B", "#10B981", "#EC4899", "#64748B"],
        "bg_tint": "#EEF2FF",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
    "burgundy": {
        "id": "burgundy",
        "name_en": "Editorial Crimson",
        "name_ar": "عنابي صحفي",
        "primary": "#6B1D2A",
        "secondary": "#9F1239",
        "accent": "#0E7490",
        "series": ["#6B1D2A", "#0E7490", "#D97706", "#475569", "#2A9D8F", "#6C5B7B"],
        "bg_tint": "#FFF1F2",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
    "teal": {
        "id": "teal",
        "name_en": "Deep Teal",
        "name_ar": "فيروزي داكن",
        "primary": "#115E59",
        "secondary": "#0891B2",
        "accent": "#EA580C",
        "series": ["#115E59", "#EA580C", "#4F46E5", "#CA8A04", "#0284C7", "#64748B"],
        "bg_tint": "#F0FDFA",
        "surface": "#FFFFFF",
        "text": "#0F172A",
        "muted": "#475569",
        "border": "#CBD5E1",
    },
}

DEFAULT_TIMEZONE = "Asia/Beirut"

COMMON_TIMEZONES = [
    "Asia/Beirut",
    "Asia/Riyadh",
    "Asia/Dubai",
    "Africa/Cairo",
    "Asia/Amman",
    "Asia/Baghdad",
    "Europe/London",
    "Europe/Paris",
    "Europe/Istanbul",
    "America/New_York",
    "America/Los_Angeles",
    "UTC",
]

# Polite scraping defaults for account safety
IG_MIN_DELAY_SEC = 1.2
IG_MAX_DELAY_SEC = 2.6
IG_DEFAULT_MAX_POSTS = 300
TG_DEFAULT_MAX_PAGES = 60
