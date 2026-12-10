/* Legacy page behavior still used by About and Data & Architecture:
   dbt lineage highlight and the loop inspector.
   Theme, copy buttons, and tab-key nav live in site.js. */
(function () {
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
