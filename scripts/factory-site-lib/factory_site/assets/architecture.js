/* Architecture block panel and dbt lineage highlight. The page stays readable without this file. */
(function () {
  function visible(list) {
    return Array.prototype.filter.call(list, function (el) {
      return el.getClientRects().length > 0;
    });
  }

  var panel = document.getElementById("arch-panel");
  var blocks = document.querySelectorAll("[data-arch-block]");
  function selectBlock(id) {
    if (!panel || !id) return;
    panel.classList.add("is-enhanced");
    panel.querySelectorAll("[data-arch-entry]").forEach(function (el) {
      el.classList.toggle("is-selected", el.getAttribute("data-arch-entry") === id);
    });
    blocks.forEach(function (el) {
      var on = el.getAttribute("data-arch-block") === id;
      if (on) el.setAttribute("aria-current", "true");
      else el.removeAttribute("aria-current");
    });
  }
  if (panel && blocks.length) {
    var first = visible(blocks)[0] || blocks[0];
    selectBlock(first.getAttribute("data-arch-block"));
    blocks.forEach(function (el) {
      el.addEventListener("click", function (event) {
        event.preventDefault();
        selectBlock(el.getAttribute("data-arch-block"));
      });
    });
    document.addEventListener("keydown", function (event) {
      var order = ["ArrowRight", "ArrowDown", "ArrowLeft", "ArrowUp"];
      var step = order.indexOf(event.key);
      if (step < 0) return;
      var current = document.activeElement;
      if (!current || !current.getAttribute || !current.getAttribute("data-arch-block")) return;
      var list = visible(blocks);
      var index = list.indexOf(current);
      if (index < 0) return;
      event.preventDefault();
      var next = list[(index + (step < 2 ? 1 : -1) + list.length) % list.length];
      next.focus();
      selectBlock(next.getAttribute("data-arch-block"));
    });
  }

  var graphEl = document.getElementById("dbt-lineage-graph");
  var graph = null;
  if (graphEl) {
    try { graph = JSON.parse(graphEl.textContent); } catch (e) { graph = null; }
  }
  var detail = document.getElementById("lineage-detail");
  var svgs = document.querySelectorAll("svg.dbt-lineage");

  function related(name) {
    var seen = {};
    var stack = [name];
    while (stack.length) {
      var cur = stack.pop();
      if (!cur || seen[cur]) continue;
      seen[cur] = true;
      var node = graph.nodes[cur] || {};
      (graph.upstream[cur] || []).forEach(function (item) { stack.push(item); });
      (graph.downstream[cur] || []).forEach(function (item) { stack.push(item); });
      if (node.feeds) stack.push("site:" + node.feeds);
    }
    return seen;
  }

  function text(tag, value) {
    var el = document.createElement(tag);
    el.textContent = value;
    return el;
  }

  function fill(name) {
    if (!detail || !graph || !graph.nodes[name]) return;
    var source = document.getElementById("model-" + name);
    if (source) {
      detail.textContent = "";
      detail.appendChild(text("h3", name));
      Array.prototype.forEach.call(source.querySelectorAll("p"), function (para) {
        detail.appendChild(text("p", para.textContent));
      });
      return;
    }
    var node = graph.nodes[name];
    var downs = (graph.downstream[name] || []).filter(function (item) { return item.indexOf("site:") !== 0; });
    detail.textContent = "";
    detail.appendChild(text("h3", name));
    detail.appendChild(text("p", "Layer. " + (node.layer || "site") + "."));
    detail.appendChild(text("p", "Upstream: " + ((graph.upstream[name] || []).join(", ") || "(none)")));
    detail.appendChild(text("p", "Downstream: " + (downs.join(", ") || "(none)")));
    detail.appendChild(text("p", "Feeds: " + (node.feeds || "")));
  }

  function highlight(name) {
    if (!graph) return;
    var set = related(name);
    svgs.forEach(function (svg) {
      svg.classList.add("is-muted");
      svg.querySelectorAll(".dbt-lineage-node").forEach(function (node) {
        var id = node.getAttribute("data-model");
        node.classList.toggle("is-lineage-focus", id === name);
        node.classList.toggle("is-lineage-related", !!set[id] && id !== name);
      });
      svg.querySelectorAll(".dbt-lineage-edge").forEach(function (edge) {
        var on = set[edge.getAttribute("data-from")] && set[edge.getAttribute("data-to")];
        edge.classList.toggle("is-lineage-related", !!on);
      });
    });
    document.querySelectorAll(".lineage-fallback").forEach(function (link) {
      var id = link.getAttribute("data-model");
      link.classList.toggle("is-lineage-focus", id === name);
      link.classList.toggle("is-lineage-related", !!set[id] && id !== name);
    });
    fill(name);
  }

  function clearHighlight() {
    svgs.forEach(function (svg) {
      svg.classList.remove("is-muted");
      svg.querySelectorAll(".is-lineage-focus, .is-lineage-related").forEach(function (el) {
        el.classList.remove("is-lineage-focus");
        el.classList.remove("is-lineage-related");
      });
    });
    document.querySelectorAll(".lineage-fallback").forEach(function (el) {
      el.classList.remove("is-lineage-focus");
      el.classList.remove("is-lineage-related");
    });
  }

  document.querySelectorAll(".dbt-lineage-node, .lineage-fallback").forEach(function (node) {
    node.addEventListener("click", function (event) {
      event.preventDefault();
      highlight(node.getAttribute("data-model"));
    });
  });
  var clearBtn = document.getElementById("dbt-lineage-clear");
  if (clearBtn) clearBtn.addEventListener("click", clearHighlight);

  var search = document.getElementById("dbt-model-search");
  var count = document.getElementById("dbt-filter-count");
  var layer = "all";
  var models = document.querySelectorAll(".dbt-model");

  function applyFilter() {
    var query = search ? search.value.toLowerCase().trim() : "";
    var shown = 0;
    models.forEach(function (row) {
      var blob = ((row.getAttribute("data-search") || "") + " " + (row.textContent || "")).toLowerCase();
      var rowLayer = row.getAttribute("data-layer") || "";
      var ok = (!query || blob.indexOf(query) !== -1) && (layer === "all" || rowLayer === layer);
      row.classList.toggle("is-filtered-out", !ok);
      if (ok) shown += 1;
    });
    if (count) count.textContent = "Showing " + shown + " of " + models.length + " models";
    svgs.forEach(function (svg) {
      svg.querySelectorAll(".dbt-lineage-node").forEach(function (node) {
        var id = node.getAttribute("data-model") || "";
        var nodeLayer = node.getAttribute("data-layer") || "";
        var match = document.getElementById("model-" + id);
        var blob = match
          ? ((match.getAttribute("data-search") || "") + " " + (match.textContent || "")).toLowerCase()
          : id.toLowerCase();
        var ok = (!query || blob.indexOf(query) !== -1) && (layer === "all" || nodeLayer === layer || nodeLayer === "site");
        node.style.display = ok ? "" : "none";
      });
    });
  }
  if (search) search.addEventListener("input", applyFilter);
  document.querySelectorAll(".layer-filters [data-layer]").forEach(function (button) {
    button.addEventListener("click", function () {
      layer = button.getAttribute("data-layer");
      document.querySelectorAll(".layer-filters [data-layer]").forEach(function (other) {
        other.setAttribute("aria-pressed", other === button ? "true" : "false");
      });
      applyFilter();
    });
  });
})();
