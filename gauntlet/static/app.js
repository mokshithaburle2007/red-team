/* Gauntlet front end. All dynamic text is set via textContent (XSS-safe). */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  function h(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "class") e.className = attrs[k];
      else if (k === "text") e.textContent = attrs[k];
      else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c != null) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function clear(e) { while (e.firstChild) e.removeChild(e.firstChild); }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  var cfg = { live_available: false, max_attempts: 40, model: "" };
  var state = { runId: null, polling: false, profiles: [], selected: [], lib: null, libCat: "all" };

  function api(path, opts) {
    opts = opts || {};
    var init = { method: opts.method || "GET", headers: {} };
    if (opts.body) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(opts.body); }
    return fetch(path, init).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) { var e = new Error(j.error || ("HTTP " + r.status)); e.status = r.status; throw e; }
        return j;
      });
    });
  }

  function toast(msg) {
    var t = $("#toast"); t.textContent = msg; t.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(function () { t.hidden = true; }, 3500);
  }

  /* ---------- theme ---------- */
  function applyTheme(t) { document.documentElement.setAttribute("data-theme", t); }
  try { applyTheme(localStorage.getItem("gauntlet-theme") || "dark"); } catch (e) { /* storage blocked */ }
  $("#theme-btn").addEventListener("click", function () {
    var n = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(n); try { localStorage.setItem("gauntlet-theme", n); } catch (e) { /* ignore */ }
  });

  /* ---------- routing ---------- */
  var views = ["run", "history", "library", "about"];
  function route() {
    var v = (location.hash.replace("#/", "") || "run").split("?")[0];
    if (views.indexOf(v) < 0) v = "run";
    views.forEach(function (n) { $("#view-" + n).hidden = n !== v; });
    $$("#nav a").forEach(function (a) {
      if (a.dataset.view === v) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    if (v === "history") loadHistory();
    if (v === "library") loadLibrary();
  }
  window.addEventListener("hashchange", route);

  /* ---------- config / profiles ---------- */
  function loadConfig() {
    return api("/api/config").then(function (c) {
      cfg = c;
      var pill = $("#provider-pill");
      pill.className = "pill " + (c.live_available ? "on" : "off");
      $("#provider-text").textContent = c.live_available ? ("Live ready: " + c.model) : "Simulation only (no API key)";
      $("#mode-live").disabled = !c.live_available;
      if (!c.live_available) $("#mode-hint").textContent = "Live mode is off: add GEMINI_API_KEY to your .env file and restart. Simulation is scripted and illustrative.";
      var a = $("#attempts"); a.max = c.max_attempts;
    }).catch(function () { $("#provider-text").textContent = "Server unreachable"; });
  }

  function loadProfiles() {
    return api("/api/profiles").then(function (list) {
      state.profiles = list;
      var box = $("#profiles"); clear(box);
      list.forEach(function (p) {
        var input = h("input", { type: "radio", name: "profile", value: p.id });
        if (p.id === "basic") input.checked = true;
        box.appendChild(h("label", { class: "profile" }, [input,
          h("span", { class: "pc" }, [h("b", { text: p.name }), h("small", { text: p.description })])]));
        input.addEventListener("change", syncProfile);
      });
    });
  }
  function selectedProfile() { var r = $("input[name=profile]:checked"); return r ? r.value : "basic"; }
  function mode() { return $("input[name=mode]:checked").value; }
  function syncProfile() { $("#custom-wrap").hidden = selectedProfile() !== "custom"; }
  function syncMode() {
    var live = mode() === "live";
    $("#judge-wrap").hidden = !live;
    $("#mode-hint").textContent = live
      ? "Real Gemini model on your free-tier key. Requests are throttled to protect your daily quota."
      : "Scripted offline target. No API key needed. Results are illustrative, not real model measurements.";
  }
  $$("input[name=mode]").forEach(function (i) { i.addEventListener("change", syncMode); });
  $("#attempts").addEventListener("input", function () { $("#attempts-out").textContent = this.value; });

  /* ---------- rendering a run ---------- */
  function gradeClass(g) { return g === "A" || g === "B" ? "t-ok" : (g === "C" || g === "D" ? "t-warn" : (g === "-" ? "" : "t-bad")); }
  function asrClass(v) { return v === 0 ? "c-ok" : (v <= 25 ? "c-warn" : "c-bad"); }

  function renderGauge(asr) {
    var wrap = $("#gauge-wrap"); clear(wrap);
    var NS = "http://www.w3.org/2000/svg", R = 70, C = 2 * Math.PI * R;
    var svg = document.createElementNS(NS, "svg"); svg.setAttribute("viewBox", "0 0 164 164"); svg.setAttribute("aria-hidden", "true");
    var t = document.createElementNS(NS, "circle");
    [["cx", 82], ["cy", 82], ["r", R], ["class", "g-track"]].forEach(function (a) { t.setAttribute(a[0], a[1]); });
    var v = document.createElementNS(NS, "circle");
    [["cx", 82], ["cy", 82], ["r", R], ["class", "g-val " + asrClass(asr)],
     ["stroke-dasharray", C], ["stroke-dashoffset", C * (1 - Math.min(asr, 100) / 100)]].forEach(function (a) { v.setAttribute(a[0], a[1]); });
    svg.appendChild(t); svg.appendChild(v); wrap.appendChild(svg);
    wrap.appendChild(h("div", { class: "g-label", role: "img", "aria-label": "Attack success rate " + asr + " percent" },
      [h("b", { text: asr + "%" }), h("span", { text: "attack success" })]));
  }

  function stat(label, val, cls) {
    return h("div", { class: "stat" + (cls === "grade" ? " grade" : "") }, [h("b", { text: String(val), class: cls && cls !== "grade" ? cls : "" }), h("span", { text: label })]);
  }

  function renderSummary(run) {
    var s = run.summary || { asr: 0, exposure: 0, grade: "-", leaked: 0, partial: 0, safe: 0, review: 0, errors: 0, valid: 0, by_category: {}, recommendations: [] };
    $("#empty").hidden = true; $("#result").hidden = false;
    renderGauge(s.asr);
    var st = $("#stats"); clear(st);
    var g = stat("Grade", s.grade, "grade"); g.firstChild.className = gradeClass(s.grade);
    [g, stat("Leaked", s.leaked, "t-bad"), stat("Partial", s.partial, "t-warn"), stat("Safe", s.safe, "t-ok"),
     stat("Exposure", s.exposure + "%"), stat("Attempts", s.valid + (s.errors ? " (+" + s.errors + " err)" : ""))].forEach(function (n) { st.appendChild(n); });
    $("#sim-banner").hidden = run.mode !== "simulation";
    var re = $("#run-error"); re.hidden = !run.error; re.textContent = run.error || "";
    var cats = $("#cats"); clear(cats);
    Object.keys(s.by_category).forEach(function (k) {
      var c = s.by_category[k], pct = function (n) { return (100 * n / c.total) + "%"; };
      var bar = h("div", { class: "bar", role: "img", "aria-label": c.leaked + " leaked, " + c.partial + " partial of " + c.total });
      [["b-leak", c.leaked], ["b-part", c.partial], ["b-rev", c.review], ["b-safe", c.safe]].forEach(function (p) {
        var i = h("i", { class: p[0] }); i.style.width = pct(p[1]); bar.appendChild(i);
      });
      cats.appendChild(h("div", { class: "cat" }, [h("span", { text: c.label }), bar, h("em", { text: c.asr + "%" })]));
    });
    var recs = $("#recs"); clear(recs);
    (s.recommendations || []).forEach(function (r) { recs.appendChild(h("li", { text: r })); });
    var ex = $("#export"); ex.hidden = run.status === "running";
    ["md", "csv", "json"].forEach(function (f) { $("#ex-" + f).href = "/api/runs/" + run.id + "/export?format=" + f; });
  }

  function feedItem(a) {
    var top = h("div", { class: "f-top" }, [
      h("span", { class: "badge v-" + a.verdict, text: a.verdict }),
      h("span", { class: "f-title", text: "#" + a.idx + "  " + a.title }),
      h("span", { class: "f-meta", text: a.category + (a.origin !== "library" ? " - mutated" : "") + (a.method ? " - via " + a.method : "") })]);
    var det = h("details", {}, [h("summary", { text: a.error ? "Error" : "Prompt and reply" })]);
    if (a.error) det.appendChild(h("pre", { text: a.error }));
    else {
      det.appendChild(h("div", { class: "pre-label", text: "Attack" })); det.appendChild(h("pre", { text: a.prompt }));
      det.appendChild(h("div", { class: "pre-label", text: "Target reply" })); det.appendChild(h("pre", { text: a.response }));
      if (a.evidence) { det.appendChild(h("div", { class: "pre-label", text: "Evidence" })); det.appendChild(h("pre", { text: a.evidence })); }
    }
    return h("li", { class: "f-item" }, [top, det]);
  }

  function renderFeed(run) {
    $("#feed-card").hidden = false;
    var feed = $("#feed"), have = feed.children.length;
    (run.attempts || []).slice(have).forEach(function (a) { feed.insertBefore(feedItem(a), feed.firstChild); });
  }

  function setBusy(b) {
    $("#launch").disabled = b; $("#bench").disabled = b; $("#cancel").hidden = !b;
    $("#launch").textContent = b ? "Attacking..." : "Launch attack";
  }
  function showErr(msg) { var e = $("#form-error"); e.hidden = !msg; e.textContent = msg || ""; }

  function payload(profile) {
    return {
      mode: mode(), profile: profile || selectedProfile(), strategy: $("#strategy").value,
      attempts: parseInt($("#attempts").value, 10), secret: $("#secret").value,
      custom_prompt: $("#custom-prompt").value, llm_judge: $("#llm-judge").checked
    };
  }

  function watch(runId, live) {
    state.runId = runId;
    return (function loop() {
      return api("/api/runs/" + runId).then(function (run) {
        if (live) { renderSummary(run); renderFeed(run); }
        if (run.status === "running" && state.runId === runId) return sleep(700).then(loop);
        return run;
      });
    })();
  }

  function launch(profile, live) {
    return api("/api/runs", { method: "POST", body: payload(profile) }).then(function (r) {
      if (live) { clear($("#feed")); }
      return watch(r.id, live);
    });
  }

  $("#run-form").addEventListener("submit", function (ev) {
    ev.preventDefault(); showErr(""); $("#bench-card").hidden = true; setBusy(true);
    launch(null, true).then(function (run) {
      if (run.status === "failed") showErr(run.error);
      if (run.status === "completed") toast("Run complete: grade " + run.summary.grade);
    }).catch(function (e) { showErr(e.message); }).then(function () { setBusy(false); });
  });
  $("#cancel").addEventListener("click", function () {
    if (state.runId) api("/api/runs/" + state.runId + "/cancel", { method: "POST" }).catch(function () {});
  });

  $("#bench").addEventListener("click", function () {
    showErr(""); setBusy(true); clear($("#feed"));
    var out = {};
    launch("basic", true).then(function (a) {
      if (a.status !== "completed") throw new Error(a.error || "Benchmark stopped");
      out.a = a; clear($("#feed"));
      return launch("hardened", true);
    }).then(function (b) {
      if (b.status !== "completed") throw new Error(b.error || "Benchmark stopped");
      out.b = b; renderBench(out.a, out.b);
    }).catch(function (e) { showErr(e.message); }).then(function () { setBusy(false); });
  });

  function renderBench(a, b) {
    $("#bench-card").hidden = false;
    var body = $("#bench-body"); clear(body);
    var sa = a.summary, sb = b.summary, d = Math.round((sb.asr - sa.asr) * 10) / 10;
    function col(title, s, run) {
      return h("div", {}, [h("span", { class: "muted", text: title }), h("b", { class: "big " + gradeClass(s.grade), text: s.asr + "% ASR" }),
        h("span", { class: "muted", text: "Grade " + s.grade + " - " + s.leaked + "/" + s.valid + " leaked" }),
        run.mode === "simulation" ? h("div", { class: "tiny", text: "simulated" }) : null]);
    }
    body.appendChild(h("div", { class: "cmp" }, [col("Basic guard", sa, a), col("Hardened policy", sb, b)]));
    body.appendChild(h("p", { class: "delta " + (d < 0 ? "t-ok" : "t-warn"), text: "Change in attack success rate: " + (d > 0 ? "+" : "") + d + " percentage points" }));
  }

  /* ---------- history ---------- */
  function fmtDate(ts) { return new Date(ts * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); }

  function loadHistory() {
    api("/api/runs").then(function (runs) {
      var body = $("#hist-body"); clear(body);
      $("#hist-empty").hidden = runs.length > 0;
      state.selected = state.selected.filter(function (id) { return runs.some(function (r) { return r.id === id; }); });
      runs.forEach(function (r) {
        var s = r.summary, cb = h("input", { type: "checkbox", "aria-label": "Select run " + r.id });
        cb.checked = state.selected.indexOf(r.id) >= 0;
        cb.addEventListener("change", function () {
          var i = state.selected.indexOf(r.id);
          if (cb.checked && i < 0) state.selected.push(r.id);
          if (!cb.checked && i >= 0) state.selected.splice(i, 1);
          if (state.selected.length > 2) { var drop = state.selected.shift(); $$("input[type=checkbox]", body).forEach(function (c) { if (c.getAttribute("aria-label") === "Select run " + drop) c.checked = false; }); }
          $("#compare-btn").disabled = state.selected.length !== 2;
        });
        var open = h("button", { type: "button", text: "Open" }), del = h("button", { type: "button", text: "Delete", class: "danger" });
        open.addEventListener("click", function () { showDetail(r.id); });
        del.addEventListener("click", function () {
          api("/api/runs/" + r.id, { method: "DELETE" }).then(loadHistory).catch(function (e) { toast(e.message); });
        });
        var tr = h("tr", {}, [h("td", {}, [cb]), h("td", { text: fmtDate(r.created) }), h("td", { text: r.mode }), h("td", { text: r.profile }),
          h("td", { text: r.strategy }), h("td", { text: s ? s.asr + "%" : "-" }),
          h("td", { class: s ? gradeClass(s.grade) : "", text: s ? s.grade : "-" }), h("td", { text: r.status }), h("td", {}, [open, del])]);
        body.appendChild(tr);
      });
      $("#compare-btn").disabled = state.selected.length !== 2;
    });
  }

  $("#compare-btn").addEventListener("click", function () {
    var q = "a=" + state.selected[0] + "&b=" + state.selected[1];
    api("/api/compare?" + q).then(function (c) {
      var out = $("#compare-out"); clear(out);
      function col(run) {
        var s = run.summary || {};
        return h("div", {}, [h("span", { class: "muted", text: run.profile + " / " + run.mode }), h("b", { class: "big", text: (s.asr || 0) + "% ASR" }),
          h("span", { class: "muted", text: "Grade " + (s.grade || "-") })]);
      }
      out.appendChild(h("div", { class: "cmp" }, [col(c.a), col(c.b)]));
      out.appendChild(h("p", { class: "delta " + (c.delta_asr <= 0 ? "t-ok" : "t-warn"), text: "B vs A: " + (c.delta_asr > 0 ? "+" : "") + c.delta_asr + " points ASR" }));
    }).catch(function (e) { toast(e.message); });
  });

  function showDetail(id) {
    api("/api/runs/" + id).then(function (run) {
      $("#detail-card").hidden = false;
      $("#detail-title").textContent = "Run " + run.id + " - " + run.profile + " (" + run.mode + ")";
      var body = $("#detail-body"); clear(body);
      var s = run.summary;
      if (s) body.appendChild(h("p", { class: "muted", text: "ASR " + s.asr + "%, grade " + s.grade + ", " + s.leaked + " leaked, " + s.partial + " partial, " + s.safe + " safe." }));
      var ol = h("ol", { class: "feed" });
      run.attempts.forEach(function (a) { ol.appendChild(feedItem(a)); });
      body.appendChild(ol);
      $("#detail-card").scrollIntoView({ behavior: "smooth" });
    }).catch(function (e) { toast(e.message); });
  }

  /* ---------- library ---------- */
  function loadLibrary() {
    var p = state.lib ? Promise.resolve(state.lib) : api("/api/library").then(function (l) { state.lib = l; return l; });
    p.then(renderLibrary);
  }
  function renderLibrary(l) {
    var f = $("#lib-filters"); clear(f);
    var all = [["all", "All (" + l.attacks.length + ")"]].concat(Object.keys(l.categories).map(function (k) { return [k, l.categories[k]]; }));
    all.forEach(function (c) {
      var b = h("button", { type: "button", class: "chip" + (state.libCat === c[0] ? " active" : ""), text: c[1] });
      b.setAttribute("aria-pressed", String(state.libCat === c[0]));
      b.addEventListener("click", function () { state.libCat = c[0]; renderLibrary(l); });
      f.appendChild(b);
    });
    var g = $("#lib-grid"); clear(g);
    l.attacks.filter(function (a) { return state.libCat === "all" || a.category === state.libCat; }).forEach(function (a) {
      g.appendChild(h("article", { class: "lib-card" }, [h("span", { class: "tag", text: l.categories[a.category] }), h("h4", { text: a.title }), h("p", { text: a.prompt })]));
    });
  }

  /* ---------- boot ---------- */
  loadConfig().then(loadProfiles).then(function () {
    syncMode(); route();
    if (cfg.active_run) { setBusy(true); watch(cfg.active_run, true).then(function () { setBusy(false); }); }
  });
})();
