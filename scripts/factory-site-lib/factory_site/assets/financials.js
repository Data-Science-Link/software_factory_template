/* Financials enhancements. The page stays readable with this file disabled. */
(function () {
  document.documentElement.classList.add("fin-js");

  function csvEscape(value) {
    var s = String(value == null ? "" : value);
    if (/[",\n\r]/.test(s)) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  }

  document.querySelectorAll("[data-fin-switch]").forEach(function (bar) {
    var name = bar.getAttribute("data-fin-switch");
    function apply(target) {
      bar.querySelectorAll("button").forEach(function (btn) {
        var on = btn.getAttribute("data-fin-target") === target;
        btn.setAttribute("aria-pressed", on ? "true" : "false");
      });
      document.querySelectorAll('[data-fin-panel="' + name + '"]').forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-fin-value") !== target;
      });
    }
    bar.querySelectorAll("button").forEach(function (btn) {
      btn.addEventListener("click", function () {
        apply(btn.getAttribute("data-fin-target"));
      });
    });
    var pressed = bar.querySelector('[aria-pressed="true"]');
    apply(pressed ? pressed.getAttribute("data-fin-target") : "");
  });

  document.querySelectorAll("[data-fin-show]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var table = document.getElementById("fin-issues");
      if (!table) return;
      var open = table.classList.toggle("is-expanded");
      btn.textContent = open ? "Show less" : "Show all";
      btn.setAttribute("aria-pressed", open ? "true" : "false");
    });
  });

  document.querySelectorAll("table.fin-sortable").forEach(function (table) {
    table.querySelectorAll("button[data-sort]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var key = btn.getAttribute("data-sort");
        var type = btn.getAttribute("data-sort-type") || "text";
        var tbody = table.querySelector("tbody");
        if (!tbody || !key) return;
        var dir = btn.getAttribute("data-sort-dir") === "asc" ? "desc" : "asc";
        table.querySelectorAll("button[data-sort]").forEach(function (other) {
          other.removeAttribute("data-sort-dir");
        });
        btn.setAttribute("data-sort-dir", dir);
        var mult = dir === "asc" ? 1 : -1;
        var rows = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
        rows.sort(function (a, b) {
          var av = a.getAttribute("data-" + key) || "";
          var bv = b.getAttribute("data-" + key) || "";
          if (type === "number") return (parseFloat(av) - parseFloat(bv)) * mult;
          return String(av).localeCompare(String(bv)) * mult;
        });
        rows.forEach(function (row) { tbody.appendChild(row); });
      });
    });
  });

  var workBtn = document.getElementById("financials-export-work-type-csv");
  var workTable = document.getElementById("spend-by-work-type-table");
  function exportWorkTypeCsv() {
    if (!workTable) return;
    var header = ["work_type", "run_count", "pass_rate_pct", "total_actual_cost_usd", "cost_share_pct", "avg_cost_usd", "tokens"];
    var lines = [header.join(",")];
    workTable.querySelectorAll("tbody tr").forEach(function (row) {
      lines.push([
        csvEscape(row.getAttribute("data-work-type") || ""),
        csvEscape(row.getAttribute("data-runs") || ""),
        csvEscape(row.getAttribute("data-pass-rate") || ""),
        csvEscape(row.getAttribute("data-total-cost") || ""),
        csvEscape(row.getAttribute("data-share") || ""),
        csvEscape(row.getAttribute("data-avg-cost") || ""),
        csvEscape(row.getAttribute("data-tokens") || "")
      ].join(","));
    });
    var blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = "factory-spend-by-work-type.csv";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }
  if (workBtn) workBtn.addEventListener("click", exportWorkTypeCsv);
})();

