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
