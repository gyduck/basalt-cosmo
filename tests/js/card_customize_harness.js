// Module-level exercises of the card-customization logic (fork-line UI sync).
//
// Driven under Node against the shipped card-customize.js factory with a
// hand-rolled DOM stub -- no browser involved. It verifies the layout rules
// (order normalisation, neighbour swaps, hidden-state flips), the serialised
// write queue, the panel rendering, and the accent colour variable handling.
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
const toggleButton = makeElement("button");
const board = mod.createCardBoard({
  document: documentStub,
  cardIds: DEFAULT_IDS,
  readState() { return { order: state.order.slice(), hidden: state.hidden.slice() }; },
  writeState,
  labelFor(id) { return "card-" + id; },
  panelHost: boardHost,
  toggleButton,
});

(async function main() {
  // ---- pure order rules -------------------------------------------------
  const normalized = board.orderFrom(["ghost", "mem", "mem", "cpu"]);

  check("orderFrom keeps known cards and appends missing ones in default order",
    JSON.stringify(normalized) === JSON.stringify(["mem", "cpu", "temp", "net"]));
  check("orderFrom of empty saved order is the default order",
    JSON.stringify(board.orderFrom([])) === JSON.stringify(DEFAULT_IDS));

  const base = ["a", "b", "c"];
  check("shifted swaps with the neighbour above",
    JSON.stringify(board.shifted(base, "b", -1)) === JSON.stringify(["b", "a", "c"]));
  check("shifted swaps with the neighbour below",
    JSON.stringify(board.shifted(base, "b", 1)) === JSON.stringify(["a", "c", "b"]));
  check("shifted at the top edge is a no-op",
    JSON.stringify(board.shifted(base, "a", -1)) === JSON.stringify(base));
  check("shifted at the bottom edge is a no-op",
    JSON.stringify(board.shifted(base, "c", 1)) === JSON.stringify(base));

  check("hiddenAfter adds on hide",
    JSON.stringify(board.hiddenAfter(["a"], "b", true)) === JSON.stringify(["a", "b"]));
  check("hiddenAfter removes on show",
    JSON.stringify(board.hiddenAfter(["a", "b"], "a", false)) === JSON.stringify(["b"]));
  check("hiddenAfter show of a visible card is a no-op",
    JSON.stringify(board.hiddenAfter(["a"], "b", false)) === JSON.stringify(["a"]));

  // ---- panel lifecycle ----------------------------------------------------
  board.activate();
  board.activate();                    // second call must not double-bind
  toggleButton.dispatch("click");
  check("toggle opens the panel and relabels itself",

    boardHost.hidden === false && board.isPanelOpen() === true &&
    toggleButton.textContent === "\u6536\u8d77\u9762\u677f");
  check("panel lists every card in effective order",
    boardHost.children.length === 4 &&
    boardHost.children[0].children[0].textContent === "card-net" &&
    boardHost.children[1].children[0].textContent === "card-cpu");
  check("up button disabled on the first row, down on the last",
    boardHost.children[0].children[1].hasAttribute("disabled") &&
    !boardHost.children[1].children[1].hasAttribute("disabled") &&
    boardHost.children[3].children[2].hasAttribute("disabled"));

  // ---- serialised mutations ----------------------------------------------
  await board.moveCard("cpu", -1);     // net and cpu exchange places
  check("move up persists the swapped order",
    writes.length === 1 &&
    JSON.stringify(writes[0].order) === JSON.stringify(["cpu", "net", "temp", "mem"]));
  // Two gestures faster than one round trip: the second must compute from
  // the state the first produced, never from the stale snapshot.
  const first = board.moveCard("temp", 1);
  const second = board.setCardHidden("mem", true);
  await Promise.all([first, second]);
  check("queued writes stay serialised and cumulative",
    writes.length === 3 &&
    JSON.stringify(writes[1].order) === JSON.stringify(["cpu", "net", "mem", "temp"]) &&
    JSON.stringify(writes[1].hidden) === JSON.stringify([]) &&
    JSON.stringify(writes[2].order) === JSON.stringify(["cpu", "net", "mem", "temp"]) &&
    JSON.stringify(writes[2].hidden) === JSON.stringify(["mem"]));

  // ---- layout painting ----------------------------------------------------
  board.applyLayout();
  check("hidden card display set to none",
    cardElements["mem"].style.store.display === "none");
  check("visible cards keep their ordered positions",
    cardElements["cpu"].style.store.order === "0" &&
    cardElements["net"].style.store.order === "1" &&
    cardElements["mem"].style.store.order === "2" &&
    cardElements["temp"].style.store.order === "3");
  board.setCardHidden("mem", false);
  await new Promise((resolve) => setTimeout(resolve, 30));
  board.applyLayout();
  check("showing a card restores its display",
    cardElements["mem"].style.store.display === "");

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

  // ---- hardware-gated cards (F7: conditional battery card) ----------------
  // A gated card the condition rejects stays hidden at the render layer even
  // with an empty persisted hidden list, and its panel row exists but carries
  // the hardware badge with the hide/show toggle disabled.
  let netGated = true;
  const gatedHost = makeElement("div");
  const gatedBoard = mod.createCardBoard({
    document: documentStub,
    cardIds: ["cpu", "net"],
    readState() { return { order: [], hidden: [] }; },
    writeState() { return Promise.resolve(); },
    labelFor(id) { return "card-" + id; },
    panelHost: gatedHost,
    toggleButton: makeElement("button"),
    conditionFor(id) { return id !== "net" || !netGated; },
  });
  gatedBoard.applyLayout();
  check("gated card hidden by the render layer with an empty hidden list",
    cardElements["net"].style.store.display === "none" &&
    cardElements["cpu"].style.store.display === "");
  gatedBoard.renderPanel();
  const netRow = gatedHost.children[1];
  check("gated panel row carries the label and the hardware badge",
    netRow.children[0].textContent === "card-net" &&
    netRow.children[1].className === "monitor-panel-cond" &&
    netRow.children[1].textContent === "\u786c\u4ef6\u6761\u4ef6");
  check("gated row disables the hide/show toggle but keeps reordering",
    !netRow.children[2].hasAttribute("disabled") &&
    netRow.children[3].hasAttribute("disabled") &&
    netRow.children[4].hasAttribute("disabled"));
  netGated = false;
  gatedBoard.applyLayout();
  check("released gate restores the card to user control",
    cardElements["net"].style.store.display === "");
  gatedBoard.renderPanel();
  const netRowOpen = gatedHost.children[1];
  check("released row drops the badge and re-enables the toggle",
    netRowOpen.children.length === 4 &&
    netRowOpen.children[1].className === "monitor-panel-btn" &&
    !netRowOpen.children[3].hasAttribute("disabled"));

  if (failures > 0) {
    console.log("CARD-CUSTOMIZE-FAILED " + failures);
    process.exit(1);
  }
  console.log("CARD-CUSTOMIZE-OK");
})().catch((error) => {
  console.error(error);
  process.exit(1);
});