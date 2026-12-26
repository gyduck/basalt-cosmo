// Module-level exercises of the console controller's render functions (F7).
//
// Driven under Node against the shipped app.js with a hand-rolled DOM stub --
// no browser involved. The stub is generated from the real index.html (every
// id= becomes a stub element), so the render functions run against the same
// element ids the browser would provide, and boot() stays deferred because
// the stub reports readyState "loading". It verifies the hardware-
// conditional battery card (render-layer hide, percent/charge/AC copy), the
// peak labels in the card feet, the prefill-speed statistic on the run
// page, the live overview hardware card, and the GPU memory foot with the
// temperature source annotation.
"use strict";

const fs = require("fs");
const path = require("path");

const webDir = process.argv[2] ? path.resolve(process.argv[2]) : null;
if (!webDir) {
  console.error("usage: node console_render_harness.js <web-dir>");
  process.exit(2);
}

let failures = 0;
function check(name, condition) {
  if (condition) { console.log("ok   " + name); }
  else { failures += 1; console.log("FAIL " + name); }
}

// ---------------------------------------------------------------- DOM stub
function makeStyle() {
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
    appendChild(child) {
      child.parentElement = el; el.children.push(child); return child;
    },
    removeChild(child) {
      const at = el.children.indexOf(child);
      if (at >= 0) el.children.splice(at, 1);
      return child;
    },
    addEventListener(name, handler) {
      (el.listeners[name] = el.listeners[name] || []).push(handler);
    },
    dispatch(name, event) {
      (el.listeners[name] || []).forEach((handler) => {
        handler(event || { target: el });
      });
    },
    closest() { return null; },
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

// Concatenate an element's own text with every descendant's text (the stub's
// textContent getter only holds the element's own string).
function textOf(el) {
  if (!el) return "";
  let out = el.textContent || "";
  const children = el.children || [];
  for (let i = 0; i < children.length; i++) out += textOf(children[i]);
  return out;
}

// Build the stub from the real page: every id= becomes an element, and every
// data-mc-card= becomes a queryable card element.
const html = fs.readFileSync(path.join(webDir, "index.html"), "utf8");
const elementsById = {};
const idMatches = html.match(/id="([^"]+)"/g) || [];
for (const match of idMatches) {
  const id = match.slice(4, -1);
  elementsById[id] = makeElement("div");
}
const cardElementsByCardId = {};
const cardMatches = html.match(/data-mc-card="([^"]+)"/g) || [];
for (const match of cardMatches) {
  const cardId = match.slice(14, -1);
  const el = makeElement("div");
  el.setAttribute("data-mc-card", cardId);
  cardElementsByCardId[cardId] = el;
}

const documentStub = {
  readyState: "loading",        // keeps boot() deferred for the harness
  documentElement: makeElement("html"),
  body: makeElement("body"),
  visibilityState: "visible",
  createElement: makeElement,
  getElementById(id) { return elementsById[id] || null; },
  querySelectorAll() { return []; },
  querySelector(selector) {
    const match = /^\[data-mc-card="(.+)"\]$/.exec(selector);
    if (match) return cardElementsByCardId[match[1]] || null;
    return null;
  },
  addEventListener() {},
}

global.window = {
  addEventListener() {},
  matchMedia: null,
  getComputedStyle() {
    return { getPropertyValue() { return ""; } };
  },
};
global.document = documentStub;
// Node 21+ ships getter-only globals for navigator; redefine defensively.
Object.defineProperty(global, "navigator", {
  value: { language: "zh-CN" }, configurable: true, writable: true,
});
Object.defineProperty(global, "location", {
  value: { hash: "" }, configurable: true, writable: true,
});
global.fetch = function () {
  return Promise.reject(new Error("no server inside the harness"));
};

require(path.join(webDir, "app.js"));
const api = global.window.CosmoConsoleInternals;
const customize = require(path.join(webDir, "card-customize.js"));

if (!api || !api.renderMonitorCards) {
  console.log("FAIL app.js exposes no console internals hook");
  process.exit(1);
}

