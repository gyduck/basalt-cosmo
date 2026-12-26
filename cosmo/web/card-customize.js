// Interface customization for the monitor page and the button colour (spec
// section 3): a card board that hides, shows and re-orders the nine monitor
// cards, and an accent control that drives the button colour variables.
//
// The behaviour contract: order and hidden state live in the persisted
// settings (monitor_order / monitor_hidden), the effective order always
// covers every known card exactly once, and writes are serialised so that
// two quick gestures can never compute from stale state and clobber each
// other.
//
// Both factories are injectable -- the page supplies window/document plus
// read/write callbacks, the Node harness supplies stubs -- which is how the
// layout and panel logic is exercised at module level without a browser.
function shadeTowardBlack(hex, amount) {
  // Remove `amount` (0..1) of every colour channel; used to derive the
  // hover shade from a custom button colour.
  var value = parseInt(hex.slice(1), 16);
  var channels = [(value >> 16) & 255, (value >> 8) & 255, value & 255];
  var out = "#";
  for (var i = 0; i < 3; i++) {
    var kept = Math.max(0, Math.min(255, Math.round(channels[i] * (1 - amount))));
    out += (kept + 0x100).toString(16).slice(1);
  }
  return out;
}

var HOVER_SHRINK = 0.18;          // hover shade = colour dimmed by this much
var ACCENT_VARIABLES = ["--btn-bg", "--btn-line", "--btn-bg-hover", "--btn-fg"];
var HEX_COLOR = /^#[0-9a-fA-F]{6}$/;

