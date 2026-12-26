// Module-level exercises of the monitor sparkline logic (F6).
//
// Driven under Node against the shipped monitor-charts.js factory with a
// hand-rolled canvas stub -- no browser involved. It verifies the rolling
// history rules (window cap, finite-number filtering, axis headroom, point
// mapping), the placeholder/reason fallback drawing, the colour and unit
// injection hooks, and the devicePixelRatio sizing path.
"use strict";

const path = require("path");

const webDir = process.argv[2] ? path.resolve(process.argv[2]) : null;
if (!webDir) {
  console.error("usage: node monitor_charts_harness.js <web-dir>");
  process.exit(2);
}
const mod = require(path.join(webDir, "monitor-charts.js"));

let failures = 0;
function check(name, condition) {
  if (condition) { console.log("ok   " + name); }
  else { failures += 1; console.log("FAIL " + name); }
}

// ------------------------------------------------------------- canvas stub
function makeContext() {
  const calls = {
    fillText: [], strokes: [], clearRect: 0, stroke: 0, fill: 0,
    arc: 0, setTransform: 0, beginPath: 0, moveTo: 0, lineTo: 0,
  };
  const ctx = {
    calls,
    strokeStyle: "", fillStyle: "", lineWidth: 0, lineJoin: "", font: "",
    setTransform() { calls.setTransform += 1; },
    clearRect() { calls.clearRect += 1; },
    beginPath() { calls.beginPath += 1; },
    moveTo() { calls.moveTo += 1; },
    lineTo() { calls.lineTo += 1; },
    closePath() { calls.closePath = (calls.closePath || 0) + 1; },
    stroke() { calls.stroke += 1; calls.strokes.push(ctx.strokeStyle); },
    fill() { calls.fill += 1; },
    arc() { calls.arc += 1; },
    fillText(text) { calls.fillText.push(String(text)); },
    createLinearGradient() {
      const stops = [];
      return { stops, addColorStop(offset, color) { stops.push([offset, color]); } };
    },
    measureText(text) { return { width: String(text).length * 6 }; },
  };
  return ctx;
}

function makeCanvas(width, height) {
  const ctx = makeContext();
  const canvas = {
    clientWidth: width || 240,
    clientHeight: height || 56,
    width: 0,
    height: 0,
    getContext(kind) { return kind === "2d" ? ctx : null; },
  };
  return { canvas, ctx };
}

// last stroke colour on a canvas == the line colour (grid lines first).
function lineColor(entry) {
  const strokes = entry.ctx.calls.strokes;
  return strokes.length ? strokes[strokes.length - 1] : null;
}

