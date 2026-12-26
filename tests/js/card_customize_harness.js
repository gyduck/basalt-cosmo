// Module-level exercises of the card-customization logic (fork-line UI sync,
// extended for F8 edit mode).
//
// Driven under Node against the shipped card-customize.js factory with a
// hand-rolled DOM stub -- no browser involved. It verifies the layout rules
// (order normalisation, hidden-state flips), the serialised write queue,
// the edit-mode lifecycle (toggle state, per-card hide buttons, the
// explanation bar), the hardware-managed battery card, and the accent
// colour variable handling.
"use strict";

const fs = require("fs");
const path = require("path");

const webDir = process.argv[2] ? path.resolve(process.argv[2]) : null;
if (!webDir) {
  console.error("usage: node card_customize_harness.js <web-dir>");
  process.exit(2);
}
const mod = require(path.join(webDir, "card-customize.js"));

let failures = 0;
function check(name, condition) {
  if (condition) { console.log("ok   " + name); }
  else { failures += 1; console.log("FAIL " + name); }
}

// ---------------------------------------------------------------- DOM stub
function makeStyle() {
  // Direct property writes (style.display = ...) and setProperty/removeProperty
  // both land in the same store, mirroring a CSSStyleDeclaration.
  const store = {};
  return new Proxy(store, {
    get(target, prop) {
      if (prop === "setProperty") {
        return (key, value) => { store[key] = String(value); };
      }
      if (prop === "removeProperty") {
        return (key) => { delete store[key]; };
      }
      if (prop === "store") return store;
      return target[prop];
    },
    set(target, prop, value) { target[prop] = String(value); return true; },
  });
}

function makeElement(tag) {
  const el = {
    nodeType: 1,
    tagName: (tag || "div").toUpperCase(),
    attrs: {},
    children: [],
    parentElement: null,
    style: makeStyle(),
    className: "",
    hidden: false,
    value: "",
    type: "",
    listeners: {},
    setAttribute(name, value) { el.attrs[name] = String(value); },
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(el.attrs, name)
        ? el.attrs[name] : null;
    },
    hasAttribute(name) {
      return Object.prototype.hasOwnProperty.call(el.attrs, name);
    },
    appendChild(child) { child.parentElement = el; el.children.push(child); return child; },
    addEventListener(name, handler) {
      (el.listeners[name] = el.listeners[name] || []).push(handler);
    },
    dispatch(name, event) {
      (el.listeners[name] || []).forEach((handler) => {
        handler(event || { target: el });
      });
    },
  };
  el.classList = {
    add(name) {
      const parts = el.className.split(/\s+/).filter(Boolean);
      if (parts.indexOf(name) < 0) parts.push(name);
      el.className = parts.join(" ");
    },
    toggle(name, on) {
      const parts = el.className.split(/\s+/).filter(Boolean);
      const has = parts.indexOf(name) >= 0;
      if (on && !has) parts.push(name);
      if (!on && has) parts.splice(parts.indexOf(name), 1);
      el.className = parts.join(" ");
    },
    contains(name) {
      return el.className.split(/\s+/).indexOf(name) >= 0;
    },
  };
  let text = "";
  Object.defineProperty(el, "textContent", {
    get() { return text; },
    set(value) { text = String(value); if (value === "") el.children.length = 0; },
  });
  return el;
}

const EDIT_HINT = "\u7f16\u8f91\u6a21\u5f0f\uff1a\u957f\u6309\u5361\u7247\u53ef\u62d6\u62fd\u6392\u5e8f\uff0c" +
  "\u70b9 \u00d7 \u9690\u85cf\uff1b\u9690\u85cf\u7684\u5361\u7247\u5728\u5e95\u90e8\u62bd\u5c49\u8fd8\u539f\u3002";

const DEFAULT_IDS = ["cpu", "temp", "mem", "net"];
const cardElements = {};
DEFAULT_IDS.forEach((id) => {
  const card = makeElement("div");
  card.setAttribute("data-mc-card", id);
  cardElements[id] = card;
});
const documentStub = {
  documentElement: makeElement("html"),
  createElement: makeElement,
  querySelector(selector) {
    const match = /^\[data-mc-card="(.+)"\]$/.exec(selector);
    if (!match) throw new Error("unsupported selector " + selector);
    return cardElements[match[1]] || null;
  },
}

