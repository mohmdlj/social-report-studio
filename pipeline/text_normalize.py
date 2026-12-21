"""Arabic/English text normalization, hashtag extraction, URL detection, and filename helpers."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from urllib.parse import urlparse

# Arabic diacritics (tashkeel) and tatweel
_AR_TASHKEEL_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_HASHTAG_RE = re.compile(r"#([\w\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]+)")
_INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1F]')

RESERVED_IG_PATHS = {
    "p", "reel", "reels", "stories", "explore", "accounts", "direct",
    "about", "legal", "privacy", "terms", "developer", "directory", "tv",
}
RESERVED_TG_PATHS = {
    "s", "addstickers", "addemoji", "share", "joinchat", "login", "proxy", "iv",
}


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for tolerant hashtag/keyword matching.

    - Strips tashkeel/diacritics & tatweel
    - Normalizes أ/إ/آ/ٱ -> ا, ى -> ي, ة -> ه, ؤ -> و, ئ -> ي
    - Lowercases Latin text
    """
    if not text:
        return ""
    s = unicodedata.normalize("NFKC", text)
    s = _AR_TASHKEEL_RE.sub("", s)
    trans = str.maketrans({
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
    })
    s = s.translate(trans)
    return s.lower().strip()


def normalize_hashtag(tag: str) -> str:
    """Normalize a hashtag without leading #."""
    cleaned = tag.strip().lstrip("#").strip()
    return normalize_arabic(cleaned)


def extract_hashtags(text: str) -> list[str]:
    """Return unique display hashtags (with leading #) in order of appearance."""
    if not text:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for m in _HASHTAG_RE.finditer(text):
        raw = m.group(1).strip("_")
        if not raw:
            continue
        key = normalize_hashtag(raw)
        if key and key not in seen:
            seen.add(key)
            out.append(f"#{m.group(1)}")
    return out


def parse_count(val: str | int | float | None) -> int:
    """Parse counts like '44K', '1.2M', '9,140', 42 -> int."""
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        return max(0, int(round(val)))
    s = str(val).strip().replace(",", "").replace(" ", "").upper()
    if not s:
        return 0
    mult = 1
    if s.endswith("K"):
        mult = 1_000
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1_000_000
        s = s[:-1]
    elif s.endswith("B"):
        mult = 1_000_000_000
        s = s[:-1]
    try:
        return max(0, int(round(float(s) * mult)))
    except ValueError:
        digits = re.sub(r"[^\d]", "", s)
        return int(digits) if digits else 0


def format_compact(n: int | float | None) -> str:
    """Format number cleanly (e.g. 3,171,640 -> 3.17M, 20,300 -> 20.3K)."""
    if n is None:
        return "0"
    v = float(n)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.2f}M".rstrip("0").rstrip(".") + ("M" if False else "")
    if v >= 10_000:
        return f"{v / 1_000:.1f}K".replace(".0K", "K")
    return f"{int(round(v)):,}"


def detect_page(raw_input: str) -> dict[str, str]:
    """Parse an Instagram or Telegram page URL / @handle into structured info.

    Raises ValueError if unsupported or invalid.
    """
    s = (raw_input or "").strip()
    if not s:
        raise ValueError("Page link cannot be empty.")

    # Allow bare URL without scheme
    if not s.startswith(("http://", "https://")) and ("instagram.com" in s or "t.me" in s or "telegram.me" in s):
        s = "https://" + s.lstrip("/")

    if s.startswith(("http://", "https://")):
        parsed = urlparse(s)
        host = parsed.netloc.lower().removeprefix("www.").removeprefix("m.")
        parts = [p for p in parsed.path.split("/") if p]
        if host == "instagram.com":
            if not parts:
                raise ValueError("Instagram URL must include a profile username.")
            handle = parts[0].lstrip("@").strip()
            if handle.lower() in RESERVED_IG_PATHS or not re.match(r"^[A-Za-z0-9._]{1,30}$", handle):
                raise ValueError(f"Invalid Instagram profile handle: {handle}")
            return {
                "platform": "instagram",
                "handle": handle.lower(),
                "url": f"https://www.instagram.com/{handle.lower()}/",
            }
        if host in ("t.me", "telegram.me"):
            if not parts:
                raise ValueError("Telegram URL must include a channel username.")
            if parts[0].lower() == "s" and len(parts) >= 2:
                handle = parts[1].lstrip("@").strip()
            else:
                handle = parts[0].lstrip("@").strip()
            if handle.lower() in RESERVED_TG_PATHS or handle.startswith("+") or not re.match(r"^[A-Za-z0-9_]{3,32}$", handle):
                raise ValueError(f"Invalid public Telegram channel handle: {handle}")
            return {
                "platform": "telegram",
                "handle": handle.lower(),
                "url": f"https://t.me/{handle}",
            }
        raise ValueError(f"Unsupported domain '{host}'. Use instagram.com or t.me links.")

    raise ValueError("Please enter a valid Instagram (instagram.com/...) or Telegram (t.me/...) URL.")