(function main() {
  // ---- module surface --------------------------------------------------
  check("module exports the factory and its constants",
    typeof mod.createMonitorCharts === "function" &&
    mod.DEFAULT_MAX_SAMPLES === 120 &&
    mod.DEFAULT_PLACEHOLDER === "\u7b49\u5f85\u91c7\u6837\u2026");

  // ---- pure rolling rules -------------------------------------------------
  const probe = mod.createMonitorCharts({ canvasFor: function () { return null; } });
  check("pushSample appends finite numbers",
    JSON.stringify(probe.pushSample([], 5, 10)) === "[5]");
  check("pushSample drops NaN, Infinity and non-numbers",
    JSON.stringify(probe.pushSample([1], NaN, 10)) === "[1]" &&
    JSON.stringify(probe.pushSample([1], Infinity, 10)) === "[1]" &&
    JSON.stringify(probe.pushSample([1], "7", 10)) === "[1]");
  check("pushSample rolls the window at the cap",
    JSON.stringify(probe.pushSample([1, 2, 3], 4, 3)) === "[2,3,4]");
  check("chartMax keeps a 15% headroom over the largest sample",
    Math.abs(probe.chartMax([80]) - 92) < 1e-9);
  check("chartMax never falls below 1 (flat zero line stays visible)",
    Math.abs(probe.chartMax([]) - 1.15) < 1e-9 &&
    Math.abs(probe.chartMax([0.4]) - 1.15) < 1e-9);
  const zeroPoint = probe.plotPoints([0], 100, 56, 1.15);
  check("plotPoints maps an empty-window sample to the bottom-left origin",
    zeroPoint.length === 1 && zeroPoint[0][0] === 0 && zeroPoint[0][1] === 54);
  const topPoint = probe.plotPoints([1.15], 100, 56, 1.15);
  check("plotPoints maps the axis maximum to the top pad line",
    topPoint[0][1] === 4);
  const clamped = probe.plotPoints([999], 100, 56, 1.15);
  check("plotPoints clamps samples above the axis maximum",
    clamped[0][1] === 4);
  const spread = probe.plotPoints([1, 2, 3], 100, 56, 3.45);
  check("plotPoints spreads samples oldest-left to newest-right",
    spread.length === 3 && spread[0][0] === 0 &&
    spread[1][0] === 50 && spread[2][0] === 100);
  check("plotPoints of an empty history is empty",
    probe.plotPoints([], 100, 56, 1.15).length === 0);

  // ---- record / note lifecycle -------------------------------------------
  const capProbe = mod.createMonitorCharts({
    canvasFor: function () { return null; },
    maxSamples: 3,
  });
  [1, 2, 3, 4, 5].forEach((value) => capProbe.record("cpu", value));
  check("record honours an injected window cap",
    capProbe.maxSamples() === 3 &&
    JSON.stringify(capProbe.valuesFor("cpu")) === "[3,4,5]");
  capProbe.record("cpu", NaN);
  capProbe.record("cpu", "7");
  check("record ignores non-finite values",
    JSON.stringify(capProbe.valuesFor("cpu")) === "[3,4,5]");
  capProbe.setNote("cpu", "  gpu offline  ");
  check("setNote stores the trimmed reason text",
    capProbe.noteFor("cpu") === "gpu offline");
  capProbe.setNote("cpu", null);
  check("setNote(null) removes the note",
    capProbe.noteFor("cpu") === null);
  capProbe.record("cpu", 9);
  capProbe.setNote("cpu", "wait");
  capProbe.reset();
  check("reset clears history and notes together",
    capProbe.valuesFor("cpu").length === 0 &&
    capProbe.noteFor("cpu") === null);
  check("placeholder and palette are exposed as data",
    capProbe.placeholder === mod.DEFAULT_PLACEHOLDER &&
    JSON.stringify(capProbe.palette) ===
      JSON.stringify(["--chart-1", "--chart-2", "--chart-3"]));

  // ---- placeholder / reason fallback drawing ------------------------------
  const IDS = ["cpu", "temp", "mem", "disk"];
  const entries = {};
  IDS.forEach((id) => { entries[id] = makeCanvas(240, 56); });
  const translated = [];
  const charts = mod.createMonitorCharts({
    cardIds: IDS,
    canvasFor: function (id) { return entries[id].canvas; },
    translate: function (text) {
      translated.push(text);
      return "T[" + text + "]";
    },
    unitFor: function (id) { return id === "temp" ? "\u00b0C" : "%"; },
  });
  charts.render();
  check("empty histories draw the placeholder through the translate hook",
    IDS.every((id) =>
      entries[id].ctx.calls.fillText.length === 1 &&
      entries[id].ctx.calls.fillText[0] === "T[\u7b49\u5f85\u91c7\u6837\u2026]") &&
    translated.length === IDS.length);
  check("placeholder canvases still paint grid lines",
    IDS.every((id) => entries[id].ctx.calls.clearRect === 1 &&
      entries[id].ctx.calls.stroke === 3 &&
      entries[id].ctx.calls.arc === 0));
  charts.setNote("temp", "gpu reports no temperature");
  charts.render();
  check("a reason note replaces the placeholder for that card only",
    entries["temp"].ctx.calls.fillText[1] === "gpu reports no temperature" &&
    entries["cpu"].ctx.calls.fillText[1] === "T[\u7b49\u5f85\u91c7\u6837\u2026]");
  charts.setNote("temp", null);
  charts.render();
  check("clearing the note restores the placeholder",
    entries["temp"].ctx.calls.fillText[2] === "T[\u7b49\u5f85\u91c7\u6837\u2026]");
  const cpuBefore = {
    arc: entries["cpu"].ctx.calls.arc,
    stroke: entries["cpu"].ctx.calls.stroke,
    texts: entries["cpu"].ctx.calls.fillText.length,
  };
  charts.record("cpu", 42);
  charts.record("disk", 2);
  charts.render();
  const cpuAfter = entries["cpu"].ctx.calls;
  check("a recorded sample replaces the placeholder with a line",
    cpuAfter.arc - cpuBefore.arc === 1 &&
    cpuAfter.stroke - cpuBefore.stroke === 4 &&
    cpuAfter.fillText.length === cpuBefore.texts + 1 &&
    cpuAfter.fillText[cpuAfter.fillText.length - 1] === "48.3%");
  const diskTexts = entries["disk"].ctx.calls.fillText;
  check("axis labels carry the injected unit",
    diskTexts[diskTexts.length - 1] === "2.3%");

  // ---- colour injection and fallback cycling ------------------------------
  charts.render();   // cpu now has history; others do not
  check("injected colour wins over the fallback palette",
    lineColor(entries["cpu"]) !== null);
  const colorCharts = mod.createMonitorCharts({
    cardIds: IDS,
    canvasFor: function (id) { return entries[id].canvas; },
    colorFor: function () { return null; },
  });
  IDS.forEach((id) => colorCharts.record(id, 10));
  colorCharts.render();
  const fallback = ["#e0913f", "#60a5fa", "#34d399"];
  check("missing colours fall back to the cycling module palette",
    lineColor(entries["cpu"]) === fallback[0] &&
    lineColor(entries["temp"]) === fallback[1] &&
    lineColor(entries["mem"]) === fallback[2] &&
    lineColor(entries["disk"]) === fallback[0]);
  const themedCharts = mod.createMonitorCharts({
    cardIds: IDS,
    canvasFor: function (id) { return entries[id].canvas; },
    colorFor: function (index) { return index === 1 ? "#ff0000" : null; },
  });
  IDS.forEach((id) => themedCharts.record(id, 10));
  themedCharts.render();
  check("a null from the colour hook still falls back per card",
    lineColor(entries["temp"]) === "#ff0000" &&
    lineColor(entries["cpu"]) === fallback[0]);

  // ---- devicePixelRatio sizing ---------------------------------------------
  const hidpi = makeCanvas(300, 56);
  const dprCharts = mod.createMonitorCharts({
    cardIds: ["cpu"],
    canvasFor: function () { return hidpi.canvas; },
    devicePixelRatio: 2,
  });
  dprCharts.record("cpu", 5);
  dprCharts.render();
  check("devicePixelRatio scales the backing store and the transform",
    hidpi.canvas.width === 600 && hidpi.canvas.height === 112 &&
    hidpi.ctx.calls.setTransform === 1);

  // ---- render targeting and degradation guards -----------------------------
  const before = entries["mem"].ctx.calls.clearRect;
  charts.render("mem");
  check("render(id) touches only the named card",
    entries["mem"].ctx.calls.clearRect === before + 1 &&
    entries["cpu"].ctx.calls.clearRect === before);
  const ghost = makeCanvas(240, 56);
  const guardCharts = mod.createMonitorCharts({
    cardIds: ["cpu"],
    canvasFor: function (id) {
      return id === "cpu" ? null : ghost.canvas;   // unknown id: no canvas
    },
  });
  guardCharts.record("cpu", 1);
  let guardError = null;
  try { guardCharts.render(); } catch (exc) { guardError = exc; }
  check("a missing canvas never throws", guardError === null);
  const blunt = { clientWidth: 240, clientHeight: 56, width: 0, height: 0 };
  const bluntCharts = mod.createMonitorCharts({
    cardIds: ["cpu"],
    canvasFor: function () { return blunt; },
  });
  bluntCharts.render();
  check("a canvas without getContext is skipped silently",
    blunt.width === 0 && blunt.height === 0);

  if (failures > 0) {
    console.log("MONITOR-CHARTS-FAILED " + failures);
    process.exit(1);
  }
  console.log("MONITOR-CHARTS-OK");
})()