/* One rig: hours = hardware / (rate - watts/1000*kwh). */
(function () {
  var root = document.getElementById("roi-root");
  if (!root) return;
  var cfg;
  try { cfg = JSON.parse(root.getAttribute("data-roi") || ""); } catch (e) { return; }

  function num(id) {
    var el = document.getElementById(id);
    var value = el ? parseFloat(el.value) : 0;
    return isFinite(value) ? value : 0;
  }
  function money(n, rollup) {
    if (n == null || !isFinite(n)) return "\u2014";
    function fmt(d) {
      return "$" + n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
    }
    if (rollup) return n > 0 && n < 0.01 ? "<$0.01" : fmt(2);
    return fmt(Math.abs(n) >= 1 || n === 0 ? 2 : 4);
  }
  function hoursText(h) {
    if (h == null || !isFinite(h)) return "\u2014";
    if (h >= 100) return Math.round(h).toLocaleString("en-US") + " hours";
    if (h >= 10) return (Math.round(h * 10) / 10).toLocaleString("en-US") + " hours";
    return (Math.round(h * 100) / 100).toLocaleString("en-US") + " hours";
  }
  function yearsText(h) {
    if (!(h > 0) || !isFinite(h)) return "";
    var years = h / 8760;
    if (years >= 100) return Math.round(years).toLocaleString("en-US") + " years continuous";
    if (years >= 1) return (Math.round(years * 10) / 10).toLocaleString("en-US") + " years continuous";
    var days = h / 24;
    if (days >= 2) return Math.round(days).toLocaleString("en-US") + " days continuous";
    return "";
  }
  function countText(n, one, many) {
    if (n == null || !isFinite(n)) return "\u2014";
    var text;
    if (n >= 100) text = Math.round(n).toLocaleString("en-US");
    else if (n >= 10) text = (Math.round(n * 10) / 10).toLocaleString("en-US");
    else text = (Math.round(n * 100) / 100).toLocaleString("en-US");
    return text + " " + (Math.abs(n - 1) < 1e-9 ? one : many);
  }
  function setText(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }
  function workers(count) {
    var svg = document.getElementById("roi-workers");
    if (!svg) return;
    var n = Math.max(1, Math.min(8, count));
    var parts = "";
    for (var i = 0; i < n; i++) {
      var x = 4 + i * 36;
      parts += '<rect x="' + x + '" y="8" width="30" height="48" rx="6" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2"/>';
      parts += '<path d="M' + (x + 8) + ' 36h14" stroke="var(--c3)" stroke-width="2" stroke-linecap="round"/>';
    }
    svg.setAttribute("viewBox", "0 0 " + (8 + n * 36) + " 64");
    svg.innerHTML = parts;
  }
  function track(hours, show) {
    var pay = document.getElementById("roi-pay-bar");
    var tick = document.getElementById("roi-year-tick");
    var mark = document.getElementById("roi-mark");
    if (pay) pay.setAttribute("width", show ? "624" : "0");
    if (mark) mark.setAttribute("opacity", show ? "1" : "0");
    if (!tick) return;
    if (show && hours > 8760) {
      tick.setAttribute("width", "6");
      tick.setAttribute("x", (8 + 624 * (8760 / hours)).toFixed(1));
      setText("roi-scale-note", "The tick is one year of continuous runtime. The end of the bar is break-even.");
    } else if (show) {
      tick.setAttribute("width", "0");
      setText("roi-scale-note", "Break-even falls inside the first year of continuous runtime.");
    } else {
      tick.setAttribute("width", "0");
      setText("roi-scale-note", "No payback mark, because break-even hours are not a positive number.");
    }
  }
  function paint() {
    var hardware = Math.max(0, num("roi-hardware"));
    var watts = Math.max(0, num("roi-watts"));
    var kwh = Math.max(0, num("roi-kwh"));
    var streams = Math.max(1, Math.min(8, Math.round(num("roi-streams")) || 1));
    setText("roi-hardware-out", money(hardware, 1));
    setText("roi-watts-out", Math.round(watts) + " W");
    setText("roi-kwh-out", "$" + kwh.toFixed(2) + "/kWh");
    setText("roi-streams-out", String(streams));
    var power = (watts / 1000) * kwh;
    var rate = cfg.zero ? null : cfg.rate;
    var scale = Math.max(rate || 0, power || 0, 0.0001);
    var cloudBar = document.getElementById("roi-cloud-bar");
    var powerBar = document.getElementById("roi-power-bar");
    if (rate) {
      if (cloudBar) cloudBar.setAttribute("width", String(Math.max(0, Math.min(100, 100 * rate / scale))));
      if (powerBar) powerBar.setAttribute("width", String(Math.max(0, Math.min(100, 100 * power / scale))));
    } else {
      if (cloudBar) cloudBar.setAttribute("width", "0");
      if (powerBar) powerBar.setAttribute("width", "0");
    }
    setText("roi-cloud-val", rate == null ? "\u2014" : money(rate) + "/h");
    setText("roi-power-val", money(power) + "/h");
    var hours = null;
    var dollars = null;
    var headline = "No variable spend yet";
    var sub = "Break-even hours appear once runs record a variable cost and a duration.";
    var prNote = "";
    var prs = null;
    var months = null;
    if (cfg.zero) {
      headline = "No variable spend yet";
    } else if (rate == null) {
      headline = "Duration not recorded";
      sub = "Variable spend is recorded, but these runs have no duration, so hours are not computed.";
      if (cfg.perPr) prs = hardware / cfg.perPr;
      if (cfg.monthly) months = hardware / cfg.monthly;
      prNote = "PRs and months here are hardware divided by measured unit cost. Electricity is excluded because duration is missing.";
    } else if (rate - power <= 0) {
      headline = "Does not break even";
      sub = "Electricity at these assumptions is " + money(power) + "/h, at least the cloud rate of " + money(rate) + "/h. More streams add machines or queue time. They do not create a payback.";
    } else {
      hours = hardware / (rate - power);
      dollars = rate * hours;
      headline = hoursText(hours);
      var span = yearsText(hours);
      sub = "One rig. Hardware plus electricity equals this repo's cloud spend for the same hours.";
      if (span) sub += " About " + span + ".";
      if (cfg.perPr) prs = dollars / cfg.perPr;
      if (cfg.monthly) months = dollars / cfg.monthly;
      prNote = "Equivalent PRs and months are the cloud dollars over that payback, divided by measured cost per PR and monthly variable spend. Not a forecast.";
    }
    setText("roi-headline", headline);
    setText("roi-sub", sub);
    setText("roi-prs-note", prNote);
    setText("roi-cell-hardware", money(hardware, 1));
    setText("roi-cell-power", money(power) + "/h at " + Math.round(watts) + " W");
    setText("roi-cell-hours", hours == null ? (rate != null && rate - power <= 0 ? "Does not break even" : "\u2014") : hoursText(hours));
    setText("roi-cell-prs", countText(prs, "PR", "PRs"));
    setText("roi-cell-months", countText(months, "month", "months"));
    var capital = hardware * streams;
    var per = cfg.perPr ? money(cfg.perPr) + " per PR" : "per-PR rate not recorded";
    var cloudLine = streams + " workers \u00b7 $0 extra hardware \u00b7 " + per;
    var localLine = streams + "x hardware (" + money(capital, 1) + ") or one rig and a " + streams + "x queue";
    setText("roi-cell-parallel", money(capital, 1) + " or a " + streams + "x queue");
    setText("roi-cloud-parallel", cloudLine);
    setText("roi-cloud-side", cloudLine);
    setText("roi-local-parallel", localLine);
    workers(streams);
    track(hours, hours != null);
    root.querySelectorAll("[data-roi-preset]").forEach(function (btn) {
      var on = Math.round(parseFloat(btn.getAttribute("data-hw"))) === Math.round(hardware)
        && Math.round(parseFloat(btn.getAttribute("data-w"))) === Math.round(watts);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }
  root.querySelectorAll("[data-roi-preset]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      document.getElementById("roi-hardware").value = btn.getAttribute("data-hw");
      document.getElementById("roi-watts").value = btn.getAttribute("data-w");
      paint();
    });
  });
  ["roi-hardware", "roi-watts", "roi-kwh", "roi-streams"].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) el.addEventListener("input", paint);
  });
})();