// --------------------------------------------------------------------------
// Monitor card board: panel with per-card show/hide and up/down moves.
function createCardBoard(env) {
  "use strict";
  var doc = env.document;
  var cardIds = env.cardIds;            // default order, one entry per card
  var readState = env.readState;         // () -> { order: [], hidden: [] }
  var writeState = env.writeState;       // (order, hidden) -> Promise
  var labelFor = env.labelFor || function (id) { return id; };
  var panelHost = env.panelHost || null;
  var toggleButton = env.toggleButton || null;
  var conditionFor = env.conditionFor || null; // (id) -> bool, hardware gate

  // ---- pure layout rules (the Node harness exercises these directly) ----
  function orderFrom(saved) {
    // Keep the saved sequence for cards that still exist, then append every
    // missing card in default order: the result covers each card once.
    var sequence = [];
    var known = saved || [];
    for (var i = 0; i < known.length; i++) {
      if (cardIds.indexOf(known[i]) >= 0 && sequence.indexOf(known[i]) < 0) {
        sequence.push(known[i]);
      }
    }
    for (var j = 0; j < cardIds.length; j++) {
      if (sequence.indexOf(cardIds[j]) < 0) sequence.push(cardIds[j]);
    }
    return sequence;
  }

  function effectiveOrder() {
    return orderFrom((readState() || {}).order);
  }

  function shifted(order, id, direction) {
    // Exchange the card with its neighbour; a no-op at either end.
    var index = order.indexOf(id);
    var target = index + direction;
    if (index < 0 || target < 0 || target >= order.length) return order;
    var next = order.slice();
    next[index] = order[target];
    next[target] = id;
    return next;
  }

  function hiddenAfter(hidden, id, makeHidden) {
    var present = (hidden || []).indexOf(id) >= 0;
    if (makeHidden && !present) return hidden.concat([id]);
    if (!makeHidden && present) {
      return hidden.filter(function (entry) { return entry !== id; });
    }
    return (hidden || []).slice();
  }

  function conditionMet(id) {
    // A card without a gate is always condition-met; a gated card reports
    // whether its hardware (e.g. the battery) is actually present.
    return !conditionFor || !!conditionFor(id);
  }

  // ---- serialised persistence -------------------------------------------
  // Every mutation waits for the previous write to land, then recomputes
  // from the state that write produced.
  var saveTail = Promise.resolve();
  function commit(mutate) {
    var job = saveTail.then(function () {
      var state = readState() || {};
      var outcome = mutate(orderFrom(state.order),
                           (state.hidden || []).slice());
      return writeState(outcome.order, outcome.hidden).then(function () {
        paint();
      });
    });
    saveTail = job.catch(function () { /* a failed write must not wedge */ });
    return job;
  }

  function moveCard(id, direction) {
    return commit(function (order, hidden) {
      return { order: shifted(order, id, direction), hidden: hidden };
    });
  }

  function setCardHidden(id, makeHidden) {
    return commit(function (order, hidden) {
      return { order: order, hidden: hiddenAfter(hidden, id, makeHidden) };
    });
  }

  // ---- DOM painting ------------------------------------------------------
  function paint() {
    applyLayout();
    renderPanel();
  }

  function applyLayout() {
    var state = readState() || {};
    var order = orderFrom(state.order);
    var hidden = state.hidden || [];
    for (var i = 0; i < order.length; i++) {
      var card = doc.querySelector('[data-mc-card="' + order[i] + '"]');
      if (!card || !card.style) continue;
      card.style.order = String(i);
      // A hardware-gated card the condition rejects stays hidden at the
      // render layer no matter what the persisted hidden list says.
      var off = hidden.indexOf(order[i]) >= 0 || !conditionMet(order[i]);
      card.style.display = off ? "none" : "";
    }
  }

  function panelButton(text, title, handler, disabled) {
    var button = doc.createElement("button");
    button.type = "button";
    button.className = "monitor-panel-btn";
    button.textContent = text;
    if (title) button.setAttribute("title", title);
    if (disabled) button.setAttribute("disabled", "disabled");
    button.addEventListener("click", function (event) {
      if (button.hasAttribute && button.hasAttribute("disabled")) return;
      handler(event);
    });
    return button;
  }

  function renderPanel() {
    if (!panelHost) return;
    panelHost.textContent = "";
    var state = readState() || {};
    var order = orderFrom(state.order);
    var hidden = state.hidden || [];
    for (var i = 0; i < order.length; i++) {
      (function (id, index) {
        var row = doc.createElement("div");
        row.className = "monitor-panel-row";
        var isHidden = hidden.indexOf(id) >= 0;
        var gated = !conditionMet(id);
        if (isHidden && row.classList) row.classList.add("is-off");
        if (gated && row.classList) row.classList.add("is-gated");
        var label = doc.createElement("span");
        label.className = "monitor-panel-label";
        label.textContent = labelFor(id);
        row.appendChild(label);
        if (gated) {
          // The row exists but is annotated: this card follows hardware,
          // not the user's hidden list.
          var badge = doc.createElement("span");
          badge.className = "monitor-panel-cond";
          badge.textContent = "\u786c\u4ef6\u6761\u4ef6";   // 硬件条件
          row.appendChild(badge);
        }
        row.appendChild(panelButton("\u2191", "\u4e0a\u79fb", function () {
          moveCard(id, -1);
        }, index === 0));
        row.appendChild(panelButton("\u2193", "\u4e0b\u79fb", function () {
          moveCard(id, 1);
        }, index === order.length - 1));
        row.appendChild(panelButton(isHidden ? "\u663e\u793a" : "\u9690\u85cf",
          isHidden ? "\u663e\u793a\u6b64\u5361\u7247" : "\u9690\u85cf\u6b64\u5361\u7247",
          function () { setCardHidden(id, !isHidden); }, gated));
        panelHost.appendChild(row);
      })(order[i], i);
    }
  }

  // ---- panel open/close ---------------------------------------------------
  var panelOpen = false;
  function setPanelOpen(open) {
    panelOpen = !!open;
    if (panelHost && panelHost.hidden !== undefined) {
      panelHost.hidden = !panelOpen;
    }
    if (toggleButton) {
      toggleButton.textContent = panelOpen
        ? "\u6536\u8d77\u9762\u677f"          // 收起面板
        : "\u81ea\u5b9a\u4e49\u5361\u7247";    // 自定义卡片
    }
    if (panelOpen) renderPanel();
  }

  function bindToggle() {
    if (!toggleButton) return;
    toggleButton.addEventListener("click", function () {
      setPanelOpen(!panelOpen);
    });
  }

  var activated = false;
  function activate() {
    // Idempotent: the page calls this again when persisted settings arrive;
    // only the first call wires the toggle, later calls just repaint.
    if (activated) { paint(); return; }
    activated = true;
    bindToggle();
    paint();
  }

  return {
    orderFrom: orderFrom,
    shifted: shifted,
    hiddenAfter: hiddenAfter,
    conditionMet: conditionMet,
    effectiveOrder: effectiveOrder,
    applyLayout: applyLayout,
    renderPanel: renderPanel,
    moveCard: moveCard,
    setCardHidden: setCardHidden,
    setPanelOpen: setPanelOpen,
    bindToggle: bindToggle,
    activate: activate,
    isPanelOpen: function () { return panelOpen; },
  };
}

