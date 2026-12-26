// Sparkline rendering for the nine monitor cards (spec section 3, F6).
//
// Every monitor card ends in a canvas. The console controller records one
// finite sample per metric on each poll; this module keeps a rolling
// history per card and redraws it as a line. A card whose history is empty
// draws a placeholder instead -- the sampler's reason when the controller
// supplied one, otherwise the default waiting copy, which the page passes
// through the shared dictionary so the canvas follows the interface
// language like every other string.
//
// The factory is injectable like the other console modules: the page
// supplies canvas lookup, palette resolution and a translation hook; the
// Node harness supplies stubs. No external dependencies.

var DEFAULT_MAX_SAMPLES = 120;        // rolling window size per card
var DEFAULT_PLACEHOLDER = "等待采样…";
var CHART_PALETTE = ["--chart-1", "--chart-2", "--chart-3"];
var FALLBACK_COLORS = ["#e0913f", "#60a5fa", "#34d399"];
var PAD_TOP = 4;                       // breathing room above the plot
var PAD_BOTTOM = 2;                    // and below it

function createMonitorCharts(env) {
  "use strict";
  var canvasFor = env.canvasFor;             // (id) -> canvas element|null
  var cardIds = env.cardIds || [];           // default order, colour cycling
  var maxSamples = env.maxSamples || DEFAULT_MAX_SAMPLES;
  var translate = env.translate || function (text) { return text; };
  var colorFor = env.colorFor || null;       // (index) -> colour|null
  var unitFor = env.unitFor || null;         // (id) -> unit suffix|null
  var devicePixelRatio = env.devicePixelRatio || 1;

  var history = {};      // id -> number[]
  var notes = {};        // id -> placeholder/reason text

  function historyFor(id) {
    if (!history[id]) history[id] = [];
    return history[id];
  }

  // ---- pure rolling rules (the Node harness exercises these directly) ----
  function pushSample(values, value, cap) {
    // Only finite numbers enter the history; the window rolls at cap.
    var next = (values || []).slice();
    if (typeof value === "number" && isFinite(value)) next.push(value);
    while (next.length > cap) next.shift();
    return next;
  }

  function chartMax(values) {
    // Axis headroom: the largest sample plus 15%, never below 1 so a flat
    // zero line stays visible instead of dividing by zero.
    var top = 1;
    for (var i = 0; i < (values || []).length; i++) {
      if (typeof values[i] === "number" && values[i] > top) top = values[i];
    }
    return top * 1.15;
  }

  function plotPoints(values, width, height, max) {
    // Map samples onto canvas coordinates: oldest at the left edge, newest
    // at the right; values clamp into [0, max]; y grows downwards.
    var points = [];
    var count = (values || []).length;
    if (!count || !(max > 0)) return points;
    var step = width / Math.max(count - 1, 1);
    var plot = Math.max(height - PAD_TOP - PAD_BOTTOM, 1);
    for (var i = 0; i < count; i++) {
      var ratio = values[i] / max;
      ratio = Math.min(Math.max(ratio, 0), 1);
      points.push([i * step, PAD_TOP + (1 - ratio) * plot]);
    }
    return points;
  }

  // ---- recording API -----------------------------------------------------
  function record(id, value) {
    history[id] = pushSample(historyFor(id), value, maxSamples);
  }

  function setNote(id, text) {
    var clean = text == null ? "" : String(text).trim();
    if (clean) notes[id] = clean;
    else delete notes[id];
  }

  function valuesFor(id) { return historyFor(id).slice(); }
  function noteFor(id) { return notes[id] || null; }

  function reset() {
    history = {};
    notes = {};
  }

  // ---- drawing -------------------------------------------------------------
  function resolveColor(index) {
    var resolved = colorFor ? colorFor(index) : null;
    if (typeof resolved === "string" && resolved.trim()) return resolved;
    var base = ((index % FALLBACK_COLORS.length)
                + FALLBACK_COLORS.length) % FALLBACK_COLORS.length;
    return FALLBACK_COLORS[base];
  }

  function formatAxisMax(max) {
    return max >= 100 ? String(Math.round(max)) : max.toFixed(1);
  }

  function axisLabelFor(id, max) {
    var unit = unitFor ? (unitFor(id) || "") : "";
    var label = formatAxisMax(max);
    return unit ? label + unit : label;
  }

  function drawCanvas(canvas, values, options) {
    if (!canvas || !canvas.getContext) return;
    var opts = options || {};
    var width = canvas.clientWidth || 240;
    var height = canvas.clientHeight || 56;
    canvas.width = Math.round(width * devicePixelRatio);
    canvas.height = Math.round(height * devicePixelRatio);
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    if (ctx.setTransform) {
      ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    }
    ctx.clearRect(0, 0, width, height);
    // quarter grid lines
    ctx.strokeStyle = opts.gridColor || "#2c3038";
    ctx.lineWidth = 1;
    for (var g = 1; g <= 3; g++) {
      var y = Math.round((height - PAD_BOTTOM) * (g / 4)) + 1;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }
    if (!values.length) {
      // No history: placeholder copy or the sampler's reason (data).
      ctx.fillStyle = opts.dimColor || "#9a968c";
      ctx.font = "11px system-ui, sans-serif";
      ctx.fillText(opts.text || DEFAULT_PLACEHOLDER, 4,
                   Math.round(height / 2) + 4);
      return;
    }
    var max = chartMax(values);
    var points = plotPoints(values, width, height, max);
    var color = opts.color || FALLBACK_COLORS[0];
    if (ctx.createLinearGradient) {
      // soft fill under the line
      ctx.beginPath();
      ctx.moveTo(points[0][0], height - PAD_BOTTOM);
      for (var f = 0; f < points.length; f++) {
        ctx.lineTo(points[f][0], points[f][1]);
      }
      ctx.lineTo(points[points.length - 1][0], height - PAD_BOTTOM);
      ctx.closePath();
      var grad = ctx.createLinearGradient(0, 0, 0, height);
      grad.addColorStop(0, color + "33");
      grad.addColorStop(1, color + "00");
      ctx.fillStyle = grad;
      ctx.fill();
    }
    ctx.beginPath();
    for (var p = 0; p < points.length; p++) {
      if (p) ctx.lineTo(points[p][0], points[p][1]);
      else ctx.moveTo(points[p][0], points[p][1]);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.8;
    ctx.lineJoin = "round";
    ctx.stroke();
    // terminal dot marks the most recent sample
    var last = points[points.length - 1];
    ctx.beginPath();
    ctx.arc(last[0], last[1], 2.6, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
    // axis maximum, top-left
    ctx.fillStyle = opts.dimColor || "#9a968c";
    ctx.font = "10px system-ui, sans-serif";
    ctx.fillText(opts.maxLabel || axisLabelFor(opts.id, max), 4, 10);
  }

  function render(id) {
    var ids = [];
    var i;
    if (id != null) {
      ids.push(id);
    } else {
      for (i = 0; i < cardIds.length; i++) ids.push(cardIds[i]);
      for (var key in history) {
        if (Object.prototype.hasOwnProperty.call(history, key)
            && ids.indexOf(key) < 0) {
          ids.push(key);
        }
      }
    }
    for (var j = 0; j < ids.length; j++) {
      var cardId = ids[j];
      var index = cardIds.indexOf(cardId);
      drawCanvas(canvasFor(cardId), historyFor(cardId), {
        id: cardId,
        color: resolveColor(index < 0 ? 0 : index),
        text: notes[cardId] || translate(DEFAULT_PLACEHOLDER),
      });
    }
  }

  return {
    pushSample: pushSample,
    chartMax: chartMax,
    plotPoints: plotPoints,
    record: record,
    setNote: setNote,
    valuesFor: valuesFor,
    noteFor: noteFor,
    reset: reset,
    render: render,
    maxSamples: function () { return maxSamples; },
    placeholder: DEFAULT_PLACEHOLDER,
    palette: CHART_PALETTE.slice(),
  };
}

(function () {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;   // Node harness context: factories arrive via module.exports
  }
  window.CosmoMonitorCharts = {
    createMonitorCharts: createMonitorCharts,
    DEFAULT_MAX_SAMPLES: DEFAULT_MAX_SAMPLES,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    createMonitorCharts: createMonitorCharts,
    DEFAULT_MAX_SAMPLES: DEFAULT_MAX_SAMPLES,
    DEFAULT_PLACEHOLDER: DEFAULT_PLACEHOLDER,
  };
}
