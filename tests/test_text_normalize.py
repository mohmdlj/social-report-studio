import pytest
from pipeline.text_normalize import (
    detect_page,
    expand_filename_template,
    extract_hashtags,
    extract_top_terms,
    matches_filters,
    normalize_arabic,
    parse_count,
    sanitize_filename,
)


def test_arabic_normalization():
    assert normalize_arabic("دفاعاً_عن_الوجود") == normalize_arabic("دفاعا_عن_الوجود")
    assert normalize_arabic("إبراهيم") == normalize_arabic("ابراهيم")
    assert normalize_arabic("الأحد_نازلين") == normalize_arabic("الاحد_نازلين")


def test_extract_hashtags():
    tags = extract_hashtags("تغطية #دفاعا_عن_الوجود و #دفاعاً_عن_الوجود و #الأحد_نازلين")
    assert len(tags) == 2


def test_parse_count():
    assert parse_count("44K") == 44000
    assert parse_count("1.5M") == 1500000
    assert parse_count("9,140") == 9140
    assert parse_count("") == 0
    assert parse_count(None) == 0


def test_detect_page():
    ig = detect_page("https://www.instagram.com/iftiradiya")
    assert ig == {"platform": "instagram", "handle": "iftiradiya", "url": "https://www.instagram.com/iftiradiya/"}
    tg = detect_page("https://t.me/s/moltaqae3lam")
    assert tg == {"platform": "telegram", "handle": "moltaqae3lam", "url": "https://t.me/moltaqae3lam"}
    with pytest.raises(ValueError):
        detect_page("https://example.com/foo")


def test_matches_filters():
    text = "تجمع ضخم في ساحة رياض الصلح #دفاعاً_عن_الوجود اليوم #اعلان"
    assert matches_filters(text, "reel", hashtags=["#دفاعا_عن_الوجود"], arabic_normalize=True)
    assert not matches_filters(text, "reel", exclude_hashtags=["#إعلان"], arabic_normalize=True)
    assert matches_filters(text, "reel", include_keywords=["رياض الصلح", "تجمع"], keyword_mode="all", arabic_normalize=True)
    assert not matches_filters(text, "reel", include_keywords=["رياض الصلح", "غير موجود"], keyword_mode="all", arabic_normalize=True)
    assert matches_filters(text, "reel", views=5000, interactions=300, min_views=1000, min_interactions=200)
    assert not matches_filters(text, "reel", views=500, interactions=300, min_views=1000)
    assert not matches_filters(text, "photo", allowed_types=["reel"])
    assert not matches_filters(text, "reel", exclude_keywords=["ضخم"])


def test_extract_top_terms():
    terms = extract_top_terms(["ساحة رياض الصلح اليوم", "مسيرة في ساحة رياض الصلح", "كلمة حول السيادة"])
    names = [t["term"] for t in terms]
    assert "ساحة" in names or "رياض" in names or "الصلح" in names


def test_filename_helpers():
    assert sanitize_filename('bad:name*here?.pdf') == "bad_name_here_.pdf"
    stem = expand_filename_template("{page}_{from}_to_{to}", page="iftiradiya", date_from="2026-11-30", date_to="2026-12-21")
    assert stem == "iftiradiya_2026-11-30_to_2026-12-21"
