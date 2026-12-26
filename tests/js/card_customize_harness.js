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
    readState() { return { order: [], hidden: [] }; },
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