def sanitize_filename(name: str, fallback: str = "social_report") -> str:
    """Make a Windows-safe filename stem without extension."""
    s = _INVALID_FILENAME_RE.sub("_", (name or "").strip())
    s = re.sub(r"\s+", "_", s).strip("._ ")
    # Avoid Windows reserved device names
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if s.upper() in reserved or not s:
        s = fallback
    return s[:120]


def expand_filename_template(
    template: str,
    page: str = "report",
    date_from: str = "",
    date_to: str = "",
) -> str:
    """Expand smart tokens like {page}, {from}, {to}, {date} safely."""
    today = datetime.now().strftime("%Y-%m-%d")
    out = (template or "{page}_{from}_to_{to}").format_map(
        _SafeFormatDict(
            page=sanitize_filename(page, "report"),
            **{"from": date_from or today},
            to=date_to or today,
            date=today,
        )
    )
    return sanitize_filename(out, f"{sanitize_filename(page)}_{today}")


class _SafeFormatDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def matches_filters(
    post_text: str,
    post_type: str,
    hashtags: list[str] | None = None,
    hashtag_mode: str = "any",
    exclude_hashtags: list[str] | None = None,
    include_keywords: list[str] | None = None,
    keyword_mode: str = "any",
    exclude_keywords: list[str] | None = None,
    allowed_types: list[str] | None = None,
    arabic_normalize: bool = True,
    views: int | None = None,
    interactions: int = 0,
    min_views: int = 0,
    min_interactions: int = 0,
) -> bool:
    """Evaluate all optional content, hashtag, keyword, and metric filters against a single post."""
    if allowed_types:
        if post_type.lower() not in {t.lower() for t in allowed_types}:
            return False

    if min_views > 0 and int(views or 0) < min_views:
        return False
    if min_interactions > 0 and int(interactions or 0) < min_interactions:
        return False

    norm = normalize_arabic if arabic_normalize else (lambda x: (x or "").lower())
    haystack = norm(post_text or "")

    clean_tags = [t.strip() for t in (hashtags or []) if t.strip()]
    if clean_tags:
        target_tags = [normalize_hashtag(t) if arabic_normalize else t.lstrip("#").lower() for t in clean_tags]
        # Match either exact extracted hashtag or normalized substring (handles #tag_suffix variants)
        hits = [bool(tg) and (tg in haystack) for tg in target_tags]
        if hashtag_mode == "all":
            if not all(hits):
                return False
        else:
            if not any(hits):
                return False

    clean_exc_tags = [t.strip() for t in (exclude_hashtags or []) if t.strip()]
    if clean_exc_tags:
        exc_target = [normalize_hashtag(t) if arabic_normalize else t.lstrip("#").lower() for t in clean_exc_tags]
        if any(bool(tg) and (tg in haystack) for tg in exc_target):
            return False

    clean_inc = [norm(k) for k in (include_keywords or []) if k.strip()]
    if clean_inc:
        kw_hits = [k in haystack for k in clean_inc]
        if keyword_mode == "all":
            if not all(kw_hits):
                return False
        else:
            if not any(kw_hits):
                return False

    clean_exc = [norm(k) for k in (exclude_keywords or []) if k.strip()]
    if clean_exc and any(k in haystack for k in clean_exc):
        return False

    return True


_STOPWORDS = {
    # English
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "have", "has",
    "had", "not", "but", "you", "your", "our", "their", "they", "them", "will", "just", "all",
    "about", "into", "over", "after", "more", "than", "been", "being", "who", "what", "when",
    "where", "which", "how", "why", "http", "https", "www", "com",
    # Arabic
    "في", "من", "على", "إلى", "الى", "عن", "مع", "هذا", "هذه", "التي", "الذي", "الذين",
    "كان", "كانت", "أن", "ان", "إن", "ما", "لا", "لم", "لن", "قد", "هو", "هي", "هم", "هن",
    "كل", "بين", "بعد", "قبل", "عند", "حتى", "أو", "او", "ثم", "بل", "كما", "لكن", "غير",
    "منذ", "نحو", "ضد", "خلال", "حول", "هناك", "هنا", "الآن", "اليوم", "كل", "بأن", "ذلك",
    "تلك", "أمام", "تحت", "فوق", "دون", "ولم", "ولا", "وما", "وقد", "وهو", "وهي", "وفي",
    "ومن", "وعلى", "إلا", "الا", "مش", "بس", "اللي", "هيدا", "هيدي", "شو", "كيف", "وين",
}


def extract_top_terms(texts: list[str], limit: int = 14) -> list[dict[str, int | str]]:
    """Suggest frequent meaningful Arabic/Latin keywords across collected captions."""
    counts: dict[str, int] = {}
    display_forms: dict[str, str] = {}
    for txt in texts:
        seen_in_doc: set[str] = set()
        for raw in re.findall(r"[\u0600-\u06FFa-zA-Z]{3,}", txt or ""):
            norm_tok = normalize_arabic(raw)
            if len(norm_tok) < 3 or norm_tok in _STOPWORDS or norm_tok in seen_in_doc:
                continue
            seen_in_doc.add(norm_tok)
            counts[norm_tok] = counts.get(norm_tok, 0) + 1
            if norm_tok not in display_forms:
                display_forms[norm_tok] = raw
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])[:limit]
    return [{"term": display_forms[k], "count": v} for k, v in ranked if v >= 2]
