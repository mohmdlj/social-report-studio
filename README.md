# Social Report Studio

A zero-code Windows desktop tool for non-technical colleagues to generate modern, visual social media reports from **Instagram** (with saved in-app login) and **public Telegram channels**.

## Quick-Start Tutorials (English & العربية)

![Social Report Studio Tutorial](docs/SocialReportStudio_Tutorial.gif)

- 🎬 **English:** [Watch / Download HD Video Tutorial (MP4, 2.2 MB)](docs/SocialReportStudio_Tutorial.mp4) · [GIF](docs/SocialReportStudio_Tutorial.gif)
- 🎬 **العربية (Arabic):** [مشاهدة / تحميل الفيديو التعليمي بالعربية (MP4, 2.8 MB)](docs/SocialReportStudio_Tutorial_AR.mp4) · [GIF](docs/SocialReportStudio_Tutorial_AR.gif)
- ⬇️ **[Download Windows Installer & Portable ZIP (`v1.0.1`)](https://github.com/mohmdlj/social-report-studio/releases/tag/v1.0.1)**

## Features
- **No coding or terminal required** — double-click `SocialReportStudio.exe` (portable ZIP) or install with `SocialReportStudio-Setup.exe`.
- **Instagram Login Manager** — sign in once through a real visible Chrome/Edge window (2FA supported). Sessions stay saved locally under `%LOCALAPPDATA%\SocialReportStudio\sessions\`.
- **Telegram Public Channels** — paste any `t.me/<channel>` URL; no login required.
- **Combined Campaign Reports** — mix multiple Instagram and Telegram pages in one report.
- **Smart Filters** — date range presets, timezone selector (`Asia/Beirut` default), Arabic-normalized hashtag & keyword filters, content type toggles, pinned-post control.
- **Modern Visual Reports** — KPI hero cards, honest 0-baseline charts (volume, reach trend, engagement small multiples, format breakdown, Top 10, Day×Hour heatmap, hashtags), styled tables with inline data bars, and 2/3/4-column thumbnail galleries.
- **Neutral Branding** — upload your own logo, set org/team name, subtitle, prepared-by, footer note, and pick from 6 colorblind-safe palettes.
- **English & Arabic RTL** — toggle the app UI language anytime AND choose Arabic RTL, English LTR, or Bilingual per report.
- **Live Offline Preview & Re-export** — tweak titles, language, and colors without re-scraping.
- **7 Export Formats** — **PDF** (crisp vector), **DOCX** (editable Word), **XLSX** (Excel with formulas & native charts), **PPTX** (16:9 PowerPoint deck), **Interactive HTML**, **CSV** (UTF-8 BOM), and **JSON**.

## For Developers (Running from Source)
```powershell
pip install -r requirements.txt
python app_main.py
```

## Running Tests
```powershell
python -m pytest -v
```

## Building Windows Portable ZIP & Installer
```powershell
.\build\build_windows.ps1
```
Output files appear in `dist/`:
- `SocialReportStudio-Portable-win64.zip`
- `SocialReportStudio-Setup.exe` (requires Inno Setup 6)
