"""Pydantic request/response schemas for narrow, validated local API boundaries."""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class LoginAccountRequest(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    account_id: Optional[str] = None


class FavoritePageRequest(BaseModel):
    url: str = Field(..., min_length=5, max_length=300)
    label: str = Field("", max_length=80)


class ReportBrandOptions(BaseModel):
    org_name: str = Field("", max_length=120)
    prepared_by: str = Field("", max_length=120)
    subtitle: str = Field("", max_length=300)
    palette_id: str = Field("ocean", max_length=30)
    primary_color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    accent_color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    logo_path: str = Field("", max_length=400)
    language: Literal["ar", "en", "bilingual"] = "ar"
    page_size: Literal["A4", "Letter"] = "A4"
    gallery_cols: Literal[2, 3, 4] = 3
    footer_note: str = Field("", max_length=500)


class ReportSections(BaseModel):
    cover: bool = True
    kpis: bool = True
    insights: bool = True
    charts: bool = True
    daily_table: bool = True
    top_posts: bool = True
    all_posts_table: bool = False
    gallery: bool = True
    hashtags: bool = True
    heatmap: bool = True


class FilterOptions(BaseModel):
    hashtags: list[str] = Field(default_factory=list)
    hashtag_mode: Literal["any", "all"] = "any"
    exclude_hashtags: list[str] = Field(default_factory=list)
    include_keywords: list[str] = Field(default_factory=list)
    keyword_mode: Literal["any", "all"] = "any"
    exclude_keywords: list[str] = Field(default_factory=list)
    content_types: list[str] = Field(default_factory=lambda: ["reel", "video", "photo", "carousel", "text", "audio"])
    pages_filter: list[str] = Field(default_factory=list)  # e.g. ["instagram:iftiradiya", "telegram:moltaqae3lam"]
    arabic_normalize: bool = True
    include_pinned: bool = False
    min_views: int = Field(0, ge=0)
    min_interactions: int = Field(0, ge=0)
    top_n: int = Field(10, ge=3, le=50)


class StartJobRequest(BaseModel):
    title: str = Field("Social Media Report", min_length=1, max_length=200)
    page_urls: list[str] = Field(..., min_length=1, max_length=20)
    date_from: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    tz_name: str = Field("Asia/Beirut", max_length=60)
    instagram_account_id: Optional[str] = None
    max_posts_per_page: int = Field(250, ge=1, le=2000)
    download_thumbs: bool = True
    filters: FilterOptions = Field(default_factory=FilterOptions)
    brand: ReportBrandOptions = Field(default_factory=ReportBrandOptions)
    sections: ReportSections = Field(default_factory=ReportSections)
    compare_job_id: Optional[str] = None


class PreviewRequest(BaseModel):
    job_id: str
    title: Optional[str] = None
    date_from: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    filters: Optional[FilterOptions] = None
    brand: Optional[ReportBrandOptions] = None
    sections: Optional[ReportSections] = None
    compare_job_id: Optional[str] = None


class ExportRequest(BaseModel):
    job_id: str
    filename_template: str = Field("{page}_{from}_to_{to}", min_length=1, max_length=160)
    output_dir: str = Field(..., min_length=1, max_length=400)
    formats: list[Literal["pdf", "docx", "xlsx", "pptx", "html", "csv", "json"]] = Field(..., min_length=1)
    title: Optional[str] = None
    date_from: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    date_to: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    filters: Optional[FilterOptions] = None
    brand: Optional[ReportBrandOptions] = None
    sections: Optional[ReportSections] = None
    compare_job_id: Optional[str] = None


class SaveTemplateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    config: dict
    template_id: Optional[str] = None


class OpenPathRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=500)


class OpenUrlRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=300)