// ------------------------------------------------------------- board setup
let state = { order: ["net"], hidden: [] };
const writes = [];
function writeState(order, hidden) {
  return new Promise((resolve) => {
    setTimeout(() => {
      writes.push({ order: order.slice(), hidden: hidden.slice() });
      state = { order: order.slice(), hidden: hidden.slice() };
      resolve();
    }, 10);
  });
}
const boardHost = makeElement("div");
const gridHost = makeElement("div");
const toggleButton = makeElement("button");
const board = mod.createCardBoard({
  document: documentStub,
  cardIds: DEFAULT_IDS,
  readState() { return { order: state.order.slice(), hidden: state.hidden.slice() }; },
  writeState,
  labelFor(id) { return "card-" + id; },
  panelHost: boardHost,
  toggleButton,
  gridHost,
});

function hideButtonsOf(cardEl) {
  return (cardEl.children || []).filter(function (child) {
    return child.className === "mon-hide-btn";
  });
}

(async function main() {
  // ---- pure order rules -------------------------------------------------
  const normalized = board.orderFrom(["ghost", "mem", "mem", "cpu"]);

  check("orderFrom keeps known cards and appends missing ones in default order",
    JSON.stringify(normalized) === JSON.stringify(["mem", "cpu", "temp", "net"]));
  check("orderFrom of empty saved order is the default order",
    JSON.stringify(board.orderFrom([])) === JSON.stringify(DEFAULT_IDS));

  check("hiddenAfter adds on hide",
    JSON.stringify(board.hiddenAfter(["a"], "b", true)) === JSON.stringify(["a", "b"]));
  check("hiddenAfter removes on show",
    JSON.stringify(board.hiddenAfter(["a", "b"], "a", false)) === JSON.stringify(["b"]));
  check("hiddenAfter show of a visible card is a no-op",
    JSON.stringify(board.hiddenAfter(["a"], "b", false)) === JSON.stringify(["a"]));

  // ---- edit-mode lifecycle (F8) ------------------------------------------
  board.activate();
  board.activate();                    // second call must not double-bind
  // activate paints: every card grows exactly one hide button, and the
  // explanation bar exists (hidden until edit mode opens).
  check("activate creates one hide button per card",
    DEFAULT_IDS.every(function (id) { return hideButtonsOf(cardElements[id]).length === 1; }) &&
    hideButtonsOf(cardElements["cpu"])[0].getAttribute("data-mc-hide") === "cpu");
  check("the hide button carries the shared hide title",
    hideButtonsOf(cardElements["cpu"])[0].getAttribute("title") ===
    "\u9690\u85cf\u6b64\u5361\u7247");

  toggleButton.dispatch("click");
  check("toggle opens edit mode and relabels itself",
    boardHost.hidden === false && board.isEditOpen() === true &&
    toggleButton.textContent === "\u5b8c\u6210\u7f16\u8f91" &&
    toggleButton.classList.contains("is-editing"));
  check("edit mode marks the grid and renders the explanation bar",
    gridHost.classList.contains("is-editing") &&
    boardHost.children.length === 1 &&
    boardHost.children[0].className === "monitor-edit-hint-text" &&
    boardHost.children[0].textContent === EDIT_HINT);

  // ---- hide button click persists the hidden state -----------------------
  const hideButton = hideButtonsOf(cardElements["cpu"])[0];
  hideButton.dispatch("click");
  await new Promise((resolve) => setTimeout(resolve, 30));
  check("hide-button click hides the card through the persisted list",
    writes.length === 1 &&
    JSON.stringify(writes[0].hidden) === JSON.stringify(["cpu"]) &&
    cardElements["cpu"].style.store.display === "none");

  toggleButton.dispatch("click");
  check("toggle closes edit mode and restores the label",
    boardHost.hidden === true && board.isEditOpen() === false &&
    toggleButton.textContent === "\u81ea\u5b9a\u4e49\u5361\u7247" &&
    !toggleButton.classList.contains("is-editing") &&
    !gridHost.classList.contains("is-editing"));

  // ---- serialised mutations ----------------------------------------------
  // Two gestures faster than one round trip: the second must compute from
  // the state the first produced, never from the stale snapshot.
  const first = board.setCardHidden("mem", true);
  const second = board.setCardHidden("cpu", false);
  await Promise.all([first, second]);
  check("queued writes stay serialised and cumulative",
    writes.length === 3 &&
    JSON.stringify(writes[1].hidden) === JSON.stringify(["cpu", "mem"]) &&
    JSON.stringify(writes[2].hidden) === JSON.stringify(["mem"]));

  // ---- layout painting ----------------------------------------------------
  board.applyLayout();
  check("hidden card display set to none",
    cardElements["mem"].style.store.display === "none");
  // orderFrom(["net"]) is ["net", "cpu", "temp", "mem"]: the saved card
  // first, the missing ones appended in default order.
  check("visible cards keep their ordered positions",
    cardElements["net"].style.store.order === "0" &&
    cardElements["cpu"].style.store.order === "1" &&
    cardElements["temp"].style.store.order === "2" &&
    cardElements["mem"].style.store.order === "3");
  board.setCardHidden("mem", false);
  await new Promise((resolve) => setTimeout(resolve, 30));
  board.applyLayout();
  check("showing a card restores its display",
    cardElements["mem"].style.store.display === "");

  // ---- hardware-managed cards (F8: battery follows hardware) --------------
  // A hardware-managed card gets no hide button and its visibility follows
  // the hardware condition. The check runs on its own document stub so the
  // main board's hide buttons do not leak into it.
  let netGated = true;
  let gatedHidden = [];
  const gatedCards = {};
  ["cpu", "net"].forEach(function (id) {
    const card = makeElement("div");
    card.setAttribute("data-mc-card", id);
    gatedCards[id] = card;
  });
  const gatedDoc = {
    documentElement: makeElement("html"),
    createElement: makeElement,
    querySelector(selector) {
      const match = /^\[data-mc-card="(.+)"\]$/.exec(selector);
      if (!match) throw new Error("unsupported selector " + selector);
      return gatedCards[match[1]] || null;
    },
  };
  const gatedHost = makeElement("div");
  const gatedGrid = makeElement("div");
  const gatedBoard = mod.createCardBoard({
    document: gatedDoc,
    cardIds: ["cpu", "net"],
    readState() { return { order: [], hidden: gatedHidden.slice() }; },
    writeState() { return Promise.resolve(); },
    labelFor(id) { return "card-" + id; },
    panelHost: gatedHost,
    toggleButton: makeElement("button"),
    gridHost: gatedGrid,
    conditionFor(id) { return id !== "net" || !netGated; },
    hardwareManaged(id) { return id === "net"; },
  });
  gatedBoard.applyLayout();
  check("gated managed card hidden by the render layer with an empty hidden list",
    gatedCards["net"].style.store.display === "none" &&
    gatedCards["cpu"].style.store.display === "");
  gatedBoard.paintHideButtons();
  check("managed card grows no hide button while its peer does",
    hideButtonsOf(gatedCards["net"]).length === 0 &&
    hideButtonsOf(gatedCards["cpu"]).length === 1);
  netGated = false;
  gatedBoard.applyLayout();
  check("released gate restores the managed card to visibility",
    gatedCards["net"].style.store.display === "");
  // The hidden list cannot override the met hardware condition either:
  // hardware decides in both directions (F8-5 priority rule).
  gatedHidden = ["net"];
  gatedBoard.applyLayout();
  check("hidden list cannot override the met hardware condition",
    gatedCards["net"].style.store.display === "");

  // ---- long-press drag reordering (F8) ------------------------------------
  // A dedicated board with fixed card rectangles (one row of a grid) so the
  // insertion rule runs deterministically; the long-press threshold is
  // injected short so the state machine exercises on real timers.
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const DRAG_RECTS = {
    cpu: { left: 0, top: 0, width: 180, height: 130 },
    temp: { left: 200, top: 0, width: 180, height: 130 },
    mem: { left: 400, top: 0, width: 180, height: 130 },
    net: { left: 600, top: 0, width: 180, height: 130 },
  };
  const dragCards = {};
  Object.keys(DRAG_RECTS).forEach(function (id) {
    const card = makeElement("div");
    card.setAttribute("data-mc-card", id);
    dragCards[id] = card;
  });
  const dragDoc = {
    documentElement: makeElement("html"),
    createElement: makeElement,
    querySelector(selector) {
      const match = /^\[data-mc-card="(.+)"\]$/.exec(selector);
      if (!match) throw new Error("unsupported selector " + selector);
      return dragCards[match[1]] || null;
    },
  };
  let dragState = { order: [], hidden: [] };
  const dragWrites = [];
  const dragGrid = makeElement("div");
  const dragBoard = mod.createCardBoard({
    document: dragDoc,
    cardIds: ["cpu", "temp", "mem", "net"],
    readState() {
      return { order: dragState.order.slice(), hidden: dragState.hidden.slice() };
    },
    writeState(order, hidden) {
      dragWrites.push({ order: order.slice(), hidden: hidden.slice() });
      dragState = { order: order.slice(), hidden: hidden.slice() };
      return new Promise((resolve) => setTimeout(resolve, 10));
    },
    labelFor(id) { return "card-" + id; },
    panelHost: makeElement("div"),
    toggleButton: makeElement("button"),
    gridHost: dragGrid,
    cardRect(id) { return DRAG_RECTS[id] || null; },
    longPressMs: 40,
    moveThreshold: 6,
  });
  dragBoard.activate();
  dragBoard.setEditOpen(true);

  // Pure insertion/drop rules first.
  const pureRects = {
    a: { left: 0, top: 0, width: 100, height: 100 },
    b: { left: 100, top: 0, width: 100, height: 100 },
    c: { left: 200, top: 0, width: 100, height: 100 },
  };
  const pureLookup = function (id) { return pureRects[id] || null; };
  check("insertionIndex: pointer right of a midline inserts past it",
    dragBoard.insertionIndex(["a", "b", "c"], "a", 150, 50, pureLookup) === 1);
  check("insertionIndex: pointer left of a midline inserts before it",
    dragBoard.insertionIndex(["a", "b", "c"], "a", 120, 50, pureLookup) === 0);
  // The pointer above every row inserts before the first one: with "b"
  // removed from the sequence the insertion index is 0 (before "a").
  check("insertionIndex: pointer above a row inserts before it",
    dragBoard.insertionIndex(["a", "b", "c"], "b", 50, -10, pureLookup) === 0);
  check("insertionIndex: pointer below every row drops at the end",
    dragBoard.insertionIndex(["a", "b", "c"], "a", 50, 300, pureLookup) === 2);
  check("insertionIndex: zero-sized rects are skipped",
    dragBoard.insertionIndex(["a", "b"], "a", 50, 50, function () {
      return { left: 0, top: 0, width: 0, height: 0 };
    }) === 1);
  check("dropOrder reinserts the card at the clamped index",
    JSON.stringify(dragBoard.dropOrder(["a", "b", "c"], "a", 99)) ===
      JSON.stringify(["b", "c", "a"]) &&
    JSON.stringify(dragBoard.dropOrder(["a", "b", "c"], "c", -5)) ===
      JSON.stringify(["c", "a", "b"]));

  // Outside edit mode the pointer gesture does nothing.
  dragBoard.setEditOpen(false);
  dragBoard.pointerDown("cpu", 50, 50);
  await sleep(60);
  check("pointer gestures outside edit mode never start a drag",
    dragBoard.dragPhase() === "idle" && dragWrites.length === 0);
  dragBoard.setEditOpen(true);

  // Moving past the threshold before the long-press fires cancels: the
  // gesture was a click or a scroll.
  dragBoard.pointerDown("cpu", 50, 50);
  dragBoard.pointerMove(80, 50);          // 30px > the 6px threshold
  check("move past threshold before long-press cancels the pending drag",
    dragBoard.dragPhase() === "idle");
  await sleep(60);                        // past the long-press window
  check("a cancelled pending drag never starts after the threshold",
    dragBoard.dragPhase() === "idle");
  dragBoard.pointerUp();
  check("releasing a cancelled gesture writes nothing",
    dragWrites.length === 0);

  // Hold past the long-press: the drag starts, the card follows the pointer,
  // and the insertion target highlights.
  dragBoard.pointerDown("cpu", 50, 50);
  dragBoard.pointerMove(52, 51);          // micro-move, still pending
  await sleep(60);
  check("holding past the long-press starts the drag",
    dragBoard.dragPhase() === "dragging" &&
    dragGrid.classList.contains("is-dragging") &&
    dragCards["cpu"].classList.contains("is-drag"));
  dragBoard.pointerMove(450, 50);
  check("the dragged card follows the pointer",
    dragCards["cpu"].style.store.transform === "translate(400px,0px)");
  check("the insertion target highlights (mem would be displaced)",
    dragBoard.dragTargetIndex() === 1 &&
    dragCards["mem"].classList.contains("is-drop-target") &&
    !dragCards["temp"].classList.contains("is-drop-target"));

  // Release: the drop persists the new order through the write queue.
  dragBoard.pointerUp();
  await sleep(30);
  check("drop persists the reordered monitor_order",
    dragWrites.length === 1 &&
    JSON.stringify(dragWrites[0].order) ===
      JSON.stringify(["temp", "cpu", "mem", "net"]));
  check("the drag visuals clean up after the drop",
    dragBoard.dragPhase() === "idle" &&
    !dragGrid.classList.contains("is-dragging") &&
    !dragCards["cpu"].classList.contains("is-drag") &&
    dragCards["cpu"].style.store.transform === "" &&
    !dragCards["mem"].classList.contains("is-drop-target"));

  // The click the browser fires after a drop belongs to the gesture and
  // must not reach the hide button; the next click works as usual.
  const memHide = hideButtonsOf(dragCards["mem"])[0];
  memHide.dispatch("click");
  await sleep(30);
  check("the post-drop click is swallowed, nothing is hidden",
    dragWrites.length === 1 && dragState.hidden.length === 0);
  memHide.dispatch("click");
  await sleep(30);
  check("the following click hides the card as usual",
    dragWrites.length === 2 &&
    JSON.stringify(dragWrites[1].hidden) === JSON.stringify(["mem"]));

  // pointercancel aborts a running drag without writing.
  dragBoard.pointerDown("temp", 250, 50);
  await sleep(60);
  check("a further drag can start after cleanup",
    dragBoard.dragPhase() === "dragging");
  dragBoard.pointerCancel();
  check("pointercancel aborts the drag and cleans up",
    dragBoard.dragPhase() === "idle" &&
    !dragCards["temp"].classList.contains("is-drag") &&
    !dragGrid.classList.contains("is-dragging") &&
    dragWrites.length === 2);

  // Dropping a card where it already sits writes nothing.
  const writesBefore = dragWrites.length;
  dragBoard.pointerDown("cpu", 300, 50);
  await sleep(60);
  dragBoard.pointerMove(302, 51);
  check("the drop target resolves to the card's own position",
    dragBoard.dragPhase() === "dragging" &&
    dragBoard.dragTargetIndex() === 1);
  dragBoard.pointerUp();
  await sleep(30);
  check("a drop that changes nothing persists nothing",
    dragWrites.length === writesBefore);

  // ---- bottom drawer for hidden cards (F8) ----------------------------------
  // A dedicated board controls its own persisted hidden list; the drawer
  // must appear only while a user-hidden card exists, collect user-hidden
  // cards only (never the hardware-managed one), ignore the edit-mode
  // toggle, and restore cards on click.
  const drawerCards = {};
  ["alpha", "beta", "gamma"].forEach(function (id) {
    const card = makeElement("div");
    card.setAttribute("data-mc-card", id);
    drawerCards[id] = card;
  });
  const drawerDoc = {
    documentElement: makeElement("html"),
    createElement: makeElement,
    querySelector(selector) {
      const match = /^\[data-mc-card="(.+)"\]$/.exec(selector);
      if (!match) throw new Error("unsupported selector " + selector);
      return drawerCards[match[1]] || null;
    },
  };
  let drawerSaved = { order: [], hidden: [] };
  const drawerHostEl = makeElement("div");
  const drawerListEl = makeElement("div");
  const drawerBoard = mod.createCardBoard({
    document: drawerDoc,
    cardIds: ["alpha", "beta", "gamma"],
    readState() {
      return { order: drawerSaved.order.slice(), hidden: drawerSaved.hidden.slice() };
    },
    writeState(order, hidden) {
      drawerSaved = { order: order.slice(), hidden: hidden.slice() };
      return Promise.resolve();
    },
    labelFor(id) { return "name-" + id; },
    panelHost: makeElement("div"),
    toggleButton: makeElement("button"),
    gridHost: makeElement("div"),
    drawerHost: drawerHostEl,
    drawerListHost: drawerListEl,
    hardwareManaged(id) { return id === "beta"; },
  });
  drawerBoard.activate();
  check("drawer is absent while nothing is hidden",
    drawerHostEl.hidden === true && drawerListEl.children.length === 0);
  await drawerBoard.setCardHidden("alpha", true);
  check("hiding a card fills the drawer with name plus restore button",
    drawerHostEl.hidden === false && drawerListEl.children.length === 1 &&
    drawerListEl.children[0].children[0].textContent === "name-alpha" &&
    drawerListEl.children[0].children[1].textContent === "\u8fd8\u539f" &&
    drawerListEl.children[0].children[1].getAttribute("title") ===
      "\u8fd8\u539f\u6b64\u5361\u7247");
  // The edit-mode toggle never changes drawer visibility.
  drawerBoard.setEditOpen(true);
  check("opening edit mode leaves the drawer visible",
    drawerHostEl.hidden === false);
  drawerBoard.setEditOpen(false);
  check("closing edit mode leaves the drawer visible",
    drawerHostEl.hidden === false);
  // The restore click removes the card from the hidden list and shows it.
  drawerListEl.children[0].children[1].dispatch("click");
  await sleep(30);
  check("restore removes the card from monitor_hidden",
    JSON.stringify(drawerSaved.hidden) === JSON.stringify([]));
  check("the restored card reappears and the drawer empties away",
    drawerCards["alpha"].style.store.display === "" &&
    drawerHostEl.hidden === true && drawerListEl.children.length === 0);
  // Hardware-managed cards are never collected by the drawer.
  await drawerBoard.setCardHidden("beta", true);
  await drawerBoard.setCardHidden("gamma", true);
  check("the drawer collects user-hidden cards only",
    drawerListEl.children.length === 1 &&
    drawerListEl.children[0].children[0].textContent === "name-gamma");

  // ---- accent control ------------------------------------------------------
  check("shade removes the requested fraction of every channel",
    mod.shadeTowardBlack("#ffffff", 0.18) === "#d1d1d1" &&
    mod.shadeTowardBlack("#000000", 0.5) === "#000000" &&
    mod.shadeTowardBlack("#2563eb", 0.18) === "#1e51c1");

  let storedAccent = "";
  const accentHost = makeElement("div");
  let accentResolve = null;
  const accent = mod.createAccentControl({
    document: documentStub,
    readColor() { return storedAccent; },
    writeColor(color) {
      storedAccent = color;
      return new Promise((resolve) => { accentResolve = resolve; setTimeout(resolve, 5); });
    },
    presets: ["#16a34a", "#7c3aed"],
  });
  const rootStyle = documentStub.documentElement.style;
  storedAccent = "#2563eb";
  accent.apply();
  check("valid accent drives the four button variables",
    rootStyle.store["--btn-bg"] === "#2563eb" &&
    rootStyle.store["--btn-line"] === "#2563eb" &&
    rootStyle.store["--btn-bg-hover"] === "#1e51c1" &&
    rootStyle.store["--btn-fg"] === "#ffffff");
  storedAccent = "";
  accent.apply();
  check("empty accent removes the inline overrides",
    rootStyle.store["--btn-bg"] === undefined &&
    rootStyle.store["--btn-bg-hover"] === undefined &&
    rootStyle.store["--btn-fg"] === undefined);
  storedAccent = "not-a-colour";
  accent.apply();
  check("malformed accent is treated as theme default",
    rootStyle.store["--btn-bg"] === undefined);

  const picker = accent.buildRow(accentHost);
  check("accent row carries picker, swatches, reset and hint",
    picker && accentHost.children.length === 6 &&
    accentHost.children[1].type === "color");
  const swatch = accentHost.children[2];
  swatch.dispatch("click");
  await new Promise((resolve) => setTimeout(resolve, 20));
  check("swatch click persists the preset colour",
    storedAccent === "#16a34a" &&
    rootStyle.store["--btn-bg"] === "#16a34a");
  const resetButton = accentHost.children[4];
  resetButton.dispatch("click");
  await new Promise((resolve) => setTimeout(resolve, 20));
  check("reset persists the empty value and drops the overrides",
    storedAccent === "" &&
    rootStyle.store["--btn-bg"] === undefined);

  if (failures > 0) {
    console.log("CARD-CUSTOMIZE-FAILED " + failures);
    process.exit(1);
  }
  console.log("CARD-CUSTOMIZE-OK");
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
