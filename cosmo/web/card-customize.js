// Interface customization for the monitor page and the button colour (spec
// section 3): a card board that runs the monitor page in edit mode (per-card
// hide buttons and an explanation bar), and an accent control that drives
// the button colour variables.
//
// The behaviour contract (spec section 3, "card customisation = edit mode"):
// order and hidden state live in the persisted settings (monitor_order /
// monitor_hidden), the effective order always covers every known card exactly
// once, and writes are serialised so that two quick gestures can never
// compute from stale state and clobber each other. The "Customise cards"
// button toggles edit mode; in edit mode every card carries a top-left hide
// button, hardware-managed cards (the battery) follow their hardware
// condition instead of user control, and the old panel rows are replaced by
// the explanation bar.
//
// Both factories are injectable -- the page supplies window/document plus
// read/write callbacks, the Node harness supplies stubs -- which is how the
// layout and edit-mode logic is exercised at module level without a browser.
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
// Monitor card board: edit mode with per-card hide buttons.
function createCardBoard(env) {
  "use strict";
  var doc = env.document;
  var cardIds = env.cardIds;            // default order, one entry per card
  var readState = env.readState;         // () -> { order: [], hidden: [] }
  var writeState = env.writeState;       // (order, hidden) -> Promise
  var labelFor = env.labelFor || function (id) { return id; };
  var panelHost = env.panelHost || null;     // edit-mode explanation bar
  var toggleButton = env.toggleButton || null;
  var gridHost = env.gridHost || null;       // carries the is-editing class
  var conditionFor = env.conditionFor || null; // (id) -> bool, hardware gate
  var hardwareManaged = env.hardwareManaged || null; // (id) -> bool

  // Edit-mode copy lives here so the dictionaries can pin every string.
  var LABEL_EDIT = "\u81ea\u5b9a\u4e49\u5361\u7247";   // 自定义卡片
  var LABEL_DONE = "\u5b8c\u6210\u7f16\u8f91";         // 完成编辑
  var EDIT_HINT = "\u7f16\u8f91\u6a21\u5f0f\uff1a\u957f\u6309\u5361\u7247\u53ef\u62d6\u62fd\u6392\u5e8f\uff0c" +
    "\u70b9 \u00d7 \u9690\u85cf\uff1b\u9690\u85cf\u7684\u5361\u7247\u5728\u5e95\u90e8\u62bd\u5c49\u8fd8\u539f\u3002";
  // 编辑模式：长按卡片可拖拽排序，点 × 隐藏；隐藏的卡片在底部抽屉还原。
  var HIDE_TITLE = "\u9690\u85cf\u6b64\u5361\u7247";   // 隐藏此卡片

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

  function isManaged(id) {
    // Hardware-managed cards (the battery) follow their hardware condition;
    // the user's hidden list never overrides that, and no hide button is
    // offered for them (spec section 3: the hardware gate outranks user
    // control and the drawer does not collect the card either).
    return !!hardwareManaged && !!hardwareManaged(id);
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

  function setCardHidden(id, makeHidden) {
    return commit(function (order, hidden) {
      return { order: order, hidden: hiddenAfter(hidden, id, makeHidden) };
    });
  }

  // ---- DOM painting ------------------------------------------------------
  function paint() {
    applyLayout();
    renderHint();
    paintHideButtons();
  }

  function cardElement(id) {
    return doc.querySelector('[data-mc-card="' + id + '"]');
  }

  function applyLayout() {
    var state = readState() || {};
    var order = orderFrom(state.order);
    var hidden = state.hidden || [];
    for (var i = 0; i < order.length; i++) {
      var card = cardElement(order[i]);
      if (!card || !card.style) continue;
      card.style.order = String(i);
      // A hardware-gated card the condition rejects stays hidden at the
      // render layer no matter what the persisted hidden list says.
      var off = hidden.indexOf(order[i]) >= 0 || !conditionMet(order[i]);
      card.style.display = off ? "none" : "";
    }
  }

  // ---- per-card hide buttons (shown only in edit mode) --------------------
  function ensureHideButton(id) {
    var card = cardElement(id);
    if (!card) return null;
    var children = card.children || [];
    for (var i = 0; i < children.length; i++) {
      if (children[i].getAttribute &&
          children[i].getAttribute("data-mc-hide") === id) {
        return children[i];
      }
    }
    var button = doc.createElement("button");
    button.type = "button";
    button.className = "mon-hide-btn";
    button.setAttribute("data-mc-hide", id);
    button.setAttribute("title", HIDE_TITLE);
    button.textContent = "\u00d7";                    // ×
    button.addEventListener("click", function () {
      setCardHidden(id, true);
    });
    card.appendChild(button);
    return button;
  }

  function paintHideButtons() {
    // One hide button per card; hardware-managed cards get none. Visibility
    // is CSS-driven: the buttons show only while the grid carries is-editing.
    for (var i = 0; i < cardIds.length; i++) {
      if (isManaged(cardIds[i])) continue;
      ensureHideButton(cardIds[i]);
    }
  }

  // ---- edit mode -----------------------------------------------------------
  function renderHint() {
    if (!panelHost) return;
    panelHost.textContent = "";
    var hint = doc.createElement("span");
    hint.className = "monitor-edit-hint-text";
    hint.textContent = EDIT_HINT;
    panelHost.appendChild(hint);
  }

  var editOpen = false;
  function setEditOpen(open) {
    editOpen = !!open;
    if (toggleButton) {
      // The button carries its state visually: label swap plus a class the
      // stylesheet renders as the active (editing) button style.
      toggleButton.textContent = editOpen ? LABEL_DONE : LABEL_EDIT;
      if (toggleButton.classList) {
        toggleButton.classList.toggle("is-editing", editOpen);
      }
    }
    if (gridHost && gridHost.classList) {
      gridHost.classList.toggle("is-editing", editOpen);
    }
    if (panelHost && panelHost.hidden !== undefined) {
      panelHost.hidden = !editOpen;
    }
    if (editOpen) renderHint();
  }

  function bindToggle() {
    if (!toggleButton) return;
    toggleButton.addEventListener("click", function () {
      setEditOpen(!editOpen);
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
    hiddenAfter: hiddenAfter,
    conditionMet: conditionMet,
    isManaged: isManaged,
    effectiveOrder: effectiveOrder,
    applyLayout: applyLayout,
    renderHint: renderHint,
    paintHideButtons: paintHideButtons,
    setCardHidden: setCardHidden,
    setEditOpen: setEditOpen,
    bindToggle: bindToggle,
    activate: activate,
    isEditOpen: function () { return editOpen; },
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
