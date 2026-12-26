// Module-level exercises of the console observer's pure logic (F4).
//
// Driven under Node through the factory that i18n.js exposes, against a
// hand-rolled DOM stub -- no browser involved. The fixture directory holds
// dict.json (the exact object /i18n-data.js serves, parsed back by the
// Python test) and expected.json (every (locale, source) pair the Python
// translate() computes), so the browser-side rules and the Python-side
// dictionaries are verified against each other.
"use strict";

const fs = require("fs");
const path = require("path");

const fixtureDir = path.resolve(process.argv[2] || "");
const webDir = path.resolve(process.argv[3] || "");
if (!process.argv[2] || !process.argv[3]) {
  console.error("usage: node observer_harness.js <fixture-dir> <web-dir>");
  process.exit(2);
}
const dict = JSON.parse(
    fs.readFileSync(path.join(fixtureDir, "dict.json"), "utf-8"));
const expected = JSON.parse(
    fs.readFileSync(path.join(fixtureDir, "expected.json"), "utf-8"));
const i18nModule = require(path.join(webDir, "i18n.js"));

// ---------------------------------------------------------------- DOM stub
function textNode(value, parent) {
  return { nodeType: 3, nodeValue: value, parentElement: parent || null };
}

function elementNode(tag) {
  return {
    nodeType: 1,
    tagName: tag,
    attrs: {},
    children: [],
    parentElement: null,
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name)
        ? this.attrs[name] : null;
    },
    setAttribute(name, value) {
      this.attrs[name] = String(value);
    },
    closest(selector) {
      if (selector !== "[data-no-translate]") {
        throw new Error("unsupported selector " + selector);
      }
      let cursor = this;
      while (cursor) {
        if (cursor.nodeType === 1 &&
            Object.prototype.hasOwnProperty.call(cursor.attrs,
                                           "data-no-translate")) {
          return cursor;
        }
        cursor = cursor.parentElement;
      }
      return null;
    },
  };
}

function appendText(parent, value) {
  const node = textNode(value, parent);
  parent.children.push(node);
  return node;
}

function appendElement(parent, tag) {
  const el = elementNode(tag);
  el.parentElement = parent;
  parent.children.push(el);
  return el;
}

function collectTextNodes(root) {
  const out = [];
  (function walk(node) {
    if (node.nodeType === 3) { out.push(node); return; }
    for (const child of node.children || []) walk(child);
  })(root);
  return out;
}

// mirrors the DOM rule: an element walker rooted at a node yields that
// node's descendant elements, never the root itself.
function collectElementNodes(root) {
  const out = [];
  (function walk(node) {
    for (const child of node.children || []) {
      if (child.nodeType === 1) out.push(child);
      walk(child);
    }
  })(root);
  return out;
}

const body = elementNode("body");
const documentElement = elementNode("html");
const fakeDocument = {
  body,
  documentElement,
  createTreeWalker(root, whatToShow) {
    let nodes;
    if (whatToShow === 4) {
      nodes = collectTextNodes(root);
    } else if (whatToShow === 1) {
      nodes = collectElementNodes(root);
    } else {
      throw new Error("unexpected whatToShow " + whatToShow);
    }
    let index = -1;
    return {
      get currentNode() { return index >= 0 ? nodes[index] : null; },
      nextNode() {
        index += 1;
        return index < nodes.length;
      },
    };
  },
};

const observed = [];
function FakeMutationObserver(callback) {
  this.callback = callback;
  observed.push(this);
}
FakeMutationObserver.prototype.observe = function (target, options) {
  this.target = target;
  this.options = options;
};

const fakeWindow = { TEPHRA_I18N: dict };
const api = i18nModule.createTephraI18n({
  window: fakeWindow,
  document: fakeDocument,
  MutationObserver: FakeMutationObserver,
  NodeFilter: { SHOW_TEXT: 4, SHOW_ELEMENT: 1 },
});

let failures = 0;
function check(label, condition) {
  if (condition) return;
  failures += 1;
  console.error("FAIL: " + label);
}

// ------------------------------------------------- 1. pure translate rules
check("source locale is identity",
      api.translate("总览", "zh-CN") === "总览");