// ------------------------------------------------------------- snapshots
function baseSnapshot(overrides) {
  const snap = {
    units: "c",
    gpu: {
      available: true,
      gpus: [{
        name: "Test GPU",
        temperature_c: 45,
        power_draw_w: 100,
        memory_used_mib: 8192,
        memory_total_mib: 24576,
        pcie_link_gen: 4,
        utilization_pct: 50,
      }],
    },
    memory: { available: true, reason: null, source: "windows-api",
              total_mib: 32768, used_mib: 16384, used_pct: 50.0 },
    disk: { available: true, reason: null, source: "shutil",
            total_bytes: 107374182400, used_bytes: 53687091200,
            used_pct: 50.0 },
    cpu: { available: true, reason: null, source: "stdlib", count: 16,
           load: null, usage_pct: 25.0, usage_reason: null },
    net: { available: true, reason: null, source: "iphlpapi",
           down_mbps: 1.0, up_mbps: 0.5,
           total_in_bytes: 1048576, total_out_bytes: 524288,
           rate_reason: null },
    battery: { available: false, reason: "no battery",
               source: "windows-api", ac_line_status: 1,
               charging: false, percent: null },
    peaks: { gpu_temperature_c: 45, gpu_power_w: 100,
             memory_used_mib: 16384, disk_used_pct: 50.0 },
    unavailable: [],
    energy_mwh: 0,
  };
  return Object.assign(snap, overrides || {});
}