// --------------------------------------------------------------------------
// Accent control: picker + preset swatches + reset, driving the button
// colour variables. An empty stored value means "theme default"; the inline
// variables are then removed and the theme palette shows through.
function createAccentControl(env) {
  "use strict";
  var doc = env.document;
  var readColor = env.readColor;          // () -> stored string
  var writeColor = env.writeColor;        // (color) -> Promise
  var presets = env.presets || [];
  var hintHost = env.hintHost || null;    // element carrying the state text

  function storedColor() {
    var raw = String(readColor() == null ? "" : readColor()).trim();
    return HEX_COLOR.test(raw) ? raw : "";
  }

  function pushVariables(color) {
    var root = doc.documentElement;
    if (!root || !root.style) return;
    root.style.setProperty("--btn-bg", color);
    root.style.setProperty("--btn-line", color);
    root.style.setProperty("--btn-bg-hover",
      shadeTowardBlack(color, HOVER_SHRINK));
    root.style.setProperty("--btn-fg", "#ffffff");
  }

  function dropVariables() {
    var root = doc.documentElement;
    if (!root || !root.style) return;
    for (var i = 0; i < ACCENT_VARIABLES.length; i++) {
      root.style.removeProperty(ACCENT_VARIABLES[i]);
    }
  }

  function apply() {
    var color = storedColor();
    if (color) pushVariables(color); else dropVariables();
    renderHint(color);
    return color;
  }

  function renderHint(color) {
    if (!hintHost) return;
    hintHost.textContent = "";
    var prefix = doc.createElement("span");
    prefix.textContent = color ? "\u81ea\u5b9a\u4e49" : "\u4e3b\u9898\u9ed8\u8ba4\u84dd";
    // 自定义 / 主题默认蓝
    hintHost.appendChild(prefix);
    if (color) {
      var value = doc.createElement("span");
      value.setAttribute("data-no-translate", "");
      value.textContent = " " + color;
      hintHost.appendChild(value);
    }
  }

  function persist(color) {
    if (color) pushVariables(color);      // immediate visual feedback
    else dropVariables();
    return Promise.resolve(writeColor(color)).then(function () {
      apply();
    }).catch(function () {
      apply();                            // resync from the store on failure
    });
  }

  var syncPicker = null;
  function buildRow(host) {
    if (!host) return null;
    var label = doc.createElement("span");
    label.className = "accent-label";
    label.textContent = "\u6309\u94ae\u989c\u8272";      // 按钮颜色
    host.appendChild(label);
    var picker = doc.createElement("input");
    picker.type = "color";
    picker.className = "accent-picker";
    var current = storedColor();
    picker.value = current || "#2563eb";
    picker.addEventListener("input", function () { persist(picker.value); });
    host.appendChild(picker);
    for (var i = 0; i < presets.length; i++) {
      (function (color) {
        var swatch = doc.createElement("button");
        swatch.type = "button";
        swatch.className = "accent-swatch";
        swatch.style.background = color;
        swatch.setAttribute("title", color);
        swatch.setAttribute("data-no-translate", "");
        swatch.addEventListener("click", function () {
          picker.value = color;
          persist(color);
        });
        host.appendChild(swatch);
      })(presets[i]);
    }
    var reset = doc.createElement("button");
    reset.type = "button";
    reset.className = "accent-reset";
    reset.textContent = "\u4e3b\u9898\u9ed8\u8ba4";      // 主题默认
    reset.addEventListener("click", function () { persist(""); });
    host.appendChild(reset);
    syncPicker = function () {
      var stored = storedColor();
      picker.value = stored || "#2563eb";
    };
    if (!hintHost) {
      hintHost = doc.createElement("span");
      hintHost.className = "accent-hint";
      host.appendChild(hintHost);
    }
    apply();
    return picker;
  }

  return {
    storedColor: storedColor,
    apply: apply,
    persist: persist,
    buildRow: buildRow,
    syncPicker: function () { if (syncPicker) syncPicker(); },
  };
}

(function () {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;   // Node harness context: factories arrive via module.exports
  }
  window.CosmoCardCustomize = {
    shadeTowardBlack: shadeTowardBlack,
    createCardBoard: createCardBoard,
    createAccentControl: createAccentControl,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    shadeTowardBlack: shadeTowardBlack,
    createCardBoard: createCardBoard,
    createAccentControl: createAccentControl,
  };
}
