/* Legacy page behavior only: backlog filters, CSV export, dbt lineage, loop inspector.
   Theme, copy buttons, and tab-key nav live in site.js (the new shell owns them). */
(function () {
  var backlogBar = document.getElementById("backlog-filter-bar");
  if (backlogBar) {
    var searchInput = document.getElementById("backlog-search");
    var countEl = document.getElementById("backlog-filter-count");
    var rows = Array.prototype.slice.call(
      document.querySelectorAll("#backlog-issues-table .backlog-issue-row")
    );
    var activeFilter = "all";
    function rowMatchesFilter(row) {
      var prio = row.getAttribute("data-priority") || "none";
      var risk = row.getAttribute("data-risk") || "unlabeled";
      if (activeFilter === "high-priority") return prio === "high";
      if (activeFilter === "high-risk") return risk === "high";
      if (activeFilter === "unlabeled") {
        return prio === "none" || risk === "unlabeled";
      }
      return true;
    }
    function applyBacklogFilter() {
      var q = (searchInput && searchInput.value || "").trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var blob = (row.getAttribute("data-search") || "").toLowerCase();
        var match = rowMatchesFilter(row) && (!q || blob.indexOf(q) !== -1);
        row.hidden = !match;
        if (match) shown += 1;
      });
      if (countEl) {
        countEl.textContent = "Showing " + shown + " of " + rows.length + " issues";
      }
    }
    function resetBacklogFilters() {
      activeFilter = "all";
      backlogBar.querySelectorAll(".filter-pill").forEach(function (p) {
        var isAll = (p.getAttribute("data-filter") || "") === "all";
        p.classList.toggle("is-active", isAll);
        p.setAttribute("aria-pressed", isAll ? "true" : "false");
      });
      if (searchInput) searchInput.value = "";
      applyBacklogFilter();
    }
    var resetBtn = document.getElementById("backlog-filter-reset");
    if (resetBtn) {
      resetBtn.addEventListener("click", resetBacklogFilters);
    }
    backlogBar.querySelectorAll(".filter-pill").forEach(function (pill) {
      pill.addEventListener("click", function () {
        activeFilter = pill.getAttribute("data-filter") || "all";
        backlogBar.querySelectorAll(".filter-pill").forEach(function (p) {
          var on = p === pill;
          p.classList.toggle("is-active", on);
          p.setAttribute("aria-pressed", on ? "true" : "false");
        });
        applyBacklogFilter();
      });
    });
    if (searchInput) {
      searchInput.addEventListener("input", applyBacklogFilter);
    }
    applyBacklogFilter();
  }

  var runsTable = document.getElementById("financials-runs-table");
  var exportBtn = document.getElementById("financials-export-csv");
  function csvEscape(value) {
    var s = String(value == null ? "" : value);
    if (/[",\n\r]/.test(s)) {
      return '"' + s.replace(/"/g, '""') + '"';
    }
    return s;
  }
  function exportRunsCsv() {
    if (!runsTable) return;
    var header = ["date", "issue", "model", "cost_usd"];
    var lines = [header.join(",")];
    runsTable.querySelectorAll("tbody tr").forEach(function (row) {
      lines.push([
        csvEscape(row.getAttribute("data-date") || ""),
        csvEscape(row.getAttribute("data-issue") || ""),
        csvEscape(row.getAttribute("data-model") || ""),
        csvEscape(row.getAttribute("data-cost") || ""),
      ].join(","));
    });
    var blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "factory-agent-runs.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }
  if (exportBtn) {
    exportBtn.addEventListener("click", exportRunsCsv);
  }

  var workTypeTable = document.getElementById("spend-by-work-type-table");
  var workTypeExportBtn = document.getElementById("financials-export-work-type-csv");
  function exportWorkTypeCsv() {
    if (!workTypeTable) return;
    var header = [
      "work_type",
      "run_count",
      "pass_rate_pct",
      "total_actual_cost_usd",
      "cost_share_pct",
      "avg_cost_usd",
      "tokens",
    ];
    var lines = [header.join(",")];
    workTypeTable.querySelectorAll("tbody tr").forEach(function (row) {
      lines.push([
        csvEscape(row.getAttribute("data-work-type") || ""),
        csvEscape(row.getAttribute("data-runs") || ""),
        csvEscape(row.getAttribute("data-pass-rate") || ""),
        csvEscape(row.getAttribute("data-total-cost") || ""),
        csvEscape(row.getAttribute("data-share") || ""),
        csvEscape(row.getAttribute("data-avg-cost") || ""),
        csvEscape(row.getAttribute("data-tokens") || ""),
      ].join(","));
    });
    var blob = new Blob([lines.join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "factory-spend-by-work-type.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }
  if (workTypeExportBtn) {
    workTypeExportBtn.addEventListener("click", exportWorkTypeCsv);
  }
  if (runsTable) {
    runsTable.querySelectorAll("th.sortable").forEach(function (th) {
      th.addEventListener("click", function () {
        var key = th.getAttribute("data-sort");
        var type = th.getAttribute("data-sort-type") || "text";
        var tbody = runsTable.querySelector("tbody");
        if (!tbody || !key) return;
        var dir = th.getAttribute("data-sort-dir") === "asc" ? "desc" : "asc";
        runsTable.querySelectorAll("th.sortable").forEach(function (h) {
          h.removeAttribute("data-sort-dir");
        });
        th.setAttribute("data-sort-dir", dir);
        var mult = dir === "asc" ? 1 : -1;
        var trs = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
        trs.sort(function (a, b) {
          var av = a.getAttribute("data-" + key) || "";
          var bv = b.getAttribute("data-" + key) || "";
          if (type === "number") {
            return (parseFloat(av) - parseFloat(bv)) * mult;
          }
          if (type === "date") {
            return String(av).localeCompare(String(bv)) * mult;
          }
          return String(av).localeCompare(String(bv), undefined, { sensitivity: "base" }) * mult;
        });
        trs.forEach(function (tr) { tbody.appendChild(tr); });
      });
    });
  }

  var dbtFilter = document.getElementById("dbt-filter-bar");
  var dbtSvg = document.querySelector("svg.dbt-lineage");
  var dbtGraphEl = document.getElementById("dbt-lineage-graph");
  var dbtClear = document.getElementById("dbt-lineage-clear");
  var dbtSearch = document.getElementById("dbt-model-search");
  var dbtCount = document.getElementById("dbt-filter-count");
  var dbtGraph = null;
  if (dbtGraphEl && dbtGraphEl.textContent) {
    try { dbtGraph = JSON.parse(dbtGraphEl.textContent); } catch (e) {}
  }
  function dbtApplySearch() {
    if (!dbtFilter) return;
    var q = (dbtSearch && dbtSearch.value || "").trim().toLowerCase();
    var rows = dbtFilter.querySelectorAll(".dbt-model-row");
    var sections = document.querySelectorAll(".dbt-model");
    var shown = 0;
    rows.forEach(function (row) {
      var blob = (row.getAttribute("data-search") || "").toLowerCase();
      var match = !q || blob.indexOf(q) !== -1;
      row.classList.toggle("is-filtered-out", !match);
      if (match) shown += 1;
    });
    sections.forEach(function (sec) {
      var blob = (sec.getAttribute("data-search") || "").toLowerCase();
      var match = !q || blob.indexOf(q) !== -1;
      sec.classList.toggle("is-filtered-out", !match);
    });
    if (dbtCount) {
      dbtCount.textContent = "Showing " + shown + " of " + rows.length + " models";
    }
  }
  function dbtClearLineage() {
    if (!dbtSvg) return;
    dbtSvg.classList.remove("is-muted");
    dbtSvg.querySelectorAll(".is-lineage-focus, .is-lineage-related").forEach(function (el) {
      el.classList.remove("is-lineage-focus", "is-lineage-related");
    });
    dbtSvg.querySelectorAll(".dbt-lineage-edge").forEach(function (el) {
      el.classList.remove("is-lineage-focus");
    });
  }
  function dbtHighlightLineage(modelName) {
    if (!dbtSvg || !dbtGraph || !modelName) return;
  dbtClearLineage();
    var meta = (dbtGraph.nodes || {})[modelName];
    if (!meta) return;
    var related = {};
    related[modelName] = true;
    (dbtGraph.upstream[modelName] || []).forEach(function (n) { related[n] = true; });
    (dbtGraph.downstream[modelName] || []).forEach(function (n) { related[n] = true; });
    dbtSvg.classList.add("is-muted");
    dbtSvg.querySelectorAll(".dbt-lineage-node").forEach(function (g) {
      var name = g.getAttribute("data-model") || "";
      if (name === modelName) g.classList.add("is-lineage-focus");
      else if (related[name]) g.classList.add("is-lineage-related");
    });
    dbtSvg.querySelectorAll(".dbt-lineage-edge").forEach(function (line) {
      var from = line.getAttribute("data-from") || "";
      var to = line.getAttribute("data-to") || "";
      if (from === modelName || to === modelName) line.classList.add("is-lineage-focus");
      else if (related[from] && related[to]) line.classList.add("is-lineage-focus");
    });
  }
  if (dbtSearch) dbtSearch.addEventListener("input", dbtApplySearch);
  if (dbtFilter) dbtApplySearch();
  if (dbtSvg && dbtGraph) {
    dbtSvg.querySelectorAll(".dbt-lineage-node").forEach(function (g) {
      g.addEventListener("click", function () {
        dbtHighlightLineage(g.getAttribute("data-model") || "");
      });
    });
  }
  if (dbtClear) {
    dbtClear.addEventListener("click", dbtClearLineage);
  }

  var loopRoot = document.getElementById("factory-loop-interactive");
  if (loopRoot) {
    var dataEl = document.getElementById("loop-stages-data");
    var detail = document.getElementById("loop-stage-detail");
    var stageMap = {};
    if (dataEl && dataEl.textContent) {
      try {
        (JSON.parse(dataEl.textContent) || []).forEach(function (s) {
          if (s && s.id) stageMap[s.id] = s;
        });
      } catch (e) {}
    }
    var loopButtons = Array.prototype.slice.call(
      loopRoot.querySelectorAll(".loop-stage-btn")
    );
    function loopDetailHtml(stage) {
      return (
        "<h3>" + stage.label + "</h3>" +
        "<p>" + stage.description + "</p>" +
        "<dl><dt>Inputs</dt><dd>" + stage.inputs + "</dd>" +
        "<dt>Outputs</dt><dd>" + stage.outputs + "</dd>" +
        "<dt>Guardrails</dt><dd>" + stage.guardrails + "</dd></dl>"
      );
    }
    function selectLoopStage(btn) {
      loopButtons.forEach(function (b) {
        var on = b === btn;
        b.classList.toggle("is-active", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
        b.tabIndex = on ? 0 : -1;
      });
      var sid = btn.getAttribute("data-stage");
      var stage = sid ? stageMap[sid] : null;
      if (stage && detail) {
        detail.innerHTML = loopDetailHtml(stage);
      }
    }
    loopButtons.forEach(function (btn, index) {
      btn.addEventListener("click", function () { selectLoopStage(btn); });
      btn.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          selectLoopStage(btn);
          return;
        }
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
        ev.preventDefault();
        var next = ev.key === "ArrowRight" ? index + 1 : index - 1;
        if (next < 0) next = loopButtons.length - 1;
        if (next >= loopButtons.length) next = 0;
        loopButtons[next].focus();
        selectLoopStage(loopButtons[next]);
      });
    });
    if (loopButtons.length) selectLoopStage(loopButtons[0]);
  }
})();
