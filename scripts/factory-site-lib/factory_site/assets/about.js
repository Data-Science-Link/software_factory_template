/* About loop. The stage list in the HTML is the no-JS copy of this data. */
(function () {
  var root = document.getElementById("how-loop");
  var panel = document.getElementById("loop-stage-detail");
  var dataEl = document.getElementById("loop-stages-data");
  if (!root || !panel || !dataEl) return;
  var stages = [];
  try { stages = JSON.parse(dataEl.textContent || "[]"); } catch (e) { stages = []; }
  var byId = {};
  stages.forEach(function (stage) {
    if (stage && stage.id) byId[stage.id] = stage;
  });

  function add(tag, text) {
    var el = document.createElement(tag);
    el.textContent = text || "";
    return el;
  }

  function fill(stage) {
    panel.textContent = "";
    panel.appendChild(add("h3", stage.label));
    panel.appendChild(add("p", stage.summary));
    var list = document.createElement("dl");
    [["Who acts", stage.who], ["Produces", stage.produces], ["Guardrail", stage.guardrail], ["Typical cost", stage.cost]].forEach(function (pair) {
      list.appendChild(add("dt", pair[0]));
      list.appendChild(add("dd", pair[1]));
    });
    panel.appendChild(list);
  }

  function bits(selector) {
    return Array.prototype.slice.call(root.querySelectorAll(selector));
  }

  function shown(list) {
    return list.filter(function (node) { return node.getClientRects().length > 0; });
  }

  function select(id, focusNode) {
    if (!byId[id]) return;
    bits("[data-stage]").forEach(function (node) {
      var on = node.getAttribute("data-stage") === id;
      node.classList.toggle("is-selected", on);
      node.setAttribute("aria-pressed", on ? "true" : "false");
    });
    fill(byId[id]);
    if (focusNode) focusNode.focus();
  }

  function stageOf(node) {
    while (node && node !== root) {
      if (node.getAttribute && node.getAttribute("data-stage")) return node;
      node = node.parentNode;
    }
    return null;
  }

  root.addEventListener("click", function (event) {
    var node = stageOf(event.target);
    if (!node) return;
    select(node.getAttribute("data-stage"));
  });

  root.addEventListener("keydown", function (event) {
    var node = stageOf(event.target);
    if (!node) return;
    var key = event.key;
    if (key !== "ArrowRight" && key !== "ArrowLeft" && key !== "ArrowDown" && key !== "ArrowUp") return;
    var controls = shown(bits("[data-loop-control]"));
    if (!controls.length) controls = bits("[data-loop-control]");
    if (!controls.length) return;
    event.preventDefault();
    var id = node.getAttribute("data-stage");
    var index = 0;
    for (var i = 0; i < controls.length; i++) {
      if (controls[i].getAttribute("data-stage") === id) { index = i; break; }
    }
    var delta = key === "ArrowRight" || key === "ArrowDown" ? 1 : -1;
    var next = controls[(index + delta + controls.length) % controls.length];
    select(next.getAttribute("data-stage"), next);
  });

  if (stages.length) select(stages[0].id);
})();
