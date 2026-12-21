from fastapi.testclient import TestClient
from server.api import APP_TOKEN, app

client = TestClient(app)


def test_token_auth_required():
    r = client.get("/api/bootstrap")
    assert r.status_code == 401
    r_bad = client.get("/api/bootstrap", headers={"X-App-Token": "wrong-token"})
    assert r_bad.status_code == 401
    r_ok = client.get("/api/bootstrap", headers={"X-App-Token": APP_TOKEN})
    assert r_ok.status_code == 200
    data = r_ok.json()
    assert data["app_name"] == "Social Report Studio"
    assert len(data["palettes"]) == 6


def test_index_injects_token():
    r = client.get("/")
    assert r.status_code == 200
    assert APP_TOKEN in r.text
    assert "__SRS_APP_TOKEN__" not in r.text


def test_detect_page_rejects_bad_url():
    r = client.post("/api/pages/detect", headers={"X-App-Token": APP_TOKEN}, json={"url": "https://evil.example/x"})
    assert r.status_code == 422


def test_open_url_allowlist_and_logo_asset():
    r_unauth = client.post("/api/dialogs/open-url", json={"url": "https://mdlj.me/"})
    assert r_unauth.status_code == 401
    r_bad = client.post("/api/dialogs/open-url", headers={"X-App-Token": APP_TOKEN}, json={"url": "https://evil.example/"})
    assert r_bad.status_code == 422
    r_http = client.post("/api/dialogs/open-url", headers={"X-App-Token": APP_TOKEN}, json={"url": "http://mdlj.me/"})
    assert r_http.status_code == 422
    r_svg = client.get("/static/assets/mdlj-logo-mark.svg")
    assert r_svg.status_code == 200 and "<svg" in r_svg.text


def test_facets_count_and_custom_scope_preview():
    from server import storage
    jid = "test_cust_01"
    sample_posts = [
        {
            "platform": "telegram", "page_handle": "testch", "post_id": "1",
            "url": "https://t.me/testch/1", "post_type": "photo",
            "datetime_utc": "2026-12-05T10:00:00Z", "datetime_local": "2026-12-05 12:00",
            "date_key": "2026-12-05", "caption": "تغطية رياض الصلح #دفاعاً_عن_الوجود",
            "views": 1200, "likes": 0, "comments": 0, "reactions": 25, "hashtags": ["#دفاعاً_عن_الوجود"],
        },
        {
            "platform": "telegram", "page_handle": "testch", "post_id": "2",
            "url": "https://t.me/testch/2", "post_type": "video",
            "datetime_utc": "2026-12-18T10:00:00Z", "datetime_local": "2026-12-18 12:00",
            "date_key": "2026-12-18", "caption": "بيان رسمي حول السيادة #الأحد_نازلين",
            "views": 5000, "likes": 0, "comments": 0, "reactions": 80, "hashtags": ["#الأحد_نازلين"],
        },
    ]
    storage.save_job(
        job_id=jid, title="Scope Test",
        pages=[{"platform": "telegram", "handle": "testch", "url": "https://t.me/testch"}],
        date_from="2026-12-01", date_to="2026-12-21", tz_name="Asia/Beirut",
        options={}, status="completed", profiles=[], posts=sample_posts,
    )
    try:
        hdr = {"X-App-Token": APP_TOKEN}
        rf = client.get(f"/api/jobs/{jid}/facets", headers=hdr)
        assert rf.status_code == 200
        fj = rf.json()
        assert fj["total_posts"] == 2
        assert len(fj["hashtags"]) == 2

        # Filter by normalized Arabic hashtag
        rc = client.post("/api/reports/count", headers=hdr, json={
            "job_id": jid, "filters": {"hashtags": ["#دفاعا_عن_الوجود"], "arabic_normalize": True}
        })
        assert rc.status_code == 200 and rc.json() == {"matched": 1, "total": 2}

        # Filter by sub-date period + keyword
        rp = client.post("/api/reports/preview", headers=hdr, json={
            "job_id": jid, "date_from": "2026-12-10", "date_to": "2026-12-20",
            "filters": {"include_keywords": ["السيادة"], "min_views": 2000}
        })
        assert rp.status_code == 200
        assert "scope-strip" in rp.text
        assert "1 / 2" in rp.text
        assert "السيادة" in rp.text
    finally:
        storage.delete_job(jid)
