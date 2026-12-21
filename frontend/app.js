/* Social Report Studio — Zero-framework desktop UI controller */
(function () {
  const TOKEN = window.__SRS_TOKEN__ || "";
  const state = {
    uiLang: "en",
    palettes: [],
    selectedPalette: "ocean",
    logoPath: "",
    accounts: [],
    favorites: [],
    templates: [],
    jobs: [],
    activeJobId: null,
    currentPreviewJobId: null,
    currentFacets: null,
    countTimer: null,
    pollTimer: null,
    isPaused: false,
  };

  function apiHeaders() {
    return { "Content-Type": "application/json", "X-App-Token": TOKEN };
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: { ...apiHeaders(), ...(opts.headers || {}) },
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const j = await res.json();
        detail = j.detail || detail;
      } catch {}
      throw new Error(detail);
    }
    const ct = res.headers.get("content-type") || "";
    return ct.includes("application/json") ? res.json() : res.text();
  }

  function toast(msg, kind = "") {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.className = "toast show" + (kind ? ` ${kind}` : "");
    clearTimeout(window.__toastT);
    window.__toastT = setTimeout(() => (el.className = "toast"), 3600);
  }

  function t(key) {
    return (window.SRS_I18N[state.uiLang] || window.SRS_I18N.en)[key] || key;
  }

  function applyLang() {
    document.documentElement.lang = state.uiLang;
    document.documentElement.dir = state.uiLang === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (k) el.textContent = t(k);
    });
  }

  function switchView(view) {
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${view}`));
    if (view === "preview" && state.currentPreviewJobId) {
      loadPreview(state.currentPreviewJobId, getPreviewOverrides());
    }
    if (view === "history") refreshJobsAndTemplates();
    if (view === "accounts") refreshAccounts();
  }

  function fmtDate(d) {
    return d.toISOString().slice(0, 10);
  }

  function setDatePreset(preset) {
    const today = new Date();
    let from = new Date(today);
    let to = new Date(today);
    if (preset === "7d") from.setDate(today.getDate() - 6);
    else if (preset === "14d") from.setDate(today.getDate() - 13);
    else if (preset === "30d") from.setDate(today.getDate() - 29);
    else if (preset === "this_month") from = new Date(today.getFullYear(), today.getMonth(), 1);
    else if (preset === "prev_month") {
      from = new Date(today.getFullYear(), today.getMonth() - 1, 1);
      to = new Date(today.getFullYear(), today.getMonth(), 0);
    }
    document.getElementById("inp-from").value = fmtDate(from);
    document.getElementById("inp-to").value = fmtDate(to);
  }

  function renderPalettes() {
    const grid = document.getElementById("palette-grid");
    const sel = document.getElementById("exp-palette");
    grid.innerHTML = "";
    sel.innerHTML = "";
    for (const p of state.palettes) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "pal-card" + (p.id === state.selectedPalette ? " selected" : "");
      const name = state.uiLang === "ar" ? p.name_ar : p.name_en;
      btn.innerHTML = `<span class="pal-dot" style="background:${p.primary}"></span><span class="pal-dot" style="background:${p.accent}"></span><span>${name}</span>`;
      btn.onclick = () => {
        state.selectedPalette = p.id;
        sel.value = p.id;
        renderPalettes();
      };
      grid.appendChild(btn);

      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = name;
      sel.appendChild(opt);
    }
    sel.value = state.selectedPalette;
  }

  function renderFavorites() {
    const wrap = document.getElementById("favorites-chips");
    wrap.innerHTML = "";
    for (const f of state.favorites) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `chip ${f.platform === "instagram" ? "ig" : "tg"}`;
      chip.innerHTML = `${f.platform === "instagram" ? "IG" : "TG"} @${f.handle} <span class="chip-x" title="Remove">×</span>`;
      chip.onclick = async (ev) => {
        if (ev.target.classList.contains("chip-x")) {
          ev.stopPropagation();
          await api(`/api/favorites/${f.id}`, { method: "DELETE" });
          state.favorites = state.favorites.filter((x) => x.id !== f.id);
          renderFavorites();
          return;
        }
        const ta = document.getElementById("inp-pages");
        const cur = ta.value.trim();
        if (!cur.includes(f.url)) ta.value = cur ? `${cur}\n${f.url}` : f.url;
      };
      wrap.appendChild(chip);
    }
  }

  function renderAccounts() {
    const list = document.getElementById("accounts-list");
    const sel = document.getElementById("inp-ig-account");
    sel.innerHTML = "";
    if (!state.accounts.length) {
      list.innerHTML = `<p class="hint">${t("no_accounts")}</p>`;
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "— Sign in under Accounts —";
      sel.appendChild(opt);
      return;
    }
    list.innerHTML = "";
    for (const a of state.accounts) {
      const badgeCls = a.status === "connected" ? "status-ok" : a.status === "needs_login" ? "status-warn" : "status-err";
      const row = document.createElement("div");
      row.className = "item-row";
      row.innerHTML = `
        <div>
          <div class="item-title">${a.label} ${a.username ? `(@${a.username})` : ""}</div>
          <div class="item-sub"><span class="status-badge ${badgeCls}">${a.status}</span> ${a.last_verified ? `• Verified: ${a.last_verified}` : ""}</div>
        </div>
        <div class="row-inline">
          <button class="btn btn-ghost btn-sm" data-act="verify">${t("verify")}</button>
          <button class="btn btn-ghost btn-sm" data-act="relogin">Re-login</button>
          <button class="btn btn-danger btn-sm" data-act="del">${t("remove")}</button>
        </div>
      `;
      row.querySelector('[data-act="verify"]').onclick = async () => {
        toast("Verifying Instagram session…");
        try {
          const r = await api(`/api/accounts/${a.id}/verify`, { method: "POST" });
          toast(r.connected ? "Session is active!" : `Needs login: ${r.reason}`, r.connected ? "ok" : "err");
          await refreshAccounts();
        } catch (e) { toast(e.message, "err"); }
      };
      row.querySelector('[data-act="relogin"]').onclick = () => runIgLogin(a.label, a.id);
      row.querySelector('[data-act="del"]').onclick = async () => {
        await api(`/api/accounts/${a.id}`, { method: "DELETE" });
        toast("Account session removed.", "ok");
        await refreshAccounts();
      };
      list.appendChild(row);

      const opt = document.createElement("option");
      opt.value = a.id;
      opt.textContent = `${a.label}${a.username ? ` (@${a.username})` : ""} [${a.status}]`;
      sel.appendChild(opt);
    }
  }

  function renderTemplatesAndJobs() {
    const tWrap = document.getElementById("templates-list");
    if (!state.templates.length) {
      tWrap.innerHTML = `<p class="hint">No saved templates yet. Use "Save as Template" on the New Report page.</p>`;
    } else {
      tWrap.innerHTML = "";
      for (const tpl of state.templates) {
        const row = document.createElement("div");
        row.className = "item-row";
        row.innerHTML = `
          <div><div class="item-title">${tpl.name}</div><div class="item-sub">Updated ${tpl.updated_at}</div></div>
          <div class="row-inline">
            <button class="btn btn-primary btn-sm" data-act="load">${t("load_tpl")}</button>
            <button class="btn btn-danger btn-sm" data-act="del">${t("remove")}</button>
          </div>
        `;
        row.querySelector('[data-act="load"]').onclick = () => { applyConfigToForm(tpl.config); switchView("new"); toast("Template loaded!", "ok"); };
        row.querySelector('[data-act="del"]').onclick = async () => {
          await api(`/api/templates/${tpl.id}`, { method: "DELETE" });
          await refreshJobsAndTemplates();
        };
        tWrap.appendChild(row);
      }
    }

    const jWrap = document.getElementById("jobs-list");
    if (!state.jobs.length) {
      jWrap.innerHTML = `<p class="hint">No collected reports yet.</p>`;
    } else {
      jWrap.innerHTML = "";
      for (const j of state.jobs) {
        const pgTxt = (j.pages || []).map((p) => `${p.platform === "instagram" ? "IG" : "TG"} @${p.handle}`).join(", ");
        const badgeCls = j.status === "completed" ? "status-ok" : j.status === "failed" ? "status-err" : "status-warn";
        const row = document.createElement("div");
        row.className = "item-row";
        row.innerHTML = `
          <div>
            <div class="item-title">${j.title}</div>
            <div class="item-sub"><span class="status-badge ${badgeCls}">${j.status}</span> • ${j.post_count || 0} posts • ${pgTxt} • ${j.date_from} → ${j.date_to}</div>
          </div>
          <div class="row-inline">
            <button class="btn btn-primary btn-sm" data-act="open">${t("open_preview")}</button>
            <button class="btn btn-danger btn-sm" data-act="del">${t("remove")}</button>
          </div>
        `;
        row.querySelector('[data-act="open"]').onclick = () => openJobInPreview(j.id, j.title);
        row.querySelector('[data-act="del"]').onclick = async () => {
          await api(`/api/jobs/${j.id}`, { method: "DELETE" });
          await refreshJobsAndTemplates();
        };
        jWrap.appendChild(row);
      }
    }
  }

  function splitCsv(val) {
    return (val || "").split(",").map((x) => x.trim()).filter(Boolean);
  }

  function collectFormPayload() {
    const urls = document.getElementById("inp-pages").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    const sections = {};
    document.querySelectorAll(".sec-chk").forEach((ch) => (sections[ch.value] = ch.checked));
    const types = Array.from(document.querySelectorAll(".ct-chk:checked")).map((ch) => ch.value);
    return {
      title: document.getElementById("inp-title").value.trim() || "Social Media Report",
      page_urls: urls,
      date_from: document.getElementById("inp-from").value,
      date_to: document.getElementById("inp-to").value,
      tz_name: document.getElementById("inp-tz").value || "Asia/Beirut",
      instagram_account_id: document.getElementById("inp-ig-account").value || null,
      max_posts_per_page: parseInt(document.getElementById("inp-max-posts").value || "250", 10),
      download_thumbs: document.getElementById("inp-dl-thumbs").checked,
      filters: {
        hashtags: splitCsv(document.getElementById("inp-hashtags").value),
        hashtag_mode: document.getElementById("inp-ht-mode").value,
        exclude_hashtags: splitCsv(document.getElementById("inp-exc-hashtags").value),
        include_keywords: splitCsv(document.getElementById("inp-inc-kw").value),
        keyword_mode: document.getElementById("inp-kw-mode").value,
        exclude_keywords: splitCsv(document.getElementById("inp-exc-kw").value),
        content_types: types,
        pages_filter: [],
        arabic_normalize: document.getElementById("inp-ar-norm").checked,
        include_pinned: document.getElementById("inp-pinned").checked,
        min_views: parseInt(document.getElementById("inp-min-views").value || "0", 10),
        min_interactions: parseInt(document.getElementById("inp-min-inter").value || "0", 10),
        top_n: parseInt(document.getElementById("inp-top-n").value || "10", 10),
      },
      brand: {
        org_name: document.getElementById("inp-org").value.trim(),
        prepared_by: document.getElementById("inp-prepared").value.trim(),
        subtitle: document.getElementById("inp-subtitle").value.trim(),
        palette_id: state.selectedPalette,
        logo_path: state.logoPath,
        language: document.getElementById("inp-rep-lang").value,
        page_size: document.getElementById("inp-page-size").value,
        gallery_cols: parseInt(document.getElementById("inp-gal-cols").value || "3", 10),
        footer_note: document.getElementById("inp-footer-note").value.trim(),
      },
      sections,
    };
  }

  function applyConfigToForm(cfg) {
    if (!cfg) return;
    if (cfg.page_urls) document.getElementById("inp-pages").value = cfg.page_urls.join("\n");
    if (cfg.title) document.getElementById("inp-title").value = cfg.title;
    if (cfg.tz_name) document.getElementById("inp-tz").value = cfg.tz_name;
    if (cfg.brand) {
      document.getElementById("inp-org").value = cfg.brand.org_name || "";
      document.getElementById("inp-prepared").value = cfg.brand.prepared_by || "";
      document.getElementById("inp-subtitle").value = cfg.brand.subtitle || "";
      document.getElementById("inp-rep-lang").value = cfg.brand.language || "ar";
      document.getElementById("inp-page-size").value = cfg.brand.page_size || "A4";
      document.getElementById("inp-gal-cols").value = String(cfg.brand.gallery_cols || 3);
      document.getElementById("inp-footer-note").value = cfg.brand.footer_note || "";
      state.selectedPalette = cfg.brand.palette_id || "ocean";
      state.logoPath = cfg.brand.logo_path || "";
      document.getElementById("logo-status").textContent = state.logoPath ? state.logoPath.split(/[\\/]/).pop() : "";
      renderPalettes();
    }
    if (cfg.filters) {
      document.getElementById("inp-hashtags").value = (cfg.filters.hashtags || []).join(", ");
      document.getElementById("inp-exc-hashtags").value = (cfg.filters.exclude_hashtags || []).join(", ");
      document.getElementById("inp-inc-kw").value = (cfg.filters.include_keywords || []).join(", ");
      document.getElementById("inp-kw-mode").value = cfg.filters.keyword_mode || "any";
      document.getElementById("inp-exc-kw").value = (cfg.filters.exclude_keywords || []).join(", ");
      document.getElementById("inp-ht-mode").value = cfg.filters.hashtag_mode || "any";
      document.getElementById("inp-min-views").value = String(cfg.filters.min_views || 0);
      document.getElementById("inp-min-inter").value = String(cfg.filters.min_interactions || 0);
      document.getElementById("inp-top-n").value = String(cfg.filters.top_n || 10);
      document.getElementById("inp-ar-norm").checked = cfg.filters.arabic_normalize !== false;
      document.getElementById("inp-pinned").checked = !!cfg.filters.include_pinned;
    }
  }

  async function refreshAccounts() {
    const res = await api("/api/accounts");
    state.accounts = res.accounts || [];
    renderAccounts();
  }

  async function refreshJobsAndTemplates() {
    const [jr, tr] = await Promise.all([api("/api/jobs"), api("/api/templates")]);
    state.jobs = jr.jobs || [];
    state.templates = tr.templates || [];
    renderTemplatesAndJobs();
  }

  async function runIgLogin(label, accountId = null) {
    toast("Opening Instagram login window… Please complete login & any 2FA in that browser window.");
    try {
      const r = await api("/api/accounts/instagram/login", {
        method: "POST",
        body: JSON.stringify({ label: label || "Instagram Work Account", account_id: accountId }),
      });
      toast(r.ok ? "Instagram connected & session saved!" : "Login not completed yet.", r.ok ? "ok" : "err");
      await refreshAccounts();
    } catch (e) {
      toast(e.message, "err");
    }
  }

  function appendCsvToken(inputId, token) {
    const el = document.getElementById(inputId);
    const items = splitCsv(el.value);
    const exists = items.some((x) => x.toLowerCase() === token.toLowerCase());
    if (exists) {
      el.value = items.filter((x) => x.toLowerCase() !== token.toLowerCase()).join(", ");
    } else {
      items.push(token);
      el.value = items.join(", ");
    }
    scheduleLiveCount();
  }

  function renderFacets(facets) {
    state.currentFacets = facets;
    document.getElementById("exp-from").value = facets.date_from || facets.min_date || "";
    document.getElementById("exp-to").value = facets.date_to || facets.max_date || "";
    document.getElementById("exp-from").min = facets.min_date || "";
    document.getElementById("exp-from").max = facets.max_date || "";
    document.getElementById("exp-to").min = facets.min_date || "";
    document.getElementById("exp-to").max = facets.max_date || "";

    const opts = facets.options || {};
    const f = opts.filters || {};
    document.getElementById("exp-hashtags").value = (f.hashtags || []).join(", ");
    document.getElementById("exp-ht-mode").value = f.hashtag_mode || "any";
    document.getElementById("exp-exc-hashtags").value = (f.exclude_hashtags || []).join(", ");
    document.getElementById("exp-inc-kw").value = (f.include_keywords || []).join(", ");
    document.getElementById("exp-kw-mode").value = f.keyword_mode || "any";
    document.getElementById("exp-exc-kw").value = (f.exclude_keywords || []).join(", ");
    document.getElementById("exp-min-views").value = String(f.min_views || 0);
    document.getElementById("exp-min-inter").value = String(f.min_interactions || 0);
    document.getElementById("exp-top-n").value = String(f.top_n || 10);
    document.getElementById("exp-ar-norm").checked = f.arabic_normalize !== false;
    document.getElementById("exp-pinned").checked = !!f.include_pinned;

    const b = opts.brand || {};
    document.getElementById("exp-lang").value = b.language || "ar";
    document.getElementById("exp-palette").value = b.palette_id || "ocean";
    document.getElementById("exp-page-size").value = b.page_size || "A4";
    document.getElementById("exp-gal-cols").value = String(b.gallery_cols || 3);

    const sec = opts.sections || {};
    document.querySelectorAll(".exp-sec-chk").forEach((ch) => {
      if (ch.value in sec) ch.checked = !!sec[ch.value];
    });

    // Hashtag clickable pills from actual collected posts
    const htWrap = document.getElementById("exp-hashtag-suggestions");
    htWrap.innerHTML = "";
    if (!(facets.hashtags || []).length) {
      htWrap.innerHTML = `<span class="hint" style="margin:0">— none detected —</span>`;
    } else {
      for (const h of facets.hashtags.slice(0, 14)) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip mini";
        chip.textContent = `${h.tag} (${h.count})`;
        chip.onclick = () => {
          appendCsvToken("exp-hashtags", h.tag);
          chip.classList.toggle("active");
        };
        htWrap.appendChild(chip);
      }
    }

    // Suggested frequent keywords from captions
    const kwWrap = document.getElementById("exp-kw-suggestions");
    kwWrap.innerHTML = "";
    for (const kw of (facets.suggested_keywords || []).slice(0, 12)) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip mini";
      chip.textContent = `${kw.term} (${kw.count})`;
      chip.onclick = () => {
        appendCsvToken("exp-inc-kw", kw.term);
        chip.classList.toggle("active");
      };
      kwWrap.appendChild(chip);
    }

    // Content type checkboxes with real counts
    const typesWrap = document.getElementById("exp-types-list");
    typesWrap.innerHTML = "";
    const activeTypes = new Set((f.content_types && f.content_types.length ? f.content_types : (facets.content_types || []).map((x) => x.type)));
    for (const ct of facets.content_types || []) {
      const lbl = document.createElement("label");
      lbl.className = "check-pill";
      lbl.innerHTML = `<input type="checkbox" class="exp-ct-chk" value="${ct.type}" ${activeTypes.has(ct.type) ? "checked" : ""}> ${ct.type} (${ct.count})`;
      lbl.querySelector("input").onchange = scheduleLiveCount;
      typesWrap.appendChild(lbl);
    }

    // Page filter checkboxes (only shown when multi-page job)
    const pagesWrap = document.getElementById("exp-pages-wrap");
    const pagesList = document.getElementById("exp-pages-list");
    if ((facets.pages || []).length > 1) {
      pagesWrap.style.display = "block";
      pagesList.innerHTML = "";
      for (const pg of facets.pages) {
        const lbl = document.createElement("label");
        lbl.className = "check-pill";
        lbl.innerHTML = `<input type="checkbox" class="exp-pg-chk" value="${pg.key}" checked> ${pg.key} (${pg.count})`;
        lbl.querySelector("input").onchange = scheduleLiveCount;
        pagesList.appendChild(lbl);
      }
    } else {
      pagesWrap.style.display = "none";
      pagesList.innerHTML = "";
    }

    scheduleLiveCount();
  }

  function getPreviewOverrides() {
    const sections = {};
    document.querySelectorAll(".exp-sec-chk").forEach((ch) => (sections[ch.value] = ch.checked));
    const ctEls = document.querySelectorAll(".exp-ct-chk");
    const content_types = ctEls.length
      ? Array.from(ctEls).filter((c) => c.checked).map((c) => c.value)
      : ["reel", "video", "photo", "carousel", "text", "audio"];
    const pgEls = document.querySelectorAll(".exp-pg-chk");
    const pages_filter = pgEls.length && Array.from(pgEls).some((c) => !c.checked)
      ? Array.from(pgEls).filter((c) => c.checked).map((c) => c.value)
      : [];
    return {
      title: document.getElementById("exp-title").value.trim() || undefined,
      date_from: document.getElementById("exp-from").value || undefined,
      date_to: document.getElementById("exp-to").value || undefined,
      filters: {
        hashtags: splitCsv(document.getElementById("exp-hashtags").value),
        hashtag_mode: document.getElementById("exp-ht-mode").value || "any",
        exclude_hashtags: splitCsv(document.getElementById("exp-exc-hashtags").value),
        include_keywords: splitCsv(document.getElementById("exp-inc-kw").value),
        keyword_mode: document.getElementById("exp-kw-mode").value || "any",
        exclude_keywords: splitCsv(document.getElementById("exp-exc-kw").value),
        content_types: content_types.length ? content_types : ["__none__"],
        pages_filter,
        arabic_normalize: document.getElementById("exp-ar-norm").checked,
        include_pinned: document.getElementById("exp-pinned").checked,
        min_views: parseInt(document.getElementById("exp-min-views").value || "0", 10),
        min_interactions: parseInt(document.getElementById("exp-min-inter").value || "0", 10),
        top_n: parseInt(document.getElementById("exp-top-n").value || "10", 10),
      },
      brand: {
        ...collectFormPayload().brand,
        language: document.getElementById("exp-lang").value,
        palette_id: document.getElementById("exp-palette").value,
        page_size: document.getElementById("exp-page-size").value,
        gallery_cols: parseInt(document.getElementById("exp-gal-cols").value || "3", 10),
      },
      sections,
    };
  }

  function scheduleLiveCount() {
    if (!state.currentPreviewJobId) return;
    clearTimeout(state.countTimer);
    state.countTimer = setTimeout(async () => {
      try {
        const res = await api("/api/reports/count", {
          method: "POST",
          body: JSON.stringify({ job_id: state.currentPreviewJobId, ...getPreviewOverrides() }),
        });
        const badge = document.getElementById("match-badge");
        badge.textContent = `${t("matching_lbl")} ${res.matched} ${t("of_lbl")} ${res.total} ${t("posts_lbl")}`;
        badge.className = "match-badge" + (res.matched === 0 ? " zero" : "");
      } catch {}
    }, 180);
  }

  async function openJobInPreview(jobId, titleHint = "") {
    state.currentPreviewJobId = jobId;
    try {
      const facets = await api(`/api/jobs/${jobId}/facets`);
      document.getElementById("exp-title").value = titleHint || facets.title || "";
      document.getElementById("preview-job-meta").textContent = `${facets.date_from} → ${facets.date_to}  •  ${facets.total_posts} collected posts`;
      renderFacets(facets);
      switchView("preview");
      await loadPreview(jobId, getPreviewOverrides());
    } catch (e) {
      toast(e.message, "err");
    }
  }

  async function loadPreview(jobId, overrides = {}) {
    const frame = document.getElementById("preview-frame");
    try {
      const htmlText = await api("/api/reports/preview", {
        method: "POST",
        body: JSON.stringify({ job_id: jobId, ...overrides }),
      });
      frame.srcdoc = htmlText;
    } catch (e) {
      toast(e.message, "err");
    }
  }

  function pollJob(jobId) {
    const drawer = document.getElementById("progress-drawer");
    drawer.classList.add("visible");
    clearInterval(state.pollTimer);
    state.pollTimer = setInterval(async () => {
      try {
        const st = await api(`/api/jobs/${jobId}/status`);
        document.getElementById("prog-fill").style.width = `${st.progress || 0}%`;
        document.getElementById("prog-msg").textContent = st.message || st.status;
        state.isPaused = !!st.paused;
        document.getElementById("btn-pause-job").textContent = state.isPaused ? t("resume") : t("pause");

        if (["completed", "failed", "cancelled"].includes(st.status)) {
          clearInterval(state.pollTimer);
          setTimeout(() => drawer.classList.remove("visible"), 2200);
          await refreshJobsAndTemplates();
          if (st.status === "completed") {
            toast(`Report data ready (${st.post_count} posts)!`, "ok");
            openJobInPreview(jobId, document.getElementById("inp-title").value);
          } else if (st.status === "failed") {
            toast(st.error || "Collection failed.", "err");
          } else {
            toast("Collection cancelled.");
          }
        }
      } catch {}
    }, 900);
  }

  async function init() {
    const boot = await api("/api/bootstrap");
    state.uiLang = boot.ui_lang || "en";
    state.palettes = boot.palettes || [];
    state.accounts = boot.accounts || [];
    state.favorites = boot.favorites || [];
    state.templates = boot.templates || [];
    state.jobs = boot.jobs || [];

    document.getElementById("ver-badge").textContent = `v${boot.version}`;
    document.getElementById("browser-info").textContent = `Browser engine detected: ${boot.browser_channel}`;
    document.getElementById("exp-dir").value = boot.default_export_dir || "";

    const tzSel = document.getElementById("inp-tz");
    for (const tz of boot.timezones || []) {
      const o = document.createElement("option");
      o.value = tz;
      o.textContent = tz;
      tzSel.appendChild(o);
    }
    tzSel.value = boot.default_timezone || "Asia/Beirut";

    setDatePreset("30d");
    applyLang();
    renderPalettes();
    renderFavorites();
    renderAccounts();
    renderTemplatesAndJobs();

    // Events
    document.querySelectorAll(".nav-btn").forEach((b) => (b.onclick = () => switchView(b.dataset.view)));
    document.querySelectorAll("[data-preset]").forEach((b) => (b.onclick = () => setDatePreset(b.dataset.preset)));

    document.getElementById("btn-toggle-lang").onclick = async () => {
      state.uiLang = state.uiLang === "en" ? "ar" : "en";
      await api("/api/settings/ui-lang", { method: "POST", body: JSON.stringify({ lang: state.uiLang }) });
      applyLang();
      renderPalettes();
      renderAccounts();
    };

    const mdljLink = document.getElementById("link-mdlj-labs");
    if (mdljLink) {
      mdljLink.onclick = async (ev) => {
        ev.preventDefault();
        try {
          await api("/api/dialogs/open-url", {
            method: "POST",
            body: JSON.stringify({ url: "https://mdlj.me/" }),
          });
        } catch (e) {
          toast(e.message, "err");
        }
      };
    }

    document.getElementById("btn-save-fav").onclick = async () => {
      const urls = document.getElementById("inp-pages").value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
      if (!urls.length) return toast("Paste a page link first.", "err");
      let added = 0;
      for (const u of urls) {
        try {
          const r = await api("/api/favorites", { method: "POST", body: JSON.stringify({ url: u }) });
          if (!state.favorites.some((x) => x.platform === r.favorite.platform && x.handle === r.favorite.handle)) {
            state.favorites.push(r.favorite);
          }
          added++;
        } catch (e) { toast(e.message, "err"); }
      }
      renderFavorites();
      if (added) toast(`Saved ${added} favorite page(s).`, "ok");
    };

    document.getElementById("btn-pick-logo").onclick = async () => {
      const r = await api("/api/dialogs/pick-logo", { method: "POST" });
      if (r.path) {
        state.logoPath = r.path;
        document.getElementById("logo-status").textContent = r.path.split(/[\\/]/).pop();
        toast("Logo selected!", "ok");
      }
    };
    document.getElementById("btn-clear-logo").onclick = () => {
      state.logoPath = "";
      document.getElementById("logo-status").textContent = "";
    };

    document.getElementById("btn-save-tpl").onclick = async () => {
      const name = prompt("Template name:", document.getElementById("inp-title").value || "Weekly Report");
      if (!name) return;
      await api("/api/templates", { method: "POST", body: JSON.stringify({ name, config: collectFormPayload() }) });
      toast("Template saved!", "ok");
      await refreshJobsAndTemplates();
    };

    document.getElementById("btn-start-job").onclick = async () => {
      try {
        const payload = collectFormPayload();
        const r = await api("/api/jobs/start", { method: "POST", body: JSON.stringify(payload) });
        state.activeJobId = r.job_id;
        pollJob(r.job_id);
      } catch (e) { toast(e.message, "err"); }
    };

    document.getElementById("btn-pause-job").onclick = async () => {
      if (!state.activeJobId) return;
      await api(`/api/jobs/${state.activeJobId}/${state.isPaused ? "resume" : "pause"}`, { method: "POST" });
    };
    document.getElementById("btn-cancel-job").onclick = async () => {
      if (!state.activeJobId) return;
      await api(`/api/jobs/${state.activeJobId}/cancel`, { method: "POST" });
    };

    document.getElementById("btn-ig-login").onclick = () => {
      const lbl = document.getElementById("inp-acct-label").value.trim() || "Instagram Work Account";
      runIgLogin(lbl);
    };

    document.getElementById("btn-browse-dir").onclick = async () => {
      const r = await api("/api/dialogs/pick-folder", {
        method: "POST",
        body: JSON.stringify({ initial_dir: document.getElementById("exp-dir").value }),
      });
      if (r.path) document.getElementById("exp-dir").value = r.path;
    };

    document.getElementById("btn-open-exp-dir").onclick = async () => {
      const p = document.getElementById("exp-dir").value;
      if (p) await api("/api/dialogs/open-path", { method: "POST", body: JSON.stringify({ path: p }) });
    };

    // Wire live match counter updates for all Preview customizer controls
    [
      "exp-from", "exp-to", "exp-hashtags", "exp-ht-mode", "exp-exc-hashtags",
      "exp-inc-kw", "exp-kw-mode", "exp-exc-kw", "exp-min-views", "exp-min-inter",
      "exp-ar-norm", "exp-pinned",
    ].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener(el.type === "checkbox" || el.tagName === "SELECT" ? "change" : "input", scheduleLiveCount);
    });

    document.getElementById("btn-exp-full-range").onclick = () => {
      if (!state.currentFacets) return;
      document.getElementById("exp-from").value = state.currentFacets.min_date || state.currentFacets.date_from || "";
      document.getElementById("exp-to").value = state.currentFacets.max_date || state.currentFacets.date_to || "";
      scheduleLiveCount();
    };

    document.getElementById("btn-reset-filters").onclick = () => {
      if (state.currentFacets) {
        document.getElementById("exp-from").value = state.currentFacets.min_date || state.currentFacets.date_from || "";
        document.getElementById("exp-to").value = state.currentFacets.max_date || state.currentFacets.date_to || "";
      }
      ["exp-hashtags", "exp-exc-hashtags", "exp-inc-kw", "exp-exc-kw"].forEach((id) => (document.getElementById(id).value = ""));
      document.getElementById("exp-ht-mode").value = "any";
      document.getElementById("exp-kw-mode").value = "any";
      document.getElementById("exp-min-views").value = "0";
      document.getElementById("exp-min-inter").value = "0";
      document.getElementById("exp-top-n").value = "10";
      document.getElementById("exp-ar-norm").checked = true;
      document.querySelectorAll(".exp-ct-chk, .exp-pg-chk").forEach((c) => (c.checked = true));
      document.querySelectorAll("#exp-hashtag-suggestions .chip, #exp-kw-suggestions .chip").forEach((c) => c.classList.remove("active"));
      scheduleLiveCount();
      if (state.currentPreviewJobId) loadPreview(state.currentPreviewJobId, getPreviewOverrides());
    };

    document.getElementById("btn-refresh-preview").onclick = () => {
      if (state.currentPreviewJobId) loadPreview(state.currentPreviewJobId, getPreviewOverrides());
    };
    document.getElementById("btn-apply-tweaks").onclick = () => {
      if (state.currentPreviewJobId) loadPreview(state.currentPreviewJobId, getPreviewOverrides());
    };

    document.getElementById("btn-export").onclick = async () => {
      if (!state.currentPreviewJobId) return toast(t("no_job_selected"), "err");
      const formats = Array.from(document.querySelectorAll(".fmt-chk:checked")).map((c) => c.value);
      if (!formats.length) return toast("Select at least one export format.", "err");
      const btn = document.getElementById("btn-export");
      btn.disabled = true;
      toast(`Exporting ${formats.map((f) => f.toUpperCase()).join(", ")}…`);
      try {
        const res = await api("/api/reports/export", {
          method: "POST",
          body: JSON.stringify({
            job_id: state.currentPreviewJobId,
            filename_template: document.getElementById("exp-filename").value.trim() || "{page}_{from}_to_{to}",
            output_dir: document.getElementById("exp-dir").value.trim(),
            formats,
            ...getPreviewOverrides(),
          }),
        });
        const box = document.getElementById("export-results");
        box.innerHTML = "";
        for (const f of res.files || []) {
          const row = document.createElement("div");
          row.className = "exp-row" + (f.ok ? "" : " fail");
          const sz = f.size ? ` (${(f.size / 1024).toFixed(0)} KB)` : "";
          row.innerHTML = `<span><strong>${f.format.toUpperCase()}</strong> ${f.ok ? "✓" + sz : "✗ " + f.error}</span>`;
          if (f.ok) {
            const ob = document.createElement("button");
            ob.className = "btn btn-ghost btn-sm";
            ob.textContent = "Open";
            ob.onclick = () => api("/api/dialogs/open-path", { method: "POST", body: JSON.stringify({ path: f.path }) });
            row.appendChild(ob);
          }
          box.appendChild(row);
        }
        toast(res.ok ? "Export complete!" : "Export failed.", res.ok ? "ok" : "err");
      } catch (e) {
        toast(e.message, "err");
      } finally {
        btn.disabled = false;
      }
    };

    document.getElementById("btn-clear-cache").onclick = async () => {
      const r = await api("/api/cache/clear-thumbs", { method: "POST" });
      toast(`Cleared ${(r.freed_bytes / (1024 * 1024)).toFixed(1)} MB of cached thumbnails.`, "ok");
    };
  }

  init().catch((e) => toast(`Startup error: ${e.message}`, "err"));
})();
