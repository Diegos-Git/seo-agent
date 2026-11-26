/* SEO Studio front end. Vanilla JS, talks to the local seo_studio.py server. */
(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const store = {
    get(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
  };

  const STATUS_LABEL = { draft: "Draft", review: "Needs review", changes_requested: "Changes requested", approved: "Approved", published: "Published" };
  const FILTERS = [["all", "All"], ["review", "Needs review"], ["changes_requested", "Changes requested"], ["approved", "Approved"], ["published", "Published"], ["draft", "Drafts"]];
  const TARGETS = [["site", "Your site"], ["devto", "dev.to"], ["hashnode", "Hashnode"]];
  const FIELDS = ["title", "description", "keyword", "secondary_keywords", "slug", "canonical_url", "cover_image", "cover_alt", "tags", "author", "date"];
  const LIST_FIELDS = new Set(["secondary_keywords", "tags"]);

  const S = { app: null, articles: [], current: null, live: null, dirty: false, filter: "all", query: "", mode: "write", audit: null, auditDirty: false, auditFilter: "open" };

  // ------------------------------------------------------------------ api
  async function api(method, path, data) {
    const res = await fetch(path, {
      method,
      headers: { "Content-Type": "application/json", "X-SEO-Studio": "1" },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(json.error || `Request failed (${res.status})`);
    return json;
  }

  let toastTimer;
  function toast(msg, isError) {
    const t = $("#toast");
    t.textContent = msg;
    t.className = "toast show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = "toast"), isError ? 6000 : 2600);
  }
  const fail = (e) => toast(e.message || String(e), true);

  // ------------------------------------------------------------------ views
  function showView(name) {
    $$(".tab").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    $$(".view").forEach((v) => (v.hidden = v.id !== `view-${name}`));
    if (name === "audit") loadAudit();
    if (name === "settings") fillSettings();
    if (name === "share") loadShare();
    store.set("seo.view", name);
    history.replaceState(null, "", "#" + name);
  }

  // ------------------------------------------------------------------ article list
  async function loadArticles() {
    S.articles = await api("GET", "/api/articles");
    renderList();
    const n = S.articles.filter((a) => a.status === "review" || a.approval.stale).length;
    $("#review-count").hidden = !n;
    $("#review-count").textContent = n;
  }

  function effStatus(a) { return a.approval && a.approval.stale ? "stale" : a.status; }
  function scoreClass(n) { return n >= 80 ? "lv-pass" : n >= 55 ? "lv-warn" : "lv-fail"; }

  function renderList() {
    $("#filters").innerHTML = FILTERS.map(([k, l]) => {
      const n = k === "all" ? S.articles.length : S.articles.filter((a) => a.status === k).length;
      return `<button class="chip ${S.filter === k ? "active" : ""}" data-filter="${k}">${l}${n ? ` · ${n}` : ""}</button>`;
    }).join("");
    const q = S.query.toLowerCase();
    const items = S.articles.filter((a) => (S.filter === "all" || a.status === S.filter) && (!q || (a.title + " " + a.keyword + " " + a.id).toLowerCase().includes(q)));
    $("#article-list").innerHTML = items.map((a) => {
      const st = effStatus(a);
      const label = st === "stale" ? "Edited after approval" : STATUS_LABEL[a.status];
      return `<li class="article-item ${S.current && S.current.id === a.id ? "active" : ""}" data-id="${esc(a.id)}" tabindex="0">
        <span class="t">${esc(a.title || a.id)}</span>
        <span class="mini-score ${scoreClass(a.score)}" title="SEO score">${a.score}</span>
        <span class="m"><span class="status-pill s-${st}">${label}</span><span>${a.words} words</span>${a.keyword ? `<span class="kw" title="${esc(a.keyword)}">· ${esc(a.keyword)}</span>` : ""}</span>
      </li>`;
    }).join("");
    $("#empty-list").hidden = S.articles.length > 0;
  }

  // ------------------------------------------------------------------ editor
  async function openArticle(id) {
    if (S.dirty && !confirm("You have unsaved changes. Discard them?")) return;
    try {
      const a = await api("GET", `/api/articles/${encodeURIComponent(id)}`);
      setCurrent(a);
      store.set("seo.article", id);
    } catch (e) { fail(e); }
  }

  function setCurrent(a) {
    S.current = a;
    S.live = { checks: a.checks, canonical: a.canonical };
    S.dirty = false;
    $("#editor-placeholder").hidden = true;
    $("#editor").hidden = false;
    $("#seo-pane").hidden = false;
    const m = a.meta;
    for (const f of FIELDS) {
      const el = $(`#f-${f}`);
      if (!el) continue;
      el.value = LIST_FIELDS.has(f) ? (m[f] || []).join(", ") : m[f] ?? "";
    }
    $("#f-title-big").value = m.title || "";
    $("#body").value = a.body;
    $("#f-canonical_url").placeholder = a.canonical;
    const sel = $("#ed-status-select");
    const locked = m.status === "approved" || m.status === "published";
    sel.hidden = locked;
    sel.innerHTML = `<option value="draft">Draft</option><option value="review">Ready for review</option>` +
      (m.status === "changes_requested" ? `<option value="changes_requested">Changes requested</option>` : "");
    if (!locked) sel.value = m.status;
    renderEditorChrome();
    renderSeo();
    renderList();
    setSaveState();
  }

  function collectMeta() {
    const meta = { ...S.current.meta };
    for (const f of FIELDS) {
      const el = $(`#f-${f}`);
      if (!el) continue;
      const v = el.value.trim();
      meta[f] = LIST_FIELDS.has(f) ? v.split(",").map((s) => s.trim()).filter(Boolean) : v;
    }
    const sel = $("#ed-status-select");
    if (!sel.hidden) meta.status = sel.value;
    return meta;
  }

  function setSaveState(text) {
    const el = $("#save-state");
    el.className = "save-state" + (S.dirty ? " dirty" : "");
    el.textContent = text || (S.dirty ? "Unsaved changes" : "Saved");
    $("#save-btn").classList.toggle("primary", S.dirty);
  }

  function renderEditorChrome() {
    const a = S.current, m = a.meta;
    const st = a.approval.stale ? "stale" : m.status;
    const pill = $("#ed-status");
    pill.className = `status-pill s-${st}`;
    pill.textContent = st === "stale" ? "Edited after approval" : STATUS_LABEL[m.status];
    const banners = [];
    if (a.approval.stale) banners.push(`<div class="editor-banner fail"><strong>This article or its publish settings changed after it was approved.</strong>Publishing is blocked until someone reviews and approves it again.</div>`);
    if (m.status === "changes_requested" && m.review_notes) banners.push(`<div class="editor-banner warn"><strong>Changes requested</strong><p>${esc(m.review_notes)}</p></div>`);
    if ((m.status === "approved" || m.status === "published") && a.approval.valid) banners.push(`<div class="editor-banner pass"><strong>Approved by ${esc(m.approved_by)}</strong>Editing anything readers see will send it back for review.</div>`);
    $("#editor-banners").innerHTML = banners.join("");
  }

  function setMode(mode) {
    S.mode = mode;
    $$(".seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
    $("#body").hidden = mode !== "write";
    $("#preview").hidden = mode !== "preview";
    if (mode === "preview") {
      const t = $("#f-title-big").value;
      $("#preview").innerHTML = `<h1>${esc(t)}</h1>` + (window.renderMarkdown($("#body").value));
    }
  }

  let checkTimer;
  function onEdit(e) {
    if (e && e.target.id === "f-title-big") $("#f-title").value = e.target.value;
    if (e && e.target.id === "f-title") $("#f-title-big").value = e.target.value;
    S.dirty = true;
    setSaveState();
    renderSeoPreviews();
    clearTimeout(checkTimer);
    checkTimer = setTimeout(liveCheck, 350);
  }

  async function liveCheck() {
    if (!S.current) return;
    try {
      S.live = await api("POST", "/api/check", { meta: collectMeta(), body: $("#body").value });
      renderSeo();
    } catch (e) { /* ignore transient */ }
  }

  async function save() {
    if (!S.current) return;
    const meta = collectMeta();
    const newSlug = meta.slug;
    if (newSlug && newSlug !== S.current.id) meta.slug = newSlug; // slug change keeps the file name; URL uses slug
    try {
      const wasApproved = S.current.approval.valid;
      const a = await api("POST", `/api/articles/${encodeURIComponent(S.current.id)}/save`, { meta, body: $("#body").value });
      setCurrent(a);
      await loadArticles();
      toast(wasApproved && !a.approval.approved ? "Saved. The article needs approval again." : "Saved");
    } catch (e) { fail(e); }
  }

  // ------------------------------------------------------------------ SEO pane
  function renderSeo() {
    const c = S.live.checks;
    const score = c.score;
    $("#score-num").textContent = score;
    const fg = $("#ring-fg");
    fg.style.strokeDasharray = `${score} 100`;
    fg.style.stroke = score >= 80 ? "var(--pass)" : score >= 55 ? "var(--warn)" : "var(--fail)";
    $("#score-label").textContent = score >= 80 ? "Strong SEO" : score >= 55 ? "Needs some work" : "Needs work";
    const n = (lv) => c.checks.filter((x) => x.level === lv).length;
    $("#tally").innerHTML = `<span class="lv-pass">${n("pass")} passed</span><span class="lv-warn">${n("warn")} to improve</span>${n("fail") ? `<span class="lv-fail">${n("fail")} blocking</span>` : ""}`;
    const st = c.stats;
    $("#stats").textContent = `${st.words} words · ${st.reading_minutes} min read · ${st.internal_links} internal / ${st.external_links} external links`;

    const groups = {};
    c.checks.forEach((x) => (groups[x.group] = groups[x.group] || []).push(x));
    const order = { fail: 0, warn: 1, info: 2, pass: 3 };
    const icon = { pass: "✓", warn: "!", fail: "✕", info: "i" };
    $("#checks").innerHTML = Object.entries(groups).map(([g, list]) => `<div class="check-group"><h4>${esc(g)}</h4>${
      list.sort((a, b) => order[a.level] - order[b.level]).map((x) => `<div class="check"><span class="dot lv-${x.level === "info" ? "warn" : x.level}">${icon[x.level]}</span><span>${esc(x.label)}${x.detail ? `<span class="detail">${esc(x.detail)}</span>` : ""}</span></div>`).join("")
    }</div>`).join("");
    renderSeoPreviews();
    renderReview();
  }

  function renderSeoPreviews() {
    if (!S.current) return;
    const m = collectMeta();
    const canonical = m.canonical_url || (S.live && S.live.canonical) || S.current.canonical;
    let host = "", path = [];
    try { const u = new URL(canonical); host = u.host; path = u.pathname.split("/").filter(Boolean); } catch { host = canonical; }
    const name = (S.app.config.product && S.app.config.product.name) || host;
    $("#serp-name").textContent = name;
    $("#serp-url").textContent = `https://${host}${path.length ? " › " + path.join(" › ") : ""}`;
    const trunc = (s, n) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);
    $("#serp-title").innerHTML = m.title ? esc(trunc(m.title, 60)) : `<span class="placeholder-text">Add an SEO title</span>`;
    $("#serp-desc").innerHTML = m.description ? esc(trunc(m.description, 158)) : `<span class="placeholder-text">Add a meta description. Otherwise Google picks text from the page.</span>`;

    $("#social-domain").textContent = host;
    $("#social-title").textContent = m.title || "Untitled";
    $("#social-desc").textContent = m.description || "";
    const img = $("#social-img");
    img.style.backgroundImage = /^https?:\/\//.test(m.cover_image) ? `url("${m.cover_image.replace(/"/g, "%22")}")` : "";
    img.classList.toggle("has", /^https?:\/\//.test(m.cover_image));

    $$(".counter").forEach((el) => {
      const src = $(`#${el.dataset.for}`);
      const max = +el.dataset.max;
      const len = el.hasAttribute("data-list") ? src.value.split(",").map((s) => s.trim()).filter(Boolean).length : src.value.length;
      el.textContent = `${len} / ${max}`;
      el.className = "counter " + (len > max ? "over" : len > 0 ? "ok" : "");
    });

    const schema = {
      "@context": "https://schema.org",
      "@type": "BlogPosting",
      headline: m.title,
      description: m.description,
      ...(m.cover_image ? { image: m.cover_image } : {}),
      ...(m.author ? { author: { "@type": "Person", name: m.author } } : {}),
      ...(m.date ? { datePublished: m.date } : {}),
      dateModified: (S.current.meta.updated_at || m.date || "").slice(0, 10),
      mainEntityOfPage: { "@type": "WebPage", "@id": canonical },
      keywords: [m.keyword, ...(m.secondary_keywords || [])].filter(Boolean).join(", "),
    };
    $("#schema").textContent = `<script type="application/ld+json">\n${JSON.stringify(schema, null, 2)}\n</script>`;
  }

  // ------------------------------------------------------------------ review & publish
  function renderReview() {
    const a = S.current, m = a.meta, card = $("#review-card");
    const approvedOk = (m.status === "approved" || m.status === "published") && a.approval.valid;
    card.className = "card review-card " + (approvedOk ? "is-approved" : "is-pending");
    if (approvedOk) {
      const cfg = S.app.config, env = S.app.env, pub = m.published || {};
      const enabled = { site: true, devto: cfg.devto.enabled, hashnode: cfg.hashnode.enabled };
      const rows = TARGETS.filter(([k]) => enabled[k]).map(([k, label]) => {
        const done = pub[k];
        let note = "";
        if (k === "devto" && !env.DEVTO_API_KEY) note = "DEVTO_API_KEY not set";
        if (k === "hashnode" && !env.HASHNODE_TOKEN) note = "HASHNODE_TOKEN not set";
        if (k === "site" && !cfg.site.output_dir) note = "Set output folder in Settings";
        return `<div class="publish-row">
          <div><strong>${label}</strong><br>${done ? `<a href="${esc(done.url || "#")}" target="_blank" rel="noopener">${esc(done.url || done.path || "Published")}</a>` : `<span class="muted small">${note || "Not published yet"}</span>`}</div>
          <button class="link-btn" data-dry="${k}">Preview</button>
          <button class="btn ${done ? "" : "primary"}" data-publish="${k}" ${note || (k === "hashnode" && done) ? "disabled" : ""}>${done ? (k === "hashnode" ? "Posted" : "Update") : "Publish"}</button>
        </div>`;
      }).join("");
      card.innerHTML = `<h3>Publish <span class="status-pill s-approved">Approved</span></h3>
        <p class="muted small">Approved by <strong>${esc(m.approved_by)}</strong> on ${esc((m.approved_at || "").slice(0, 10))}. Cross-posts point back to your site with a canonical URL, so your site keeps the SEO credit.</p>
        ${rows}
        <div class="review-actions">
          <button class="btn block" id="copy-manual">Copy for manual posting (Medium, LinkedIn, Substack)</button>
          <details><summary>Revoke approval</summary>
            <textarea id="revoke-notes" rows="2" placeholder="What needs to change?"></textarea>
            <button class="btn danger block" id="revoke-btn" style="margin-top:6px">Send back for changes</button>
          </details>
        </div>`;
      return;
    }
    const fails = S.live.checks.checks.filter((c) => c.level === "fail");
    const saved = store.get("seo.reviewer", S.app.config.default_author || "");
    card.innerHTML = `<h3>Review & approve</h3>
      <p class="muted small">Nothing is published until a person approves it here. Tick every item once you have checked it.</p>
      <div class="checklist">${S.app.checklist.map((c) => `<label><input type="checkbox" data-check="${c.key}"> ${esc(c.label)}</label>`).join("")}</div>
      <label class="field" style="margin-top:8px"><span>Your name</span><input id="reviewer" value="${esc(saved)}"></label>
      ${fails.length ? `<ul class="blockers">${fails.map((f) => `<li>${esc(f.label)}</li>`).join("")}</ul>` : ""}
      ${S.dirty ? `<p class="small" style="color:var(--warn)">Save your changes before approving.</p>` : ""}
      <div class="review-actions">
        <button class="btn success block" id="approve-btn" disabled>Approve for publishing</button>
        <details ${m.status === "changes_requested" ? "" : ""}><summary>Request changes from the agent</summary>
          <textarea id="change-notes" rows="3" placeholder="e.g. The pricing section is wrong; we don't offer a free tier.">${esc(m.review_notes || "")}</textarea>
          <button class="btn block" id="changes-btn" style="margin-top:6px">Request changes</button>
          <p class="muted small">Then tell Claude: “address the review notes on ${esc(a.id)}”.</p>
        </details>
      </div>`;
    updateApproveBtn();
  }

  function updateApproveBtn() {
    const btn = $("#approve-btn");
    if (!btn) return;
    const allChecked = $$("[data-check]").every((c) => c.checked);
    const fails = S.live.checks.checks.some((c) => c.level === "fail");
    btn.disabled = !allChecked || fails || S.dirty || !$("#reviewer").value.trim();
  }

  async function doApprove() {
    const checklist = {};
    $$("[data-check]").forEach((c) => (checklist[c.dataset.check] = c.checked));
    const reviewer = $("#reviewer").value.trim();
    store.set("seo.reviewer", reviewer);
    try {
      setCurrent(await api("POST", `/api/articles/${encodeURIComponent(S.current.id)}/approve`, { reviewer, checklist }));
      await loadArticles();
      toast("Approved. Ready to publish.");
    } catch (e) { fail(e); }
  }

  async function doRequestChanges(notes) {
    if (!notes.trim()) return toast("Write what needs to change first", true);
    try {
      setCurrent(await api("POST", `/api/articles/${encodeURIComponent(S.current.id)}/request-changes`, { notes }));
      await loadArticles();
      toast("Sent back for changes");
    } catch (e) { fail(e); }
  }

  async function doPublish(target, dry) {
    const label = TARGETS.find((t) => t[0] === target)[1];
    if (!dry && !confirm(`Publish "${S.current.meta.title}" to ${label}? This posts it publicly.`)) return;
    try {
      const res = await api("POST", `/api/articles/${encodeURIComponent(S.current.id)}/publish`, { target, dry_run: dry });
      if (dry) {
        $("#payload-title").textContent = `What will be sent to ${label}`;
        $("#payload-body").textContent = JSON.stringify(res.payload, null, 2);
        $("#payload-dialog").showModal();
        return;
      }
      toast(`Published to ${label}`);
      await openArticleForce(S.current.id);
      await loadArticles();
    } catch (e) { fail(e); }
  }

  async function openArticleForce(id) { S.dirty = false; await openArticle(id); }

  async function copyManual() {
    const m = S.current.meta;
    const canonical = m.canonical_url || S.current.canonical;
    const text = `# ${m.title}\n\n${$("#body").value.trim()}\n\n---\n*Originally published at [${canonical}](${canonical}).*\n`;
    try { await navigator.clipboard.writeText(text); toast("Copied with a link back to the original"); }
    catch { fail(new Error("Clipboard unavailable")); }
  }

  // ------------------------------------------------------------------ audit
  async function loadAudit() {
    try { S.audit = await api("GET", "/api/audit"); S.auditDirty = false; renderAudit(); } catch (e) { fail(e); }
  }

  function renderAudit() {
    const f = S.audit.findings || [];
    const open = f.filter((x) => (x.status || "open") === "open");
    $("#audit-count").hidden = !open.length;
    $("#audit-count").textContent = open.length;
    $("#audit-meta").textContent = S.audit.generated_at ? `Last run ${S.audit.generated_at.slice(0, 16).replace("T", " ")} · ${S.audit.site || ""}` : "";
    $("#audit-empty").hidden = f.length > 0;
    $("#audit-summary").hidden = !f.length;
    $("#audit-filters").hidden = !f.length;
    $("#audit-save").disabled = !S.auditDirty;
    $("#audit-summary").innerHTML = [
      [open.length, "Open"], [open.filter((x) => x.severity === "high").length, "High priority open"],
      [f.filter((x) => x.status === "fixed").length, "Fixed"], [f.filter((x) => x.status === "ignored").length, "Ignored"],
    ].map(([n, l]) => `<div class="stat-tile"><div class="n">${n}</div><div class="l">${l}</div></div>`).join("");
    const fl = [["open", "Open"], ["all", "All"], ["high", "High"], ["fixed", "Fixed"], ["ignored", "Ignored"]];
    $("#audit-filters").innerHTML = fl.map(([k, l]) => `<button class="chip ${S.auditFilter === k ? "active" : ""}" data-afilter="${k}">${l}</button>`).join("");
    const sevOrder = { high: 0, medium: 1, low: 2 };
    const shown = f.map((x, i) => ({ ...x, _i: i })).filter((x) => {
      const st = x.status || "open";
      if (S.auditFilter === "all") return true;
      if (S.auditFilter === "high") return x.severity === "high" && st === "open";
      return st === S.auditFilter;
    }).sort((a, b) => (sevOrder[a.severity] ?? 3) - (sevOrder[b.severity] ?? 3));
    $("#audit-list").innerHTML = shown.map((x) => `<div class="finding ${x.status && x.status !== "open" ? "done" : ""}">
      <div>
        <h3><span class="sev sev-${esc(x.severity || "low")}">${esc(x.severity || "low")}</span>${esc(x.title)}</h3>
        <div class="meta">${esc(x.category || "")}${x.location ? ` · <code>${esc(x.location)}</code>` : ""}${x.auto_fixable ? " · Claude can fix this" : ""}</div>
        ${x.detail ? `<p>${esc(x.detail)}</p>` : ""}
        ${x.recommendation ? `<div class="rec"><strong>Fix:</strong> ${esc(x.recommendation)}</div>` : ""}
      </div>
      <div class="side">
        <select data-fi="${x._i}" data-k="status" aria-label="Status">
          ${["open", "fixed", "ignored"].map((s) => `<option value="${s}" ${(x.status || "open") === s ? "selected" : ""}>${s[0].toUpperCase() + s.slice(1)}</option>`).join("")}
        </select>
        <select data-fi="${x._i}" data-k="severity" aria-label="Severity">
          ${["high", "medium", "low"].map((s) => `<option value="${s}" ${x.severity === s ? "selected" : ""}>${s[0].toUpperCase() + s.slice(1)} priority</option>`).join("")}
        </select>
        <textarea data-fi="${x._i}" data-k="notes" rows="2" placeholder="Notes">${esc(x.notes || "")}</textarea>
      </div>
    </div>`).join("") || (f.length ? `<p class="muted">Nothing here.</p>` : "");
  }

  // ------------------------------------------------------------------ settings
  const getPath = (o, p) => p.split(".").reduce((a, k) => (a == null ? a : a[k]), o);
  const setPath = (o, p, v) => { const ks = p.split("."); const last = ks.pop(); ks.reduce((a, k) => (a[k] = a[k] || {}), o)[last] = v; };

  function fillSettings() {
    const cfg = S.app.config;
    $$("#settings-form [name]").forEach((el) => {
      const v = getPath(cfg, el.name);
      if (el.type === "checkbox") el.checked = !!v;
      else if (Array.isArray(v)) el.value = v.join("\n");
      else el.value = v ?? "";
    });
    const k = (on) => `<span class="key-state ${on ? "lv-pass" : "lv-warn"}">${on ? "key found" : "no key"}</span>`;
    $("#key-devto").outerHTML = `<span id="key-devto">${k(S.app.env.DEVTO_API_KEY)}</span>`;
    $("#key-hashnode").outerHTML = `<span id="key-hashnode">${k(S.app.env.HASHNODE_TOKEN)}</span>`;
  }

  async function saveSettings(e) {
    e.preventDefault();
    const cfg = JSON.parse(JSON.stringify(S.app.config));
    $$("#settings-form [name]").forEach((el) => {
      let v = el.type === "checkbox" ? el.checked : el.value.trim();
      if (el.name === "product.sources") v = el.value.split("\n").map((s) => s.trim()).filter(Boolean);
      setPath(cfg, el.name, v);
    });
    try {
      S.app.config = await api("POST", "/api/config", cfg);
      S.app.has_config = true;
      $("#setup-banner").hidden = true;
      toast("Settings saved");
      await loadArticles();
    } catch (err) { fail(err); }
  }


  // ------------------------------------------------------------------ share plugin
  let shareVis = "public";
  async function loadShare() {
    try { S.share = await api("GET", "/api/share"); renderShare(); } catch (e) { fail(e); }
  }

  function copyLine(text) {
    return `<div class="copy-line"><span>${esc(text)}</span><button class="link-btn" data-copy="${esc(text)}">Copy</button></div>`;
  }

  function renderShare() {
    const st = S.share;
    $("#share-dot").hidden = st.configured;
    const f = $("#share-form");
    if (!f.dataset.touched) { f.elements.namedItem("name").value = st.name; f.github_user.value = st.github_user; f.repo.value = st.repo; }
    $("#step-details").classList.toggle("done", st.configured);

    const pub = $("#share-publish"), step2 = $("#step-publish");
    step2.classList.toggle("locked", !st.configured);
    step2.classList.toggle("done", !!st.remote);
    const folderBtn = `<button class="btn" data-share="open-folder">Show plugin folder</button>`;
    if (!st.configured) {
      pub.innerHTML = `<p class="muted small">Save your details first.</p>`;
    } else if (st.remote) {
      pub.innerHTML = `<p class="small"><span class="ok-text">✓ On GitHub</span> · <a href="${esc(st.repo_url)}" target="_blank" rel="noopener">${esc(st.repo_url)}</a></p>
        <div class="inline-actions">
          ${st.gh && st.gh_login ? `<button class="btn ${st.unpushed ? "primary" : ""}" data-share="publish">${st.unpushed ? "Upload latest changes" : "Upload again"}</button>` : `<span class="muted small">Upload new changes with GitHub Desktop: open it and click <strong>Push origin</strong>.</span>`}
          <a class="btn" href="${esc(st.repo_url)}" target="_blank" rel="noopener">Open on GitHub</a>
        </div>`;
    } else if (st.gh && st.gh_login) {
      pub.innerHTML = `<p class="muted small"><span class="signed-in">Signed in to GitHub as <strong>${esc(st.gh_login)}</strong></span></p>
        ${st.gh_login.toLowerCase() !== st.github_user.toLowerCase() ? `<p class="small err-text">Your GitHub sign-in (${esc(st.gh_login)}) doesn't match the username above (${esc(st.github_user)}). Change the username in step 1 to match.</p>` : ""}
        <div class="field"><span class="small muted" style="display:block;margin-bottom:6px">Who can see it?</span>
          <div class="seg"><button class="seg-btn ${shareVis === "public" ? "active" : ""}" data-vis="public">Public (anyone can install)</button><button class="seg-btn ${shareVis === "private" ? "active" : ""}" data-vis="private">Private (only you)</button></div>
        </div>
        <div class="inline-actions"><button class="btn primary" data-share="publish">Publish to GitHub</button><span class="muted small">Creates <strong>${esc(st.github_user)}/${esc(st.repo)}</strong> and uploads the plugin.</span></div>`;
    } else if (st.gh) {
      pub.innerHTML = `<p class="small">Sign in to GitHub once. A window opens: press <strong>Enter</strong>, then approve in your browser.</p>
        <div class="inline-actions"><button class="btn primary" data-share="sign-in">Sign in to GitHub</button><button class="btn" data-share="refresh">I've signed in, check again</button></div>`;
    } else {
      pub.innerHTML = `<p class="small">Use the free <strong>GitHub Desktop</strong> app:</p>
        <ol class="howto small">
          <li><a href="https://desktop.github.com/" target="_blank" rel="noopener">Download GitHub Desktop</a>, open it, and sign in as <strong>${esc(st.github_user)}</strong>.</li>
          <li>Choose <strong>File → Add Local Repository…</strong>, then pick the plugin folder. ${folderBtn}</li>
          <li>Click <strong>Publish repository</strong>. Name it <strong>${esc(st.repo)}</strong>, and untick <em>Keep this code private</em> if you want anyone to be able to install it.</li>
        </ol>
        <div class="inline-actions"><button class="btn" data-share="refresh">I've published it, check again</button></div>`;
    }

    const inst = $("#share-install"), step3 = $("#step-install");
    step3.classList.toggle("locked", !st.remote);
    inst.innerHTML = st.configured
      ? `<p class="muted small">${st.remote ? "Send these two lines to anyone using Claude Code. They paste them into Claude, one at a time." : "Once it's on GitHub, people install it with these two lines in Claude Code:"}</p>
         ${st.install.map(copyLine).join("")}
         ${st.remote ? `<p class="muted small">Or just share the link: <a href="${esc(st.repo_url)}" target="_blank" rel="noopener">${esc(st.repo_url)}</a></p>` : ""}`
      : `<p class="muted small">Save your details first.</p>`;
  }

  async function shareAction(action) {
    try {
      if (action === "publish") {
        const what = S.share.remote ? "Upload the latest changes to GitHub?" : `Create ${shareVis === "private" ? "a private" : "a public"} GitHub repository ${S.share.github_user}/${S.share.repo} and upload the plugin?`;
        if (!confirm(what)) return;
        const btn = $('[data-share="publish"]');
        if (btn) { btn.disabled = true; btn.textContent = "Uploading…"; }
        S.share = await api("POST", "/api/share/publish", { visibility: shareVis });
        toast("Published to GitHub");
      } else if (action === "sign-in") {
        await api("POST", "/api/share/sign-in", {});
        toast("Finish signing in, then click “check again”");
        return;
      } else if (action === "open-folder") {
        await api("POST", "/api/share/open-folder", {});
        return;
      } else {
        S.share = await api("GET", "/api/share");
      }
      renderShare();
    } catch (e) { fail(e); loadShare(); }
  }

  // ------------------------------------------------------------------ wiring
  function slugify(s) { return s.toLowerCase().normalize("NFKD").replace(/[^\w\s-]/g, "").trim().replace(/[\s_]+/g, "-").replace(/-+/g, "-").slice(0, 70).replace(/-$/, ""); }

  function wire() {
    $$(".tab").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
    document.addEventListener("click", (e) => {
      const g = e.target.closest("[data-goto]");
      if (g) { e.preventDefault(); showView(g.dataset.goto); }
      const f = e.target.closest("[data-filter]");
      if (f) { S.filter = f.dataset.filter; renderList(); }
      const it = e.target.closest(".article-item");
      if (it) openArticle(it.dataset.id);
      const seg = e.target.closest(".seg-btn");
      if (seg) setMode(seg.dataset.mode);
      const pub = e.target.closest("[data-publish]");
      if (pub) doPublish(pub.dataset.publish, false);
      const dry = e.target.closest("[data-dry]");
      if (dry) doPublish(dry.dataset.dry, true);
      if (e.target.id === "approve-btn") doApprove();
      if (e.target.id === "changes-btn") doRequestChanges($("#change-notes").value);
      if (e.target.id === "revoke-btn") doRequestChanges($("#revoke-notes").value);
      if (e.target.id === "copy-manual") copyManual();
      const sh = e.target.closest("[data-share]");
      if (sh) shareAction(sh.dataset.share);
      const vis = e.target.closest("[data-vis]");
      if (vis) { e.preventDefault(); shareVis = vis.dataset.vis; renderShare(); }
      const cp = e.target.closest("[data-copy]");
      if (cp) navigator.clipboard.writeText(cp.dataset.copy).then(() => toast("Copied"), () => fail(new Error("Clipboard unavailable")));
      const af = e.target.closest("[data-afilter]");
      if (af) { S.auditFilter = af.dataset.afilter; renderAudit(); }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.classList.contains("article-item")) openArticle(e.target.dataset.id);
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); if (!$("#view-articles").hidden) save(); }
    });
    document.addEventListener("change", (e) => {
      if (e.target.matches("[data-check]")) updateApproveBtn();
      if (e.target.matches("[data-fi]")) {
        S.audit.findings[+e.target.dataset.fi][e.target.dataset.k] = e.target.value;
        S.auditDirty = true;
        renderAudit();
      }
      if (e.target.id === "ed-status-select") onEdit();
    });
    document.addEventListener("input", (e) => {
      if (e.target.id === "reviewer") updateApproveBtn();
      if (e.target.matches("textarea[data-fi]")) { S.audit.findings[+e.target.dataset.fi].notes = e.target.value; S.auditDirty = true; $("#audit-save").disabled = false; }
    });
    ["f-title-big", "body", ...FIELDS.map((f) => `f-${f}`)].forEach((id) => $(`#${id}`).addEventListener("input", onEdit));
    $("#body").addEventListener("keydown", (e) => {
      if (e.key === "Tab") { e.preventDefault(); const t = e.target, s = t.selectionStart; t.setRangeText("  ", s, t.selectionEnd, "end"); onEdit(); }
    });
    $("#save-btn").addEventListener("click", save);
    $("#search").addEventListener("input", (e) => { S.query = e.target.value; renderList(); });
    $("#copy-schema").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText($("#schema").textContent); toast("Schema copied"); } catch { fail(new Error("Clipboard unavailable")); }
    });
    $("#audit-save").addEventListener("click", async () => {
      try { S.audit = await api("POST", "/api/audit", S.audit); S.auditDirty = false; renderAudit(); toast("Audit saved"); } catch (e) { fail(e); }
    });
    $("#settings-form").addEventListener("submit", saveSettings);
    const sf = $("#share-form");
    sf.addEventListener("input", () => { sf.dataset.touched = "1"; $("#share-saved").textContent = ""; });
    sf.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = sf.querySelector("button[type=submit]");
      btn.disabled = true;
      try {
        S.share = await api("POST", "/api/share/identity", { name: sf.elements.namedItem("name").value, github_user: sf.github_user.value, repo: sf.repo.value });
        delete sf.dataset.touched;
        $("#share-saved").innerHTML = `<span class="ok-text">✓ Saved. Your name is now on the plugin.</span>`;
        renderShare();
      } catch (err) { fail(err); } finally { btn.disabled = false; }
    });

    const dlg = $("#new-dialog"), nf = $("#new-form");
    $("#new-article").addEventListener("click", () => { nf.reset(); dlg.showModal(); });
    nf.title.addEventListener("input", () => { if (!nf.slug.dataset.touched) nf.slug.value = slugify(nf.title.value); });
    nf.slug.addEventListener("input", () => (nf.slug.dataset.touched = "1"));
    dlg.addEventListener("close", async () => {
      if (dlg.returnValue !== "ok") return;
      try {
        const a = await api("POST", "/api/articles", { slug: nf.slug.value.trim(), title: nf.title.value.trim(), keyword: nf.keyword.value.trim() });
        await loadArticles();
        S.dirty = false;
        setCurrent(a);
      } catch (e) { fail(e); }
    });
    window.addEventListener("beforeunload", (e) => { if (S.dirty || S.auditDirty) { e.preventDefault(); e.returnValue = ""; } });
    window.addEventListener("focus", async () => {
      // Pick up changes the agent made on disk while you were away.
      await loadArticles().catch(() => {});
      if (S.current && !S.dirty) {
        const fresh = S.articles.find((a) => a.id === S.current.id);
        if (fresh && fresh.mtime !== S.current.mtime) { await openArticle(S.current.id); toast("Reloaded with the latest changes from disk"); }
      }
    });
  }

  async function init() {
    wire();
    try {
      S.app = await api("GET", "/api/state");
      $("#project").textContent = S.app.root;
      $("#project").title = S.app.root;
      $("#setup-banner").hidden = S.app.has_config;
      await loadArticles();
      api("GET", "/api/audit").then((a) => { S.audit = a; renderAudit(); }).catch(() => {});
      api("GET", "/api/share").then((st) => { S.share = st; $("#share-dot").hidden = st.configured; }).catch(() => {});
      const last = store.get("seo.article");
      const pick = S.articles.find((a) => a.id === last) || S.articles.find((a) => a.status === "review") || S.articles[0];
      if (pick) await openArticle(pick.id);
      const view = ["articles", "audit", "settings", "share"].includes(location.hash.slice(1)) ? location.hash.slice(1) : store.get("seo.view", "articles");
      if (view !== "articles") showView(view);
    } catch (e) { fail(e); }
  }
  init();
})();