check("unknown locale keeps source",
      api.translate("总览", "zz") === "总览");
check("missing entry keeps source",
      api.translate("no such copy anywhere", "en") ===
      "no such copy anywhere");
check("missing dictionary keeps source",
      api.translate("总览", "de") === "总览");

// every served pair translates exactly as the Python side computed
for (const locale of Object.keys(expected)) {
  for (const sourceText of Object.keys(expected[locale])) {
    check("translate(" + locale + ", " + JSON.stringify(sourceText) + ")",
          api.translate(sourceText, locale) === expected[locale][sourceText]);
  }
}

// round-trip stability through the JS logic: source -> locale -> source
for (const locale of Object.keys(dict)) {
  const reverse = {};
  for (const key of Object.keys(dict[locale])) {
    reverse[dict[locale][key]] = key;
  }
  for (const key of Object.keys(dict[locale])) {
    const forward = api.translate(key, locale);
    check("roundtrip " + locale + " " + JSON.stringify(key),
          reverse[forward] === key);
  }
}

// ------------------------------------------------ 2. observer on a fake DOM
api.start();
check("observer attached to body",
      observed.length === 1 && observed[0].target === body);

const heading = appendText(body, "总览");
const label = appendText(body, "温度");
const section = appendElement(body, "section");
const chatBody = appendElement(section, "div");
chatBody.attrs["data-no-translate"] = "";
const chatText = appendText(chatBody, "温度");   // same string, must stay
const placeholderHost = appendElement(body, "input");
placeholderHost.attrs["placeholder"] = "密码";

const snapshot = collectTextNodes(body).map((node) => [node, node.nodeValue]);
const placeholderBefore = placeholderHost.getAttribute("placeholder");

api.apply("en");
check("heading translated", heading.nodeValue === dict.en["总览"]);
check("label translated", label.nodeValue === dict.en["温度"]);
check("verbatim data untouched", chatText.nodeValue === "温度");
check("placeholder translated",
      placeholderHost.getAttribute("placeholder") ===
      dict.en[placeholderBefore]);
check("html lang attribute",
      documentElement.getAttribute("lang") === "en");

api.apply("zh-CN");
let restored = true;
for (const [node, value] of snapshot) {
  if (node.nodeValue !== value) restored = false;
}
check("round-trip restores every node exactly", restored);
check("placeholder restored",
      placeholderHost.getAttribute("placeholder") === placeholderBefore);
check("html lang attribute back",
      documentElement.getAttribute("lang") === "zh-CN");

// ------------------------------------------- 3. loop guard on live records
api.apply("en");
const observer = observed[0];
// our own write is echoed back as a characterData record: the guard must
// recognise the expected translation and leave it alone.
heading.nodeValue = dict.en["总览"];
observer.callback([{ type: "characterData", target: heading }]);
check("guard keeps a value that already matches",
      heading.nodeValue === dict.en["总览"]);
// a stale value (e.g. a language switch raced a write) gets re-translated.
heading.nodeValue = "总览";
observer.callback([{ type: "characterData", target: heading }]);
check("guard repairs a stale value",
      heading.nodeValue === dict.en["总览"]);

// ------------------------------------------ 4. new text keeps being handled
api.apply("en");
const fresh = appendText(body, "刷新");
observer.callback([{ type: "childList", addedNodes: [fresh],
                     removedNodes: [], target: body }]);
check("new text translated by the observer",
      fresh.nodeValue === dict.en["刷新"]);
api.apply("zh-CN");
check("new text restored on switch back", fresh.nodeValue === "刷新");

// ------------------------------------------------ 5. rememberSource rule
const dynamic = appendText(body, "空闲");
api.rememberSource(dynamic, "已加载");
api.apply("en");
check("remembered source drives translation",
      dynamic.nodeValue === dict.en["已加载"]);
api.apply("zh-CN");
check("remembered source restores", dynamic.nodeValue === "已加载");

if (failures) {
  console.error(failures + " check(s) failed");
  process.exit(1);
}
console.log("OBSERVER-OK");
