/* Dashboard: loads every widget from its own JSON endpoint and draws it with plain DOM / SVG (no external library).
   Filters (year, term, section, grade, from/to, period buttons) update the query string and reload the widgets without a page reload. */
(function () {
  "use strict";
  var root = document.getElementById("dash");
  if (!root) return;
  var form = document.getElementById("dash-form");
  var T = root.dataset;
  var RTL = document.documentElement.dir === "rtl";
  var SVGNS = "http://www.w3.org/2000/svg";

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS(SVGNS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function maybeLink(node, href) {
    if (!href) return node;
    var a = el("a", "text-reset text-decoration-none");
    a.href = href;
    a.appendChild(node);
    return a;
  }
  function query() {
    var p = new URLSearchParams(new FormData(form));
    var out = new URLSearchParams();
    p.forEach(function (v, k) { if (v !== "") out.append(k, v); });
    return out;
  }

  // ---- renderers --------------------------------------------------------------------------------
  function cards(d, body) {
    var row = el("div", "row g-2");
    d.cards.forEach(function (c) {
      var col = el("div", d.cards.length > 4 ? "col-sm-6 col-lg-4 col-xxl-3" : (d.cards.length === 3 ? "col-12" : "col-6"));
      var k = el("div", "kpi h-100");
      k.style.setProperty("--c", c.c || "#1f4e79");
      var lab = el("div", "label");
      if (c.icon) { var i = el("i", "bi bi-" + c.icon + " me-1"); i.setAttribute("aria-hidden", "true"); lab.appendChild(i); }
      lab.appendChild(document.createTextNode(c.label));
      k.appendChild(lab);
      k.appendChild(el("div", "value fs-5", c.d));
      if (c.rate !== undefined) {
        var pr = el("div", "progress mt-1"); pr.style.height = "6px";
        var b = el("div", "progress-bar bg-success"); b.style.width = Math.min(c.rate, 100) + "%";
        pr.appendChild(b); k.appendChild(pr);
      }
      if (c.sub) k.appendChild(el("div", "small text-muted", c.sub));
      col.appendChild(maybeLink(k, c.link));
      row.appendChild(col);
    });
    body.appendChild(row);
  }

  function bars(d, body) {
    d.items.forEach(function (it) {
      var line = el(it.link ? "a" : "div", "hbar");
      if (it.link) line.href = it.link;
      var lbl = el("span", "lbl", it.label);
      lbl.title = it.label + (it.sub ? " — " + it.sub : "");
      var trk = el("span", "trk");
      var fill = el("span", "fill");
      fill.style.width = it.pct + "%";
      fill.style.background = it.v < 0 ? "#f04438" : (d.color || "#2e90fa");
      trk.appendChild(fill);
      line.appendChild(lbl); line.appendChild(trk); line.appendChild(el("span", "val", it.d));
      body.appendChild(line);
      if (it.sub) { var s = el("div", "small text-muted hbar-sub", it.sub); body.appendChild(s); }
    });
    if (d.total) {
      var t = el("div", "d-flex justify-content-between fw-bold border-top pt-2 mt-2");
      t.appendChild(el("span", "", d.total_label)); t.appendChild(el("span", "", d.total));
      body.appendChild(t);
    }
  }

  function compare(d, body) {
    var wrap = el("div", "table-responsive");
    var tb = el("table", "table table-sm mb-1 align-middle small");
    var hr = el("tr"); ["", T.i18nCur, T.i18nPrev, T.i18nChange].forEach(function (h, i) { hr.appendChild(el("th", i ? "num" : "", h)); });
    var th = el("thead"); th.appendChild(hr); tb.appendChild(th);
    var bd = el("tbody");
    d.rows.forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", "", r.label));
      tr.appendChild(el("td", "num fw-semibold", r.cur));
      tr.appendChild(el("td", "num text-muted", r.prev));
      var c = el("td", "num");
      if (r.change === null) c.textContent = "—";
      else {
        var up = r.change >= 0, good = up === r.good_up;
        c.className = "num fw-semibold " + (good ? "text-success" : "text-danger");
        c.textContent = (up ? "▲ " : "▼ ") + Math.abs(r.change).toFixed(1) + "%";
      }
      tr.appendChild(c); bd.appendChild(tr);
    });
    tb.appendChild(bd); wrap.appendChild(tb); body.appendChild(wrap);
    body.appendChild(el("div", "small text-muted", T.i18nCur + ": " + d.cur_label + " · " + T.i18nPrev + ": " + d.prev_label));
  }

  function table(d, body) {
    var wrap = el("div", "table-responsive");
    var tb = el("table", "table table-sm table-hover align-middle mb-0");
    var hr = el("tr");
    d.cols.forEach(function (c, i) { hr.appendChild(el("th", i >= d.num_from ? "num" : "", c)); });
    var th = el("thead"); th.appendChild(hr); tb.appendChild(th);
    var bd = el("tbody");
    d.rows.forEach(function (r) {
      var tr = el("tr");
      r.cells.forEach(function (c, i) {
        var td = el("td", i >= d.num_from ? "num" : "");
        if (i === (d.num_from > 2 ? 0 : 1) && r.link) { var a = el("a", "text-decoration-none", c); a.href = r.link; td.appendChild(a); }
        else td.textContent = c;
        tr.appendChild(td);
      });
      bd.appendChild(tr);
    });
    tb.appendChild(bd); wrap.appendChild(tb); body.appendChild(wrap);
  }

  // grouped bar chart in SVG (collections vs expenses); scales to the card width, readable in dark mode and print
  function trend(d, body) {
    var W = 720, H = 240, P = { l: 8, r: 8, t: 10, b: 28 };
    var n = d.labels.length, max = 0;
    d.series.forEach(function (s) { s.data.forEach(function (v) { if (v > max) max = v; }); });
    max = max || 1;
    var s = svg("svg", { viewBox: "0 0 " + W + " " + H, "class": "chart", role: "img", "aria-label": d.series.map(function (x) { return x.name + " " + x.total; }).join(", ") });
    for (var g = 0; g <= 4; g++) {
      var y = P.t + (H - P.t - P.b) * g / 4;
      s.appendChild(svg("line", { x1: P.l, x2: W - P.r, y1: y, y2: y, "class": "grid" }));
    }
    var slot = (W - P.l - P.r) / n, bw = Math.max(1, Math.min(18, slot / (d.series.length + 1)));
    var step = Math.ceil(n / 12);
    for (var i = 0; i < n; i++) {
      var idx = RTL ? n - 1 - i : i;
      var x0 = P.l + slot * i + (slot - bw * d.series.length) / 2;
      d.series.forEach(function (se, k) {
        var v = se.data[idx], h = (H - P.t - P.b) * v / max;
        var r = svg("rect", { x: x0 + k * bw, y: H - P.b - h, width: bw - 1, height: Math.max(h, v ? 1 : 0), fill: se.color, rx: 1 });
        var tt = svg("title", {}); tt.textContent = d.labels[idx] + " — " + se.name + ": " + d.fmt[k][idx];
        r.appendChild(tt); s.appendChild(r);
      });
      if (idx % step === 0) {
        var t = svg("text", { x: P.l + slot * i + slot / 2, y: H - 8, "text-anchor": "middle", "class": "axis" });
        t.textContent = d.labels[idx]; s.appendChild(t);
      }
    }
    body.appendChild(s);
    var lg = el("div", "d-flex flex-wrap gap-3 small mt-1");
    d.series.forEach(function (se) {
      var x = el("span"); var dot = el("span", "legend-dot"); dot.style.background = se.color;
      x.appendChild(dot); x.appendChild(document.createTextNode(se.name + ": ")); x.appendChild(el("strong", "", se.total));
      lg.appendChild(x);
    });
    body.appendChild(lg);
  }

  var R = { cards: cards, bars: bars, compare: compare, table: table, trend: trend };

  function skeleton(body) {
    body.innerHTML = '<div class="skel"><div class="skel-line w-75"></div><div class="skel-line w-50"></div><div class="skel-line w-100"></div></div>';
  }

  function load(card, qs, nocache) {
    var body = card.querySelector(".dw-body"), more = card.querySelector(".dw-more");
    card.setAttribute("aria-busy", "true");
    skeleton(body);
    var p = new URLSearchParams(qs.toString());
    if (nocache) p.set("nocache", "1");
    fetch(T.url.replace("KEY", card.dataset.key) + "?" + p.toString(), { credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) {
        body.innerHTML = "";
        if (d.empty) {
          var e = el("div", "dw-empty text-center text-muted py-4");
          var i = el("i", "bi bi-inbox fs-3 d-block mb-1"); i.setAttribute("aria-hidden", "true");
          e.appendChild(i); e.appendChild(document.createTextNode(T.i18nEmpty));
          body.appendChild(e);
        } else R[d.type](d, body);
        if (d.link) { more.href = d.link; more.classList.remove("d-none"); } else more.classList.add("d-none");
      })
      .catch(function () {
        body.innerHTML = "";
        var e = el("div", "text-center text-danger py-3", T.i18nError + " ");
        var b = el("button", "btn btn-sm btn-link", T.i18nRetry); b.type = "button";
        b.addEventListener("click", function () { load(card, qs, true); });
        e.appendChild(b); body.appendChild(e);
      })
      .finally(function () { card.setAttribute("aria-busy", "false"); });
  }

  function refresh(nocache) {
    var qs = query();
    history.replaceState(null, "", location.pathname + (qs.toString() ? "?" + qs.toString() : ""));
    root.querySelectorAll(".dw").forEach(function (c) { load(c, qs, nocache); });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (form.elements.from.value && form.elements.to.value) form.elements.period.value = "";
    refresh(false);
    rangeText();
  });
  form.addEventListener("change", function (e) {
    if (e.target.name === "year") { form.submit(); return; }   // the term list depends on the year
    if (e.target.type === "checkbox" || e.target.tagName === "SELECT") { refresh(false); }
  });
  document.querySelectorAll("#dash-periods [data-period]").forEach(function (b) {
    b.addEventListener("click", function () {
      document.querySelectorAll("#dash-periods .active").forEach(function (x) { x.classList.remove("active"); });
      b.classList.add("active");
      form.elements.period.value = b.dataset.period;
      form.elements.from.value = ""; form.elements.to.value = "";
      refresh(false);
      rangeText();
    });
  });
  document.getElementById("dash-refresh").addEventListener("click", function () { refresh(true); });

  function rangeText() {
    // the server returns the effective range with each widget; show it from the first answer
    var first = root.querySelector(".dw");
    if (!first) return;
    var p = query();
    fetch(T.url.replace("KEY", first.dataset.key) + "?" + p.toString(), { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && d.range) document.querySelector("#dash-range span").textContent = d.range; });
  }

  refresh(false);
})();