(function main() {
  // ---- F7-1: the battery card is hardware-conditional ---------------------
  const batteryCard = cardElementsByCardId["battery"];
  check("the page carries a tenth battery card", !!batteryCard);

  // Desktop: the sampler reports no battery -> the render layer hides the
  // card and the gate reports the condition unmet.
  api.renderMonitorCards(baseSnapshot());
  check("no battery hides the card at the render layer",
    batteryCard.style.store.display === "none" &&
    api.batteryConditionMet() === false);
  check("no battery keeps the value blank",
    elementsById["mon-battery-value"].textContent === "—");

  // The board panel keeps the row but marks it hardware-gated.
  // Hardware-managed cards (F8): the battery follows its hardware
  // condition -- the render layer hides it while the gate is unmet, and
  // the board offers it no hide button (the hardware gate outranks user
  // control; the drawer does not collect it either).
  const gatedHost = makeElement("div");
  const editGrid = makeElement("div");
  const board = customize.createCardBoard({
    document: documentStub,
    cardIds: api.cards.map(function (card) { return card.id; }),
    readState() { return { order: [], hidden: [] }; },
    writeState() { return Promise.resolve(); },
    labelFor: function (id) { return id; },
    conditionFor: api.cardConditionFor,
    hardwareManaged: function (id) { return id === "battery"; },
    panelHost: gatedHost,
    toggleButton: makeElement("button"),
    gridHost: editGrid,
  });
  board.applyLayout();
  check("the gated card stays hidden with an empty hidden list",
    batteryCard.style.store.display === "none");
  board.paintHideButtons();
  const hideButtonsOf = function (cardEl) {
    return (cardEl.children || []).filter(function (child) {
      return child.className === "mon-hide-btn";
    });
  };
  check("every card grows a hide button except the hardware-managed one",
    hideButtonsOf(cardElementsByCardId["cpu"]).length === 1 &&
    hideButtonsOf(batteryCard).length === 0);

  // Laptop: a battery is present -> the card shows percent/charge/AC copy.
  const laptopSnap = baseSnapshot();
  laptopSnap.battery = { available: true, reason: null,
                         source: "windows-api", ac_line_status: 1,
                         charging: true, percent: 87 };
  api.renderMonitorCards(laptopSnap);
  check("a present battery lifts the render-layer hide",
    batteryCard.style.store.display === "" &&
    api.batteryConditionMet() === true);
  check("battery copy shows percent, charging and AC state",
    elementsById["mon-battery-value"].textContent === "87" &&
    elementsById["mon-battery-bar"].style.store.width === "87%" &&
    textOf(elementsById["mon-battery-foot"]).indexOf("\u5145\u7535\u4e2d") >= 0 &&
    textOf(elementsById["mon-battery-foot"]).indexOf("\u63a5\u901a") >= 0);
  check("battery meta names the windows api source",
    textOf(elementsById["mon-battery-meta"]).indexOf("windows-api") >= 0);

  // Discharging on battery power flips both state words.
  const drainSnap = baseSnapshot();
  drainSnap.battery = { available: true, reason: null,
                        source: "windows-api", ac_line_status: 2,
                        charging: false, percent: 40 };
  api.renderMonitorCards(drainSnap);
  const drainFoot = textOf(elementsById["mon-battery-foot"]);
  check("draining on battery reports not-charging and AC-off",
    drainFoot.indexOf("\u672a\u5145\u7535") >= 0 &&
    drainFoot.indexOf("\u65ad\u5f00") >= 0);

  // A failing power status API is hardware-conditional too (hidden).
  const apiFailSnap = baseSnapshot();
  apiFailSnap.battery = { available: false,
                          reason: "power status api failed",
                          source: "windows-api" };
  api.renderMonitorCards(apiFailSnap);
  check("a failing power api also hides the card",
    batteryCard.style.store.display === "none");

  // ---- F7-2: remembered peaks join the card feet --------------------------
  api.renderMonitorCards(baseSnapshot());   // every peak remembered
  var memFoot = textOf(elementsById["mon-mem-foot"]);
  var diskFoot = textOf(elementsById["mon-disk-foot"]);
  var powerFoot = textOf(elementsById["mon-power-foot"]);
  check("memory foot carries the used/total pair and the peak label",
    memFoot.indexOf("16.0 / 32.0 GiB") >= 0 &&
    memFoot.indexOf("峰值") >= 0 &&
    memFoot.indexOf("16.0 GiB") >= 0);
  check("disk foot carries the used/total pair and the peak label",
    diskFoot.indexOf("50.0 GiB / 100.0 GiB") >= 0 &&
    diskFoot.indexOf("峰值") >= 0 &&
    diskFoot.indexOf("50.0%") >= 0);
  check("power foot carries the GPU power peak label",
    powerFoot.indexOf("峰值") >= 0 &&
    powerFoot.indexOf("100.0 W") >= 0);

  // Without remembered peaks the labels disappear (nothing fabricated).
  var noPeakSnap = baseSnapshot();
  noPeakSnap.peaks = { gpu_temperature_c: null, gpu_power_w: null,
                       memory_used_mib: null, disk_used_pct: null };
  api.renderMonitorCards(noPeakSnap);
  check("feet drop the peak labels when no peak exists",
    textOf(elementsById["mon-mem-foot"]).indexOf("峰值") < 0 &&
    textOf(elementsById["mon-disk-foot"]).indexOf("峰值") < 0 &&
    textOf(elementsById["mon-power-foot"]).indexOf("峰值") < 0);
  check("feet keep their base content without peaks",
    textOf(elementsById["mon-mem-foot"]).indexOf("16.0 / 32.0 GiB") >= 0 &&
    textOf(elementsById["mon-disk-foot"]).indexOf("50.0 GiB / 100.0 GiB") >= 0 &&
    textOf(elementsById["mon-power-foot"]).indexOf("累计电量") >= 0);
  // ---- F7-3: prefill speed on the run page ---------------------------------
  api.setLastChatStats({ latency_seconds: 1.5, ttft_ms: 12,
                         decode_tps: 50, prompt_tps: 20,
                         total_tokens: 5 });
  api.renderRunStats();
  var statsText = textOf(elementsById["run-stats"]);
  check("run stats show the prefill speed beside the decode speed",
    statsText.indexOf("\u9884\u586b\u5145\u901f\u5ea6") >= 0 &&
    statsText.indexOf("20 tok/s") >= 0 &&
    statsText.indexOf("\u89e3\u7801\u901f\u5ea6") >= 0);
  // Engines that do not report prompt throughput get the placeholder.
  api.setLastChatStats({ decode_tps: 50 });
  api.renderRunStats();
  statsText = textOf(elementsById["run-stats"]);
  check("a missing prompt_tps renders the placeholder, not a gap",
    statsText.indexOf("\u9884\u586b\u5145\u901f\u5ea6: \u2014") >= 0);
  // ---- F7-4: the overview hardware card is live ----------------------------
  api.renderOverview({
    engine: { version: "1.2.3", phase: "loaded" },
    settings: {},
    models: [],
    machine: { os: "Windows", os_release: "11", arch: "AMD64",
               python: "3.13.1", cpus: 16 },
  });
  check("overview hardware card renders the machine block",
    elementsById["hw-os"].textContent === "Windows 11" &&
    elementsById["hw-arch"].textContent === "AMD64" &&
    elementsById["hw-python"].textContent === "3.13.1" &&
    elementsById["hw-cpus"].textContent === "16");
  check("the instruction-set label folds the arch onto x86-64",
    elementsById["hw-isa"].textContent === "x86-64");
  // Missing machine fields degrade to the dash placeholder.
  api.renderOverview({ engine: {}, settings: {}, models: [],
                       machine: {} });
  check("missing machine fields degrade to dashes",
    elementsById["hw-os"].textContent === "\u2014" &&
    elementsById["hw-arch"].textContent === "\u2014" &&
    elementsById["hw-python"].textContent === "\u2014" &&
    elementsById["hw-cpus"].textContent === "\u2014" &&
    elementsById["hw-isa"].textContent === "\u2014");
  // The audit's dead dictionary key is revived in the shipped page.
  check("the revived dead key ships and the placeholder is gone",
    html.indexOf("GPU / CPU / \u5185\u5b58 / \u78c1\u76d8") >= 0 &&
    html.indexOf("GPU / CPU / \u5185\u5b58 / \u663e\u5b58") < 0);
  // ---- F7-5: GPU memory foot and temperature source annotation -------------
  api.renderMonitorCards(baseSnapshot());
  check("GPU memory foot sums used/total across the GPUs",
    textOf(elementsById["mon-vram-foot"]).indexOf("8.0 / 24.0 GiB") >= 0);
  check("temperature foot names the source GPU index",
    textOf(elementsById["mon-temp-foot"]).indexOf("\u6765\u6e90") >= 0 &&
    textOf(elementsById["mon-temp-foot"]).indexOf("GPU 0") >= 0);

  // Two GPUs: the foot still sums both cards.
  var twoGpuSnap = baseSnapshot();
  twoGpuSnap.gpu.gpus.push({
    name: "Test GPU 2", temperature_c: 40, power_draw_w: 50,
    memory_used_mib: 4096, memory_total_mib: 12288,
    pcie_link_gen: 3, utilization_pct: 25,
  });
  api.renderMonitorCards(twoGpuSnap);
  check("memory foot sums across multiple GPUs",
    textOf(elementsById["mon-vram-foot"]).indexOf("12.0 / 36.0 GiB") >= 0);

  // Degradation: no GPU at all -> the memory foot degrades like its peers.
  var noGpuSnap = baseSnapshot();
  noGpuSnap.gpu = { available: false, reason: "no gpu reported", gpus: [] };
  noGpuSnap.unavailable = [{ item: "gpu", reason: "no gpu reported" }];
  api.renderMonitorCards(noGpuSnap);
  check("memory foot degrades with the shared GPU reason",
    textOf(elementsById["mon-vram-foot"]).indexOf("no gpu reported") >= 0 &&
    textOf(elementsById["mon-vram-foot"]).indexOf("\u65e0\u6570\u636e") >= 0);
  // ---- F9-1: overview selection controls ----------------------------------
  check("the overview carries engine and model selection lists",
    !!elementsById["ov-engine-list"] && !!elementsById["ov-model-list"]);
  api.fillEngineSelect({ versions: [
    { path: "G:/engines/1.0.0", version: "1.0.0", active: false },
    { path: "G:/engines/9.9.9", version: "9.9.9", active: true },
  ] });
  var engineSelectHost = elementsById["ov-engine-list"];
  check("engine selection lists every installed version",
    engineSelectHost.children.length === 2);
  var engineCurrentRow = null;
  for (var ei = 0; ei < engineSelectHost.children.length; ei++) {
    if (engineSelectHost.children[ei].className.indexOf("is-current") >= 0) {
      engineCurrentRow = engineSelectHost.children[ei];
    }
  }
  check("the current engine row is highlighted and badged",
    !!engineCurrentRow &&
    textOf(engineCurrentRow).indexOf("\u5f53\u524d") >= 0);
  api.fillModelSelect([
    { name: "alpha-model", path: "m/alpha", current: true },
    { name: "beta-model", path: "m/beta", current: false },
  ]);
  var modelSelectHost = elementsById["ov-model-list"];
  check("model selection highlights only the current package",
    modelSelectHost.children.length === 2 &&
    modelSelectHost.children[0].className.indexOf("is-current") >= 0 &&
    modelSelectHost.children[1].className.indexOf("is-current") < 0);

  // ---- F9-2: merged engine-and-model management page ----------------------
  // One navigation entry carries both sections; every feature of the former
  // pair migrates here (status badges, path·size meta, the full action set,
  // the mirror select, the tool eligibility list, download progress copy)
  // and the legacy hashes map onto the merged page.
  check("the merged management page ships with both sections",
    !!elementsById["page-manage"] &&
    !!elementsById["manage-engine"] && !!elementsById["manage-models"]);
  function allButtons(el, out) {
    out = out || [];
    var kids = el.children || [];
    for (var bi = 0; bi < kids.length; bi++) {
      if (kids[bi].tagName === "BUTTON") out.push(kids[bi].textContent);
      allButtons(kids[bi], out);
    }
    return out;
  }
  api.renderEngineVersions([
    { path: "G:/engines/1.0.0", version: "1.0.0", active: false,
      newest: true, environment_ok: true, environment_reason: null,
      size_bytes: 2147483648 },
    { path: "G:/engines/9.9.9", version: "9.9.9", active: true,
      newest: false, environment_ok: false,
      environment_reason: "no interpreter for engine.py",
      size_bytes: 1073741824 },
  ]);
  var manageEngList = elementsById["eng-list"];
  check("the engine section lists versions with status badges and meta",
    manageEngList.children.length === 2 &&
    textOf(manageEngList.children[0]).indexOf("最新") >= 0 &&
    textOf(manageEngList.children[0]).indexOf("2.0 GiB") >= 0 &&
    textOf(manageEngList.children[1]).indexOf("当前") >= 0 &&
    textOf(manageEngList.children[1]).indexOf("环境缺失") >= 0 &&
    textOf(manageEngList.children[1]).indexOf("no interpreter") >= 0);
  var manageRowButtons = allButtons(manageEngList.children[0]);
  check("engine rows carry the migrated action set",
    manageRowButtons.indexOf("打开目录") >= 0 &&
    manageRowButtons.indexOf("设为当前") >= 0 &&
    manageRowButtons.indexOf("修复环境") >= 0 &&
    manageRowButtons.indexOf("删除") >= 0);
  check("the active row omits the redundant set-as-current",
    allButtons(manageEngList.children[1]).indexOf("设为当前") < 0);
  api.renderModelList([
    { name: "alpha-model", path: "m/alpha", current: true },
    { name: "beta-model", path: "m/beta", current: false },
  ]);
  var manageModelList = elementsById["model-list"];
  check("the model section badges the current package and offers pick",
    textOf(manageModelList.children[0]).indexOf("当前") >= 0 &&
    allButtons(manageModelList.children[1]).indexOf("设为当前") >= 0 &&
    allButtons(manageModelList.children[0]).indexOf("设为当前") < 0);
  api.fillMirrorSelect({
    sources: [
      { id: "cosmo", label: "Cosmo source", active: true },
      { id: "configured", label: "my/repo", active: false },
    ],
  });
  var mirrorSelectEl = elementsById["eng-mirror"];
  check("the mirror select offers every source and marks the active one",
    mirrorSelectEl.children.length === 2 &&
    mirrorSelectEl.children[0].selected === true &&
    mirrorSelectEl.children[1].selected !== true);
  api.renderToolsList([
    { id: "tool-a", path: "C:/tools/a", eligible: true, reason: null },
    { id: "tool-b", path: "C:/tools/b", eligible: false,
      reason: "path does not exist" },
  ]);
  var manageToolsList = elementsById["tools-list"];
  check("the tool list shows eligibility badges and reasons",
    textOf(manageToolsList.children[0]).indexOf("符合资格") >= 0 &&
    textOf(manageToolsList.children[1]).indexOf("不符合资格") >= 0 &&
    textOf(manageToolsList.children[1]).indexOf("path does not exist") >= 0);
  api.renderEngineDownload({ state: "downloading", received: 5242880,
                             total: 10485760, message: "" });
  check("download progress carries the state word and the size pair",
    textOf(elementsById["eng-download-progress"]).indexOf("下载中") >= 0 &&
    textOf(elementsById["eng-download-progress"]).indexOf("5.0 / 10.0 MiB") >= 0);
  global.location.hash = "#/engines";
  check("the legacy engines hash maps onto the merged page",
    api.currentPage() === "manage");
  global.location.hash = "#/models";
  check("the legacy models hash maps onto the merged page",
    api.currentPage() === "manage");
  global.location.hash = "";

  // Set-as-current on the engine selection follows the conflict contract:
  // while the engine runs, a confirmation appears first and acceptance
  // stops the engine before activating; declining leaves everything as is;
  // an idle engine activates directly.
  var calls = [];
  global.fetch = function (url) {
    var u = String(url);
    calls.push(u);
    // Shape-aware stub: pollState feeds window.COSMO_STATE from /api/state,
    // so that response must keep the engine phase the flow expects.
    var body;
    if (u === "/api/state") {
      body = { engine: { phase: "loaded", version: "9.9.9" },
               settings: {}, models: [], machine: {} };
    } else if (u === "/api/engines") {
      body = { versions: [], current: null, update: {}, download: null,
               source: {}, sources: [] };
    } else if (u === "/api/models") {
      body = { packages: [], current: null, source: "", dirs: [] };
    } else {
      body = { ok: true, message: "done" };
    }
    return Promise.resolve({ json: function () {
      return Promise.resolve(body);
    } });
  };
  var confirmTexts = [];
  global.window.confirm = function (text) {
    confirmTexts.push(text);
    return true;
  };
  global.window.COSMO_STATE = { engine: { phase: "loaded" } };
  api.activateEngineVersion("G:/engines/1.0.0", "ov-engine-select-state");
  new Promise(function (resolve) { setTimeout(resolve, 40); })
    .then(function () {
      check("switching a running engine asks for confirmation",
        confirmTexts.length === 1 &&
        confirmTexts[0] === "\u5f15\u64ce\u6b63\u5728\u8fd0\u884c\uff0c"
          + "\u5207\u6362\u7248\u672c\u9700\u5148\u505c\u6b62\u3002"
          + "\u505c\u6b62\u5f15\u64ce\u5e76\u5207\u6362\uff1f");
      check("accepting the dialog stops the engine before activating",
        calls.length >= 2 && calls[0] === "/api/engine/stop" &&
        calls[1] === "/api/engines/activate");
      calls.length = 0;
      global.window.confirm = function () { return false; };
      api.activateEngineVersion("G:/engines/1.0.0",
                                  "ov-engine-select-state");
      return new Promise(function (resolve) { setTimeout(resolve, 40); });
    })
    .then(function () {
      check("declining the dialog issues no request", calls.length === 0);
      calls.length = 0;
      confirmTexts.length = 0;
      global.window.COSMO_STATE = { engine: { phase: "idle" } };
      api.activateEngineVersion("G:/engines/1.0.0",
                                  "ov-engine-select-state");
      return new Promise(function (resolve) { setTimeout(resolve, 40); });
    })
    .then(function () {
      check("an idle engine activates without a confirmation",
        confirmTexts.length === 0 && calls.length >= 1 &&
        calls[0] === "/api/engines/activate");
      if (failures > 0) {
        console.log("CONSOLE-RENDER-FAILED " + failures);
        process.exit(1);
      }
      console.log("CONSOLE-RENDER-OK");
    });
})()

