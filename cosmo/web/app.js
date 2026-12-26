// Console controller: hash routing, state polling, settings forms, login,
// and language application on top of window.CosmoI18n.
(function () {
  "use strict";

  var PAGES = ["overview", "manage", "run", "chat", "monitor", "settings"];
  // Legacy hashes of the pre-merge pages map onto the merged management
  // page (spec section 3); the address bar is normalised to the new hash.
  var LEGACY_PAGES = { engines: "manage", models: "manage" };
  var pollTimer = null;
  // Latest settings snapshot, kept in step by every route that reads or
  // writes them; the customization controllers read their state from here.
  var currentSettings = {};
  var cardBoard = null;
  var accentControl = null;
  var monitorCharts = null;

  function $(id) { return document.getElementById(id); }

  function t(text) {
    return window.CosmoI18n ? window.CosmoI18n.translate(text,
      window.CosmoI18n.locale()) : text;
  }

  // ------------------------------------------------------------ routing
  function showPage(name) {
    if (PAGES.indexOf(name) < 0) name = "overview";
    for (var i = 0; i < PAGES.length; i++) {
      var section = $("page-" + PAGES[i]);
      if (section) section.hidden = (PAGES[i] !== name);
    }
    var links = document.querySelectorAll("#nav a");
    for (var j = 0; j < links.length; j++) {
      links[j].classList.toggle("active", links[j].getAttribute("data-page") === name);
    }
    if (name === "overview") refreshOverviewSelects();
    if (name === "manage") refreshManage();
    if (name === "run") refreshRunPage();
    if (name === "monitor") pollMonitor();
  }

  function currentPage() {
    var hash = (location.hash || "").replace(/^#\/?/, "");
    if (PAGES.indexOf(hash) >= 0) return hash;
    if (LEGACY_PAGES[hash]) return LEGACY_PAGES[hash];
    return "overview";
  }

  function normalizeHash() {
    var hash = (location.hash || "").replace(/^#\/?/, "");
    if (LEGACY_PAGES[hash] && window.history && window.history.replaceState) {
      window.history.replaceState(null, "", "#/" + LEGACY_PAGES[hash]);
    }
  }

  window.addEventListener("hashchange", function () {
    normalizeHash();
    showPage(currentPage());
  });

  // --------------------------------------------------------------- http
  function api(method, path, body) {
    var options = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) options.body = JSON.stringify(body);
    return fetch(path, options).then(function (resp) { return resp.json(); });
  }

  // ------------------------------------------------------------ overview
  var PHASE_KEYS = { idle: "空闲", starting: "启动中", loaded: "已加载",
    error: "错误" };

  function renderOverview(state) {
    var engine = state.engine || {};
    $("ov-version").textContent = engine.version || "—";
    var phase = PHASE_KEYS[engine.phase] || "空闲";
    var phaseNode = $("ov-phase");
    if (window.CosmoI18n) window.CosmoI18n.rememberSource(phaseNode, phase);
    phaseNode.textContent = phase;
    $("ov-model").textContent = (state.settings || {}).auto_model || "—";
    var models = state.models || [];
    if (models.length) {
      $("ov-model").textContent = models[0].name;
    }
    // The hardware card is live: the machine block of /api/state fills it
    // (spec section 3 gap entry); missing fields degrade to the dash.
    var machine = state.machine || {};
    $("hw-os").textContent = machine.os
      ? (machine.os + (machine.os_release ? " " + machine.os_release : ""))
      : "—";
    $("hw-arch").textContent = machine.arch || "—";
    $("hw-python").textContent = machine.python || "—";
    $("hw-cpus").textContent = machine.cpus == null
      ? "—" : String(machine.cpus);
    // The instruction-set label of the spec's overview entry: the arch
    // string folded onto the two families this launcher targets.
    $("hw-isa").textContent = instructionSetLabel(machine.arch);
  }

  function instructionSetLabel(arch) {
    var value = String(arch || "").toLowerCase();
    if (!value) return "—";
    if (value.indexOf("amd64") >= 0 || value.indexOf("x86_64") >= 0 ||
        value.indexOf("x64") >= 0) return "x86-64";
    if (value.indexOf("arm") === 0 || value.indexOf("aarch64") >= 0) {
      return "ARM64";
    }
    return String(arch);
  }

  // Engine log tail (spec section 3 overview entry): incremental reads of
  // /api/logs keep a bounded tail in the overview card. Log lines are data,
  // not interface copy -- the host carries data-no-translate.
  var logTailTotal = 0;

  function pollLogTail() {
    api("GET", "/api/logs?after=" + logTailTotal).then(function (result) {
      var host = $("overview-log");
      if (!host) return;
      var lines = (result && result.lines) || [];
      var total = (result && result.total) || 0;
      if (typeof total === "number") logTailTotal = total;
      if (!lines.length) return;
      if (logTailTotal === lines.length && host.textContent === "—") {
        host.textContent = "";   // first real tail replaces the placeholder
      }
      for (var i = 0; i < lines.length; i++) {
        var line = document.createElement("div");
        line.setAttribute("data-no-translate", "");
        line.textContent = lines[i];
        host.appendChild(line);
      }
      while (host.children.length > 200) {
        host.removeChild(host.children[0]);
      }
    }).catch(function () { /* the console survives a missed poll */ });
  }

  // ------------------------------------------------- overview selection
  // Spec section 3: the overview carries the choose-engine and choose-model
  // controls -- the installed lists from /api/engines and /api/models, each
  // row offering the existing set-as-current action (activate / pick) and
  // the current item highlighted. Switching the engine version while the
  // engine runs follows the established conflict contract: the activate
  // endpoint answers 409 until the engine stops, so the console asks for
  // confirmation first and stops the engine on acceptance.
  var CONFIRM_SWITCH_TEXT = "引擎正在运行，切换版本需先停止。停止引擎并切换？";

  function makeRowButton(text, handler) {
    var button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", handler);
    return button;
  }

  function fillEngineSelect(view) {
    var host = $("ov-engine-list");
    if (!host) return;
    host.textContent = "";
    var versions = (view || {}).versions || [];
    if (!versions.length) {
      var empty = document.createElement("li");
      empty.textContent = "未安装引擎";
      host.appendChild(empty);
      return;
    }
    for (var i = 0; i < versions.length; i++) {
      (function (item) {
        var row = document.createElement("li");
        row.className = "select-row" + (item.active ? " is-current" : "");
        var label = document.createElement("span");
        label.className = "select-row-name";
        label.textContent = item.version ||
          String(item.path || "").split(/[\\/]/).filter(Boolean).pop() || "?";
        row.appendChild(label);
        if (item.active) {
          var badge = document.createElement("span");
          badge.className = "select-row-badge";
          badge.textContent = "当前";
          row.appendChild(badge);
        } else {
          row.appendChild(makeRowButton("设为当前", function () {
            activateEngineVersion(item.path, "ov-engine-select-state");
          }));
        }
        host.appendChild(row);
      })(versions[i]);
    }
  }

  function fillModelSelect(packages) {
    var host = $("ov-model-list");
    if (!host) return;
    host.textContent = "";
    if (!packages || !packages.length) {
      var empty = document.createElement("li");
      empty.textContent = "暂无模型";
      host.appendChild(empty);
      return;
    }
    for (var i = 0; i < packages.length; i++) {
      (function (item) {
        var row = document.createElement("li");
        row.className = "select-row" + (item.current ? " is-current" : "");
        var label = document.createElement("span");
        label.className = "select-row-name";
        label.textContent = item.name;
        row.appendChild(label);
        if (item.current) {
          var badge = document.createElement("span");
          badge.className = "select-row-badge";
          badge.textContent = "当前";
          row.appendChild(badge);
        } else {
          row.appendChild(makeRowButton("设为当前", function () {
            api("POST", "/api/models/pick", { path: item.path })
              .then(function (result) {
                stateText("ov-model-select-state", !!(result && result.ok),
                          result && result.message);
                refreshOverviewSelects();
              });
          }));
        }
        host.appendChild(row);
      })(packages[i]);
    }
  }

  function refreshOverviewSelects() {
    api("GET", "/api/engines").then(fillEngineSelect)
      .catch(function () { /* the console survives a missed poll */ });
    api("GET", "/api/models").then(function (view) {
      fillModelSelect(view.packages || []);
    }).catch(function () { /* the console survives a missed poll */ });
  }

  function activateEngineVersion(path, stateHost) {
    function doActivate() {
      api("POST", "/api/engines/activate", { path: path })
        .then(function (result) {
          stateText(stateHost, !!(result && result.ok),
                    result && result.message);
          refreshOverviewSelects();
          refreshEngines();
          pollState();
        });
    }
    var engine = (window.COSMO_STATE || {}).engine || {};
    if (engine.phase === "starting" || engine.phase === "loaded") {
      var accepted = window.confirm(t(CONFIRM_SWITCH_TEXT));
      if (!accepted) return;
      api("POST", "/api/engine/stop").then(doActivate);
    } else {
      doActivate();
    }
  }

  function pollState() {
    api("GET", "/api/state").then(function (state) {
      if (state.settings) currentSettings = state.settings;
      renderOverview(state);
      window.COSMO_STATE = state;
      renderEngineState(state);
      renderRunStats();
    }).catch(function () { /* console survives a missed poll */ });
  }

  // ------------------------------------------ merged engine-and-model page
  // Spec section 3 (2026-12-26 user decision): one navigation entry carries
  // both management sections -- the engine section (version list, current
  // engine card, update check, download with mirror choice / progress /
  // cancel, local zip install, removal, set-as-current, per-version
  // environment repair) and the model section (package list, import,
  // set-as-current, source switch, external tool configuration, direct
  // download). Every feature of the former two pages migrates here; the
  // legacy #engines/#models hashes map onto this page (LEGACY_PAGES).
  function refreshManage() {
    refreshEngines();
    refreshModels();
    refreshTools();
  }

  function actionMessage(elementId, message) {
    var host = $(elementId);
    if (!host) return;
    host.textContent = "";
    var span = document.createElement("span");
    // Backend messages are data (paths, versions), not interface copy.
    span.setAttribute("data-no-translate", "");
    span.textContent = message || "";
    host.appendChild(span);
  }

  function manageBadge(text) {
    var badge = document.createElement("span");
    badge.className = "manage-badge";
    badge.textContent = text;
    return badge;
  }

  function sizeLabel(bytes) {
    return bytes == null ? "—" : (bytes / 1073741824).toFixed(1) + " GiB";
  }

  function refreshEngines() {
    api("GET", "/api/engines").then(function (view) {
      var current = $("eng-current");
      if (current) {
        current.textContent = "";
        current.appendChild(makeSpan("当前引擎"));
        var value = document.createElement("span");
        value.setAttribute("data-no-translate", "");
        value.textContent = ": " + (view.current || "未安装引擎");
        current.appendChild(value);
      }
      fillMirrorSelect(view);
      renderEngineVersions(view.versions || []);
      renderEngineDownload(view.download);
    }).catch(function () { /* ignore */ });
  }

  function fillMirrorSelect(view) {
    var select = $("eng-mirror");
    if (!select) return;
    var sources = view.sources || [];
    select.textContent = "";
    for (var i = 0; i < sources.length; i++) {
      var option = document.createElement("option");
      option.value = sources[i].id;
      option.textContent = sources[i].label;
      if (sources[i].active) option.selected = true;
      select.appendChild(option);
    }
  }

  function renderEngineVersions(versions) {
    var list = $("eng-list");
    if (!list) return;
    list.textContent = "";
    if (!versions.length) {
      var empty = document.createElement("li");
      empty.textContent = "未安装引擎";
      list.appendChild(empty);
      return;
    }
    for (var i = 0; i < versions.length; i++) {
      (function (item) {
        var row = document.createElement("li");
        row.className = "manage-row" + (item.active ? " is-current" : "");
        var label = document.createElement("span");
        label.className = "manage-row-label";
        label.setAttribute("data-no-translate", "");
        label.textContent = item.version ||
          String(item.path || "").split(/[\\/]/).filter(Boolean).pop() || "?";
        row.appendChild(label);
        if (item.active) row.appendChild(manageBadge("当前"));
        if (item.newest) row.appendChild(manageBadge("最新"));
        var env = document.createElement("span");
        env.className = "manage-env";
        if (item.environment_ok) {
          env.appendChild(makeSpan("环境正常"));
        } else {
          env.appendChild(makeSpan("环境缺失"));
          var reason = document.createElement("span");
          reason.setAttribute("data-no-translate", "");
          reason.textContent = ": " + (item.environment_reason || "");
          env.appendChild(reason);
        }
        row.appendChild(env);
        var meta = document.createElement("div");
        meta.className = "manage-row-meta";
        meta.setAttribute("data-no-translate", "");
        meta.textContent = (item.path || "—") + " · "
          + sizeLabel(item.size_bytes);
        row.appendChild(meta);
        var actions = document.createElement("span");
        actions.className = "manage-row-actions";
        actions.appendChild(makeRowButton("打开目录", function () {
          api("POST", "/api/engines/reveal", { path: item.path });
        }));
        if (!item.active) {
          // Set-as-current on the merged page follows the same conflict
          // contract as the overview selection: confirm, stop, activate.
          actions.appendChild(makeRowButton("设为当前", function () {
            activateEngineVersion(item.path, "manage-engine-state");
          }));
        }
        actions.appendChild(makeRowButton("修复环境", function () {
          api("POST", "/api/engines/repair", { path: item.path })
            .then(function (result) {
              actionMessage("manage-engine-state", result && result.message);
              refreshEngines();
            });
        }));
        actions.appendChild(makeRowButton("删除", function () {
          api("POST", "/api/engines/remove", { path: item.path,
            delete_files: false }).then(function () {
            refreshEngines();
          });
        }));
        row.appendChild(actions);
        list.appendChild(row);
      })(versions[i]);
    }
  }

  // ------------------------------------------------- download progress
  var DOWNLOAD_STATE_WORDS = { downloading: "下载中", done: "下载完成",
    cancelled: "已取消", error: "错误" };

  function downloadProgressParts(job) {
    var parts = [[DOWNLOAD_STATE_WORDS[job.state] || job.state, false]];
    if (job.state === "downloading" && job.total) {
      parts.push([": " + (job.received / 1048576).toFixed(1) + " / "
        + (job.total / 1048576).toFixed(1) + " MiB", true]);
    } else if (job.message) {
      parts.push([": " + job.message, true]);
    }
    return parts;
  }

  var downloadPollTimer = null;

  function scheduleDownloadPoll() {
    if (downloadPollTimer) return;
    downloadPollTimer = setTimeout(function () {
      downloadPollTimer = null;
      pollDownloads();
    }, 1500);
  }

  function renderEngineDownload(job) {
    var host = $("eng-download-progress");
    if (!host) return;
    host.textContent = "";
    if (!job || job.state === "none") return;
    setSegments(host, downloadProgressParts(job));
    if (job.state === "downloading") scheduleDownloadPoll();
  }

  function renderModelDownload(job) {
    var host = $("model-dl-progress");
    if (!host) return;
    host.textContent = "";
    if (!job || job.state === "none") return;
    setSegments(host, downloadProgressParts(job));
    if (job.state === "downloading") scheduleDownloadPoll();
  }

  function pollDownloads() {
    api("POST", "/api/engines/download/status").then(function (job) {
      if (job && job.state === "downloading") {
        renderEngineDownload(job);
      } else {
        refreshEngines();
      }
    }).catch(function () { /* ignore */ });
    api("POST", "/api/models/download/status").then(function (job) {
      if (job && job.state === "downloading") {
        renderModelDownload(job);
      } else {
        refreshModels();
      }
    }).catch(function () { /* ignore */ });
  }

  function wireManage() {
    $("eng-check").addEventListener("click", function () {
      api("POST", "/api/engines/check").then(function (result) {
        actionMessage("manage-engine-state",
          result && (result.error || result.source || ""));
        refreshEngines();
      });
    });
    $("eng-download").addEventListener("click", function () {
      api("POST", "/api/engines/download").then(function (result) {
        actionMessage("manage-engine-state", result && result.message);
        refreshEngines();
        scheduleDownloadPoll();
      });
    });
    $("eng-download-cancel").addEventListener("click", function () {
      api("POST", "/api/engines/download/cancel")
        .then(function () { scheduleDownloadPoll(); });
    });
    $("eng-import").addEventListener("click", function () {
      api("POST", "/api/engines/import", { zip: $("eng-import-path").value })
        .then(function (result) {
          actionMessage("manage-engine-state", result && result.message);
          refreshEngines();
        });
    });
    var mirrorSelect = $("eng-mirror");
    if (mirrorSelect) mirrorSelect.addEventListener("change", function () {
      api("POST", "/api/settings", { engine_mirror: mirrorSelect.value })
        .then(function (result) {
          if (result && result.settings) currentSettings = result.settings;
          refreshEngines();
        });
    });
    $("model-import").addEventListener("click", function () {
      api("POST", "/api/models/import",
           { path: $("model-import-path").value })
        .then(function (result) {
          actionMessage("manage-model-state", result && result.message);
          refreshModels();
        });
    });
    var sourceSelect = $("model-source");
    if (sourceSelect) sourceSelect.addEventListener("change", function () {
      api("POST", "/api/settings", { model_source: sourceSelect.value })
        .then(function (result) {
          if (result && result.settings) currentSettings = result.settings;
          refreshModels();
        });
    });
    $("model-dl-start").addEventListener("click", function () {
      api("POST", "/api/models/download", {
        repo: $("model-dl-repo").value.trim(),
        filename: $("model-dl-file").value.trim(),
      }).then(function (result) {
        actionMessage("manage-model-state", result && result.message);
        refreshModels();
        scheduleDownloadPoll();
      });
    });
    $("model-dl-cancel").addEventListener("click", function () {
      api("POST", "/api/models/download/cancel")
        .then(function () { scheduleDownloadPoll(); });
    });
    $("tool-configure").addEventListener("click", function () {
      api("POST", "/api/tools/configure", {
        id: $("tool-id").value.trim(),
        path: $("tool-path").value.trim(),
        preset: $("tool-preset").value.trim(),
        harness: $("tool-harness").value.trim(),
      }).then(function (result) {
        actionMessage("manage-model-state", result && result.message);
        refreshTools();
      });
    });
  }

  // ---------------------------------------------------------------- models
  function refreshModels() {
    api("GET", "/api/models").then(function (view) {
      renderModelList(view.packages || []);
      var sourceSelect = $("model-source");
      if (sourceSelect && document.activeElement !== sourceSelect) {
        sourceSelect.value = view.source || "huggingface";
      }
      renderModelDownload(view.download);
    }).catch(function () { /* ignore */ });
  }

  function renderModelList(packages) {
    var list = $("model-list");
    if (!list) return;
    list.textContent = "";
    if (!packages.length) {
      var empty = document.createElement("li");
      empty.textContent = "暂无模型";
      list.appendChild(empty);
      return;
    }
    for (var i = 0; i < packages.length; i++) {
      (function (item) {
        var row = document.createElement("li");
        row.className = "manage-row" + (item.current ? " is-current" : "");
        var label = document.createElement("span");
        label.className = "manage-row-label";
        label.setAttribute("data-no-translate", "");
        label.textContent = item.name;
        row.appendChild(label);
        if (item.current) {
          row.appendChild(manageBadge("当前"));
        } else {
          row.appendChild(makeRowButton("设为当前", function () {
            api("POST", "/api/models/pick", { path: item.path })
              .then(function (result) {
                actionMessage("manage-model-state", result && result.message);
                refreshModels();
                pollState();
              });
          }));
        }
        list.appendChild(row);
      })(packages[i]);
    }
  }

  // ------------------------------------------------------ external tools
  function refreshTools() {
    api("GET", "/api/tools").then(function (view) {
      renderToolsList(view.tools || []);
    }).catch(function () { /* ignore */ });
  }

  function renderToolsList(tools) {
    var list = $("tools-list");
    if (!list) return;
    list.textContent = "";
    if (!tools.length) {
      var empty = document.createElement("li");
      empty.textContent = "暂无工具";
      list.appendChild(empty);
      return;
    }
    for (var i = 0; i < tools.length; i++) {
      (function (item) {
        var row = document.createElement("li");
        row.className = "manage-row";
        var label = document.createElement("span");
        label.className = "manage-row-label";
        label.setAttribute("data-no-translate", "");
        label.textContent = item.id || "?";
        row.appendChild(label);
        row.appendChild(manageBadge(item.eligible ? "符合资格" : "不符合资格"));
        var meta = document.createElement("div");
        meta.className = "manage-row-meta";
        meta.setAttribute("data-no-translate", "");
        meta.textContent = (item.path || "—")
          + (item.reason ? " · " + item.reason : "");
        row.appendChild(meta);
        list.appendChild(row);
      })(tools[i]);
    }
  }

  // ------------------------------------------------------------- monitor
  // Ten equal-width cards with content-adaptive height (spec section 3,
  // F8), fed by /api/hw.
  // Metrics the sampler cannot read show the reason instead of blank
  // (the degradation mode of the fork line);
  // labels are written as source-language copy so the observer keeps
  // translating them, and raw values carry data-no-translate.
  var MONITOR_CARDS = [
    { id: "cpu", label: "CPU 占用" },
    { id: "temp", label: "温度" },
    { id: "mem", label: "内存" },
    { id: "disk", label: "磁盘" },
    { id: "gpuload", label: "GPU 负载" },
    { id: "vram", label: "GPU 显存" },
    { id: "pcie", label: "PCIe 链路" },
    { id: "net", label: "网络" },
    { id: "power", label: "功耗" },
    { id: "battery", label: "电池" },
  ];
  var monitorUnits = "c";

  // Hardware gate of the conditional tenth card: false until a /api/hw
  // snapshot reports an actually present battery, so a desktop machine
  // starts with the card hidden by default.
  var batteryConditionMet = false;

  function batteryCondition(id) {
    return id !== "battery" || batteryConditionMet;
  }

  function cardIdList() {
    var ids = [];
    for (var i = 0; i < MONITOR_CARDS.length; i++) ids.push(MONITOR_CARDS[i].id);
    return ids;
  }

  function cardLabel(id) {
    for (var i = 0; i < MONITOR_CARDS.length; i++) {
      if (MONITOR_CARDS[i].id === id) return MONITOR_CARDS[i].label;
    }
    return id;
  }

  function setSegments(host, parts) {
    // Rebuild one host from [text, isData] pairs; isData segments are raw
    // values (numbers, reasons, model names) and stay untranslated.
    if (!host) return;
    host.textContent = "";
    for (var i = 0; i < parts.length; i++) {
      var span = document.createElement("span");
      span.textContent = parts[i][0];
      if (parts[i][1]) span.setAttribute("data-no-translate", "");
      host.appendChild(span);
    }
  }

  function degraded(host, reason) {
    setSegments(host, [["无数据", false], [": ", true],
                       [reason || "unknown", true]]);
  }

  function reasonFor(snap, item) {
    var list = snap.unavailable || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].item === item) return list[i].reason;
    }
    return "unavailable";
  }

  function fixed(value, digits) {
    if (value == null || isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits);
  }

  function gib(mib) {
    return mib == null ? "—" : (mib / 1024).toFixed(1);
  }

  function gigabytes(bytes) {
    if (bytes == null) return "—";
    return (bytes / 1073741824).toFixed(1) + " GiB";
  }

  function gpuListRow(name, valueText) {
    var row = document.createElement("div");
    row.className = "mon-gpu-row";
    var nameSpan = document.createElement("span");
    nameSpan.className = "mon-gpu-name";
    nameSpan.setAttribute("data-no-translate", "");
    nameSpan.textContent = name;
    var valueSpan = document.createElement("span");
    valueSpan.setAttribute("data-no-translate", "");
    valueSpan.textContent = valueText;
    row.appendChild(nameSpan);
    row.appendChild(valueSpan);
    return row;
  }

  function renderMonitorCards(snap) {
    var gpus = ((snap.gpu || {}).gpus) || [];
    var unit = snap.units === "f" ? "°F" : "°C";
    var i;

    // CPU utilisation
    var cpu = snap.cpu || {};
    setSegments($("mon-cpu-meta"),
      [["核心", false], [" " + String(cpu.count || "?"), true]]);
    if (cpu.usage_pct == null) {
      $("mon-cpu-value").textContent = "—";
      $("mon-cpu-bar").style.width = "0";
      degraded($("mon-cpu-foot"), cpu.usage_reason);
    } else {
      $("mon-cpu-value").textContent = fixed(cpu.usage_pct, 1);
      $("mon-cpu-bar").style.width = Math.min(100, cpu.usage_pct) + "%";
      setSegments($("mon-cpu-foot"),
        [["来源", false], [" " + (cpu.source || "?"), true]]);
    }

    // Temperature: the GPU reading when present; CPU-side sensors are not
    // part of this sampler's key set and report themselves as no-data.
    $("mon-temp-unit").textContent = unit;
    setSegments($("mon-temp-meta"), [["nvidia-smi", true]]);
    // gpus[0] convention: this card reads the first GPU's sensor; the foot
    // names that source index explicitly (audit finding, F7).
    var gpuTemp = gpus.length ? gpus[0].temperature_c : null;
    var gpuTempIndex = gpus.length ? 0 : -1;
    var peaks = snap.peaks || {};
    if (gpuTemp == null) {
      $("mon-temp-value").textContent = "—";
      degraded($("mon-temp-foot"),
        gpus.length ? "gpu reports no temperature"
                    : reasonFor(snap, "gpu"));
    } else {
      $("mon-temp-value").textContent = fixed(gpuTemp, 1);
      setSegments($("mon-temp-foot"),
        [["峰值", false],
         [" " + fixed(peaks.gpu_temperature_c, 1) + " " + unit, true],
         [" · ", true],
         ["来源", false], [" GPU " + gpuTempIndex, true],
         [" · ", true],
         ["CPU 温度", false], [" ", true], ["无数据", false]]);
    }

    // Memory
    var memory = snap.memory || {};
    if (memory.available) {
      $("mon-mem-value").textContent = fixed(memory.used_pct, 1);
      $("mon-mem-bar").style.width = Math.min(100, memory.used_pct || 0) + "%";
      var memFoot = [[gib(memory.used_mib) + " / " + gib(memory.total_mib)
                      + " GiB", true]];
      // The remembered peak joins the foot only once one exists.
      if (peaks.memory_used_mib != null) {
        memFoot.push([" · ", true], ["峰值", false],
                     [" " + gib(peaks.memory_used_mib) + " GiB", true]);
      }
      setSegments($("mon-mem-foot"), memFoot);
      setSegments($("mon-mem-meta"), [[memory.source || "", true]]);
    } else {
      $("mon-mem-value").textContent = "—";
      $("mon-mem-bar").style.width = "0";
      degraded($("mon-mem-foot"), memory.reason);
    }

    // Disk
    var disk = snap.disk || {};
    if (disk.available) {
      $("mon-disk-value").textContent = fixed(disk.used_pct, 1);
      $("mon-disk-bar").style.width = Math.min(100, disk.used_pct || 0) + "%";
      var diskFoot = [[gigabytes(disk.used_bytes) + " / "
                       + gigabytes(disk.total_bytes), true]];
      if (peaks.disk_used_pct != null) {
        diskFoot.push([" · ", true], ["峰值", false],
                      [" " + fixed(peaks.disk_used_pct, 1) + "%", true]);
      }
      setSegments($("mon-disk-foot"), diskFoot);
      setSegments($("mon-disk-meta"), [[disk.source || "", true]]);
    } else {
      $("mon-disk-value").textContent = "—";
      $("mon-disk-bar").style.width = "0";
      degraded($("mon-disk-foot"), disk.reason);
    }

    // Per-GPU lists: load, memory, PCIe link
    var loadHost = $("mon-gpuload-list");
    var vramHost = $("mon-vram-list");
    var pcieHost = $("mon-pcie-list");
    loadHost.textContent = "";
    vramHost.textContent = "";
    pcieHost.textContent = "";
    if (!gpus.length) {
      var gpuReason = reasonFor(snap, "gpu");
      degraded($("mon-gpuload-foot"), gpuReason);
      degraded($("mon-pcie-foot"), gpuReason);
      // The memory foot degrades with the same shared reason (F7).
      degraded($("mon-vram-foot"), gpuReason);
      setSegments($("mon-gpuload-meta"), [["—", true]]);
      setSegments($("mon-vram-meta"), [["—", true]]);
      setSegments($("mon-pcie-meta"), [["—", true]]);
    } else {
      var loadMissing = 0;
      for (i = 0; i < gpus.length; i++) {
        var gpu = gpus[i];
        var label = gpu.name || ("gpu " + i);
        loadHost.appendChild(gpuListRow(label,
          gpu.utilization_pct == null
            ? "—" : fixed(gpu.utilization_pct, 0) + "%"));
        vramHost.appendChild(gpuListRow(label,
          gpu.memory_used_mib == null || gpu.memory_total_mib == null
            ? "—" : gib(gpu.memory_used_mib) + " / "
                    + gib(gpu.memory_total_mib) + " GiB"));
        pcieHost.appendChild(gpuListRow(label,
          gpu.pcie_link_gen == null ? "—" : "Gen " + gpu.pcie_link_gen));
        if (gpu.utilization_pct == null) loadMissing += 1;
      }
      setSegments($("mon-gpuload-meta"), [["nvidia-smi", true]]);
      setSegments($("mon-vram-meta"), [["nvidia-smi", true]]);
      setSegments($("mon-pcie-meta"), [["nvidia-smi", true]]);
      setSegments($("mon-gpuload-foot"), loadMissing
        ? [["无数据", false], [": " + loadMissing, true]] : []);
      setSegments($("mon-pcie-foot"), []);
      // The memory foot carries the used/total sum across the GPUs (F7);
      // a GPU family that reports no memory degrades like its peers.
      var vramUsedSum = null;
      var vramTotalSum = null;
      for (i = 0; i < gpus.length; i++) {
        if (gpus[i].memory_used_mib != null) {
          vramUsedSum = (vramUsedSum || 0) + Number(gpus[i].memory_used_mib);
        }
        if (gpus[i].memory_total_mib != null) {
          vramTotalSum = (vramTotalSum || 0)
                         + Number(gpus[i].memory_total_mib);
        }
      }
      setSegments($("mon-vram-foot"),
        vramUsedSum == null || vramTotalSum == null
          ? [["无数据", false], [": ", true],
             ["gpu reports no memory", true]]
          : [[gib(vramUsedSum) + " / " + gib(vramTotalSum) + " GiB", true]]);
    }

    // Network throughput
    var net = snap.net || {};
    if (!net.available) {
      $("mon-net-value").textContent = "—";
      degraded($("mon-net-foot"), net.reason);
    } else if (net.down_mbps == null) {
      $("mon-net-value").textContent = "—";
      degraded($("mon-net-foot"), net.rate_reason);
    } else {
      $("mon-net-value").textContent = fixed(net.down_mbps, 2);
      setSegments($("mon-net-meta"),
        [["↑ ", true], [fixed(net.up_mbps, 2), true], [" MB/s", true]]);
      setSegments($("mon-net-foot"),
        [["累计", false],
         [" ↓ " + gigabytes(net.total_in_bytes)
          + " · ↑ " + gigabytes(net.total_out_bytes), true]]);
    }

    // Power: GPU draw totals plus the energy integral; CPU package power
    // has no source in this key set and reports itself as no-data.
    var powerTotal = null;
    for (i = 0; i < gpus.length; i++) {
      var draw = gpus[i].power_draw_w;
      if (draw != null) powerTotal = (powerTotal || 0) + Number(draw);
    }
    if (powerTotal == null) {
      $("mon-power-value").textContent = "—";
      degraded($("mon-power-foot"), reasonFor(snap, "gpu"));
    } else {
      $("mon-power-value").textContent = fixed(powerTotal, 1);
      var kwh = (snap.energy_mwh || 0) / 1000000;
      var powerFoot = [["CPU 功耗", false], [" ", true], ["无数据", false],
         [" · ", true],
         ["累计电量", false], [" " + kwh.toFixed(3) + " kWh", true]];
      // The GPU power peak joins the foot only once one exists.
      if (peaks.gpu_power_w != null) {
        powerFoot.push([" · ", true], ["峰值", false],
                       [" " + fixed(peaks.gpu_power_w, 1) + " W", true]);
      }
      setSegments($("mon-power-foot"), powerFoot);
      setSegments($("mon-power-meta"), [["nvidia-smi", true]]);
    }

    // Battery: the hardware-conditional tenth card (spec section 3). The
    // render layer owns its visibility -- no battery (or a failing power
    // status API) hides the card regardless of the persisted hidden list;
    // the board offers it no hide button and the drawer never collects it.
    var battery = snap.battery || {};
    batteryConditionMet = !!battery.available;
    if (battery.available) {
      $("mon-battery-value").textContent = battery.percent == null
        ? "—" : String(battery.percent);
      $("mon-battery-bar").style.width =
        (battery.percent == null ? 0 : Math.min(100, battery.percent)) + "%";
      setSegments($("mon-battery-meta"),
        [[battery.source || "windows-api", true]]);
      setSegments($("mon-battery-foot"),
        [["充电", false], [" ", true],
         [battery.charging ? "充电中" : "未充电", false],
         [" · ", true],
         ["市电", false], [" ", true],
         [battery.ac_line_status === 1 ? "接通" : "断开", false]]);
    } else {
      $("mon-battery-value").textContent = "—";
      $("mon-battery-bar").style.width = "0";
      setSegments($("mon-battery-foot"),
        [["无数据", false], [": ", true],
         [battery.reason || "no battery", true]]);
    }
    var batteryCard = document.querySelector('[data-mc-card="battery"]');
    if (batteryCard && batteryCard.style) {
      if (cardBoard) {
        // The board re-applies order/hidden together with the hardware gate.
        cardBoard.applyLayout();
      } else {
        // No board available: the render layer still forces the hide.
        batteryCard.style.display = battery.available ? "" : "none";
      }
    }
    feedMonitorCharts(snap);
  }

  // ------------------------------------------------- sparkline charts
  // The nine card canvases draw each metric's rolling sampling history.
  // Colours come from the active theme's chart palette variables; the
  // placeholder copy goes through the shared dictionary, and a unit
  // switch resets the histories so mixed unit scales never share a line.
  function resolveChartColor(index) {
    var names = ["--chart-1", "--chart-2", "--chart-3"];
    try {
      var style = window.getComputedStyle(document.documentElement);
      var value = String(style.getPropertyValue(
        names[index % names.length]) || "").trim();
      if (value) return value;
    } catch (exc) { /* fall back to the module palette */ }
    return null;
  }

  function chartUnit(id) {
    if (id === "temp") return monitorUnits === "f" ? "°F" : "°C";
    if (id === "vram") return "GiB";
    if (id === "pcie") return "";
    if (id === "net") return "MB/s";
    if (id === "power") return "W";
    if (id === "battery") return "%";
    return "%";
  }

  function setupMonitorCharts() {
    if (!window.CosmoMonitorCharts || monitorCharts) return;
    monitorCharts = window.CosmoMonitorCharts.createMonitorCharts({
      cardIds: cardIdList(),
      canvasFor: function (id) { return $("mon-" + id + "-chart"); },
      translate: function (text) {
        return window.CosmoI18n
          ? window.CosmoI18n.translate(text, window.CosmoI18n.locale())
          : text;
      },
      colorFor: resolveChartColor,
      unitFor: chartUnit,
    });
  }

  function feedMonitorCharts(snap) {
    if (!monitorCharts) return;
    var gpus = ((snap.gpu || {}).gpus) || [];
    var i;
    function sampleOf(id, value, reason) {
      if (value != null && !isNaN(Number(value))) {
        monitorCharts.record(id, Number(value));
        monitorCharts.setNote(id, null);
      } else {
        monitorCharts.setNote(id, reason || "unavailable");
      }
    }
    // One sample per card, matching the value the card headline shows.
    var cpu = snap.cpu || {};
    sampleOf("cpu", cpu.usage_pct, cpu.usage_reason);
    var gpuTemp = gpus.length ? gpus[0].temperature_c : null;
    sampleOf("temp", gpuTemp,
      gpus.length ? "gpu reports no temperature"
                   : reasonFor(snap, "gpu"));
    var memory = snap.memory || {};
    sampleOf("mem", memory.available ? memory.used_pct : null,
             memory.reason);
    var disk = snap.disk || {};
    sampleOf("disk", disk.available ? disk.used_pct : null,
             disk.reason);
    var loadSum = null;
    for (i = 0; i < gpus.length; i++) {
      if (gpus[i].utilization_pct != null) {
        loadSum = (loadSum || 0) + Number(gpus[i].utilization_pct);
      }
    }
    sampleOf("gpuload", loadSum, reasonFor(snap, "gpu"));
    var vramSum = null;
    for (i = 0; i < gpus.length; i++) {
      if (gpus[i].memory_used_mib != null) {
        vramSum = (vramSum || 0) + Number(gpus[i].memory_used_mib);
      }
    }
    sampleOf("vram", vramSum == null ? null : vramSum / 1024,
             reasonFor(snap, "gpu"));
    sampleOf("pcie", gpus.length ? gpus[0].pcie_link_gen : null,
             reasonFor(snap, "gpu"));
    var net = snap.net || {};
    sampleOf("net", net.available ? net.down_mbps : null,
             net.available ? net.rate_reason : net.reason);
    var powerSum = null;
    for (i = 0; i < gpus.length; i++) {
      if (gpus[i].power_draw_w != null) {
        powerSum = (powerSum || 0) + Number(gpus[i].power_draw_w);
      }
    }
    sampleOf("power", powerSum, reasonFor(snap, "gpu"));
    var battery = snap.battery || {};
    sampleOf("battery",
      battery.available ? battery.percent : null,
      battery.available
        ? (battery.percent == null ? "battery percent unknown" : null)
        : (battery.reason || "no battery"));
    monitorCharts.render();
  }

  function pollMonitor() {
    api("GET", "/api/hw?units=" + monitorUnits).then(function (snap) {
      renderMonitorCards(snap);
    }).catch(function () { /* ignore */ });
  }

  // --------------------------------------------------- card customization
  function readCustomState() {
    return {
      order: (currentSettings.monitor_order || []).slice(),
      hidden: (currentSettings.monitor_hidden || []).slice(),
    };
  }

  function writeCustomState(order, hidden) {
    return api("POST", "/api/settings",
      { monitor_order: order, monitor_hidden: hidden })
      .then(function (result) {
        if (result && result.settings) currentSettings = result.settings;
      });
  }

  function writeAccentColor(color) {
    return api("POST", "/api/settings", { accent_color: color })
      .then(function (result) {
        if (result && result.settings) currentSettings = result.settings;
      });
  }

  function setupCustomization() {
    if (!window.CosmoCardCustomize) return;
    cardBoard = window.CosmoCardCustomize.createCardBoard({
      document: document,
      cardIds: cardIdList(),
      readState: readCustomState,
      writeState: writeCustomState,
      labelFor: cardLabel,
      conditionFor: batteryCondition,
      // The battery card follows its hardware condition, not the user's
      // hidden list: no hide button, no drawer entry (spec section 3).
      hardwareManaged: function (id) { return id === "battery"; },
      panelHost: $("monitor-board"),
      toggleButton: $("mon-board-toggle"),
      gridHost: $("monitor-grid"),
      drawerHost: $("monitor-drawer"),
      drawerListHost: $("monitor-drawer-list"),
    });
    cardBoard.activate();
    accentControl = window.CosmoCardCustomize.createAccentControl({
      document: document,
      readColor: function () { return currentSettings.accent_color || ""; },
      writeColor: writeAccentColor,
      presets: ["#2563eb", "#0e9f6e", "#7c3aed", "#ea580c", "#db2777"],
    });
    accentControl.buildRow($("accent-row"));
  }

  function wireMonitor() {
    var celsius = $("mon-celsius");
    var fahrenheit = $("mon-fahrenheit");
    if (celsius) celsius.addEventListener("click", function () {
      monitorUnits = "c";
      if (monitorCharts) monitorCharts.reset();
      pollMonitor();
    });
    if (fahrenheit) fahrenheit.addEventListener("click", function () {
      monitorUnits = "f";
      if (monitorCharts) monitorCharts.reset();
      pollMonitor();
    });
    setupCustomization();
    setupMonitorCharts();
  }

  // -------------------------------------------------- run page (parameters)
  // Numeric fields map one-to-one onto settings keys; every change is
  // persisted through /api/settings. Temperature has no settings key in
  // the observed key set, so it travels as a per-request parameter only.
  var RUN_FIELDS = [
    ["run-context", "max_context"],
    ["run-vram-reserve", "vram_reserve_mib"],
    ["run-kv-resident", "kv_resident"],
    ["run-max-running", "max_running"],
  ];

  function makeSpan(text) {
    // Source-language copy: the observer translates it in place.
    var span = document.createElement("span");
    span.textContent = text;
    return span;
  }

  function stateText(elementId, ok, detail) {
    var host = $(elementId);
    if (!host) return;
    host.textContent = "";
    host.appendChild(makeSpan(ok ? "已保存" : "保存失败"));
    if (detail) {
      var tail = document.createElement("span");
      tail.textContent = ": " + detail;
      host.appendChild(tail);
    }
  }

  function refreshRunPage() {
    api("GET", "/api/settings").then(function (view) {
      var settings = view.settings || {};
      for (var i = 0; i < RUN_FIELDS.length; i++) {
        var input = $(RUN_FIELDS[i][0]);
        if (input && document.activeElement !== input) {
          input.value = settings[RUN_FIELDS[i][1]];
        }
      }
      var temperature = $("run-temperature");
      if (temperature && document.activeElement !== temperature) {
        temperature.value = chatParams.temperature;
      }
    }).catch(function () { /* ignore */ });
    api("GET", "/api/models").then(function (view) {
      var select = $("run-model");
      if (!select) return;
      select.textContent = "";
      var packages = view.packages || [];
      if (!packages.length) {
        var option = document.createElement("option");
        option.textContent = "暂无模型";
        select.appendChild(option);
        return;
      }
      for (var i = 0; i < packages.length; i++) {
        var option = document.createElement("option");
        option.value = packages[i].path;
        option.textContent = packages[i].name;
        if (packages[i].current) option.selected = true;
        select.appendChild(option);
      }
    }).catch(function () { /* ignore */ });
  }

  function wireRunPage() {
    var select = $("run-model");
    if (select) select.addEventListener("change", function () {
      var path = select.value;
      if (!path) return;
      api("POST", "/api/models/pick", { path: path }).then(function (result) {
        stateText("run-form-state", !!(result && result.ok),
                  result && result.ok ? "" : (result && result.message));
        refreshRunPage();
      });
    });
    for (var i = 0; i < RUN_FIELDS.length; i++) {
      (function (elementId, key) {
        var input = $(elementId);
        if (!input) return;
        input.addEventListener("change", function () {
          var number = Number(input.value);
          if (input.value.trim() === "" || isNaN(number) || number < 0) {
            stateText("run-form-state", false, key);
            return;
          }
          var patch = {};
          patch[key] = Math.floor(number);
          api("POST", "/api/settings", patch).then(function (result) {
            var ok = result && result.ok !== false && !result.error;
            stateText("run-form-state", ok, ok ? "" : result && result.error);
          }).catch(function () {
            stateText("run-form-state", false, key);
          });
        });
      })(RUN_FIELDS[i][0], RUN_FIELDS[i][1]);
    }
    var temperature = $("run-temperature");
    if (temperature) temperature.addEventListener("change", function () {
      var number = Number(temperature.value);
      if (!isNaN(number) && number >= 0) chatParams.temperature = number;
    });
  }

  // ------------------------------------------------- run page (engine card)
  var lastEngineSignature = "";

  function renderEngineState(state) {
    var host = $("run-engine-state");
    if (!host) return;
    var engine = (state && state.engine) || {};
    var signature = [engine.version, engine.phase, engine.pid].join("|");
    if (signature === lastEngineSignature) return;
    lastEngineSignature = signature;
    host.textContent = "";
    var rows = [["版本", engine.version || "—"],
                ["相位", PHASE_KEYS[engine.phase] || "空闲"],
                ["PID", engine.pid == null ? "—" : String(engine.pid)]];
    for (var i = 0; i < rows.length; i++) {
      if (i > 0) {
        var gap = document.createElement("span");
        gap.textContent = " · ";
        host.appendChild(gap);
      }
      host.appendChild(makeSpan(rows[i][0]));
      var sep = document.createElement("span");
      sep.textContent = ": ";
      host.appendChild(sep);
      var value = document.createElement("span");
      value.className = "stat-value";
      if (window.CosmoI18n) {
        window.CosmoI18n.rememberSource(value, rows[i][1]);
      }
      value.textContent = rows[i][1];
      host.appendChild(value);
    }
  }

  var lastStatsSignature = "";

  function renderRunStats() {
    var host = $("run-stats");
    if (!host) return;
    var signature = JSON.stringify(lastChatStats || null);
    if (signature === lastStatsSignature) return;
    lastStatsSignature = signature;
    host.textContent = "";
    if (!lastChatStats) {
      host.appendChild(makeSpan("暂无回复"));
      return;
    }
    var stats = lastChatStats;
    var rows = [];
    if (stats.latency_seconds != null) {
      rows.push(["总延迟", stats.latency_seconds + "s"]);
    }
    if (stats.ttft_ms != null) {
      rows.push(["首 token 延迟", stats.ttft_ms + "ms"]);
    }
    if (stats.decode_tps != null) {
      rows.push(["解码速度", stats.decode_tps + " tok/s"]);
    }
    // Prefill speed mirrors the decode speed row; engines that do not
    // report prompt throughput get the placeholder instead of a silent gap.
    rows.push(["预填充速度",
               stats.prompt_tps != null
                 ? stats.prompt_tps + " tok/s" : "—"]);
    if (stats.total_tokens != null) {
      rows.push(["词元", String(stats.total_tokens)]);
    }
    for (var i = 0; i < rows.length; i++) {
      var row = document.createElement("div");
      row.className = "stat-row";
      row.appendChild(makeSpan(rows[i][0]));
      var sep = document.createElement("span");
      sep.textContent = ": ";
      row.appendChild(sep);
      var value = document.createElement("span");
      value.className = "stat-value";
      value.textContent = rows[i][1];
      row.appendChild(value);
      host.appendChild(row);
    }
  }

  // ----------------------------------------------------------- lifecycle
  function wireLifecycle() {
    var pairs = [["ov-start", "start"], ["ov-restart", "restart"],
      ["ov-stop", "stop"], ["run-start", "start"], ["run-restart", "restart"],
      ["run-stop", "stop"]];
    for (var i = 0; i < pairs.length; i++) {
      (function (buttonId, action) {
        var button = $(buttonId);
        if (!button) return;
        button.addEventListener("click", function () {
          api("POST", "/api/engine/" + action).then(function (result) {
            if (buttonId.indexOf("run-") === 0) {
              var host = $("run-action-state");
              if (host) host.textContent = (result && result.message) || "";
            }
            pollState();
          });
        });
      })(pairs[i][0], pairs[i][1]);
    }
    $("ov-refresh").addEventListener("click", function () {
      pollState();
      refreshOverviewSelects();
    });
  }

  // ---------------------------------------------------------------- chat
  var chatHistory = [];          // full conversation sent to /api/chat
  var chatTotals = { turns: 0, latencySum: 0, tokens: 0 };
  var chatPending = false;
  var lastChatStats = null;      // stats of the most recent successful reply
  var chatParams = { temperature: 0.7 };

  function appendChatItem(role) {
    var log = $("chat-log");
    var item = document.createElement("li");
    item.className = "chat-msg " + role;
    var body = document.createElement("div");
    body.className = "chat-body";
    // Conversation content is data, not interface copy: the observer must
    // not translate inside it or learn sources from it.
    body.setAttribute("data-no-translate", "");
    item.appendChild(body);
    log.appendChild(item);
    log.scrollTop = log.scrollHeight;
    return { item: item, body: body };
  }

  function revealText(body, text) {
    // The relay contract (spec section 4) returns the whole reply at once;
    // the console streams it out chunk by chunk so the typing feel stays
    // honest about what has actually been received.
    var index = 0;
    var step = Math.max(1, Math.ceil(text.length / 80));
    var timer = setInterval(function () {
      index = Math.min(text.length, index + step);
      body.textContent = text.slice(0, index);
      var log = $("chat-log");
      if (log) log.scrollTop = log.scrollHeight;
      if (index >= text.length) clearInterval(timer);
    }, 25);
  }

  function appendReplyMeta(item, stats) {
    if (!stats) return;
    var meta = document.createElement("div");
    meta.className = "chat-meta";
    var parts = [];
    if (stats.latency_seconds != null) {
      parts.push(["延迟", stats.latency_seconds + "s"]);
    }
    if (stats.ttft_ms != null) {
      parts.push(["首 token 延迟", stats.ttft_ms + "ms"]);
    }
    if (stats.decode_tps != null) {
      parts.push(["解码速度", stats.decode_tps + " tok/s"]);
    }
    if (stats.total_tokens != null) {
      parts.push(["词元", String(stats.total_tokens)]);
    }
    for (var i = 0; i < parts.length; i++) {
      if (i > 0) {
        var gap = document.createElement("span");
        gap.textContent = " · ";
        meta.appendChild(gap);
      }
      meta.appendChild(makeSpan(parts[i][0]));
      var value = document.createElement("span");
      value.textContent = ": " + parts[i][1];
      meta.appendChild(value);
    }
    item.appendChild(meta);
  }

  function updateChatSummary() {
    var host = $("chat-summary");
    if (!host) return;
    host.textContent = "";
    if (!chatTotals.turns) {
      host.appendChild(makeSpan("—"));
      return;
    }
    var average = (chatTotals.latencySum / chatTotals.turns).toFixed(2);
    host.appendChild(makeSpan(String(chatTotals.turns)));
    host.appendChild(makeSpan("轮"));
    host.appendChild(makeSpan(" · "));
    host.appendChild(makeSpan("平均延迟"));
    host.appendChild(makeSpan(" " + average + "s · "));
    host.appendChild(makeSpan("累计词元"));
    host.appendChild(makeSpan(" " + chatTotals.tokens));
  }

  function sendChatTurn() {
    var input = $("chat-input");
    var text = input.value.trim();
    if (!text || chatPending) return;
    chatPending = true;
    input.value = "";
    chatHistory.push({ role: "user", content: text });
    appendChatItem("user").body.textContent = text;
    var ref = appendChatItem("assistant");
    var status = document.createElement("div");
    status.className = "chat-status";
    status.appendChild(makeSpan("等待引擎回复…"));
    ref.item.appendChild(status);
    api("POST", "/api/chat", {
      messages: chatHistory.slice(),
      temperature: chatParams.temperature,
    }).then(function (result) {
      chatPending = false;
      if (result && result.ok) {
        lastChatStats = result.stats || null;
        chatHistory.push({ role: "assistant", content: result.reply });
        chatTotals.turns += 1;
        var latency = result.stats && result.stats.latency_seconds;
        if (typeof latency === "number") chatTotals.latencySum += latency;
        var tokens = result.stats && result.stats.total_tokens;
        if (typeof tokens === "number") chatTotals.tokens += tokens;
        ref.item.removeChild(status);
        revealText(ref.body, result.reply || "");
        appendReplyMeta(ref.item, result.stats);
        updateChatSummary();
        renderRunStats();
      } else {
        ref.item.removeChild(status);
        var error = document.createElement("div");
        error.className = "chat-error";
        error.textContent =
          (result && (result.message || result.error)) || "engine error";
        ref.body.appendChild(error);
      }
    }).catch(function () {
      chatPending = false;
      ref.item.removeChild(status);
      var error = document.createElement("div");
      error.className = "chat-error";
      error.textContent = "request failed";
      ref.body.appendChild(error);
    });
  }

  function wireChat() {
    $("chat-send").addEventListener("click", sendChatTurn);
    $("chat-input").addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendChatTurn();
      }
    });
    $("chat-clear").addEventListener("click", function () {
      chatHistory = [];
      chatTotals = { turns: 0, latencySum: 0, tokens: 0 };
      $("chat-log").textContent = "";
      updateChatSummary();
    });
    updateChatSummary();
  }

  // ----------------------------------------------------------- settings
  function loadSettingsForm() {
    api("GET", "/api/settings").then(function (view) {
      var settings = view.settings || {};
      $("set-theme").value = settings.theme || "auto";
      $("set-locale").value = settings.locale || "system";
      $("set-web-lan").checked = !!settings.web_lan;
      $("set-web-token").value = settings.web_token || "";
      $("set-autostart").checked = !!settings.autostart;
    });
  }

  // "auto" follows the system palette; the DOM always carries the resolved
  // light/dark value so the stylesheets only need those two variants.
  var systemDarkQuery = window.matchMedia
    ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function resolveTheme(theme) {
    if (theme === "light" || theme === "dark") return theme;
    return systemDarkQuery && systemDarkQuery.matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", resolveTheme(theme));
  }

  if (systemDarkQuery && systemDarkQuery.addEventListener) {
    systemDarkQuery.addEventListener("change", function () {
      applyTheme(currentSettings.theme);
    });
  }

  function wireSettings() {
    $("set-save").addEventListener("click", function () {
      var changes = {
        theme: $("set-theme").value,
        locale: $("set-locale").value,
        web_lan: $("set-web-lan").checked,
        web_token: $("set-web-token").value,
        autostart: $("set-autostart").checked,
      };
      api("POST", "/api/settings", changes).then(function (result) {
        if (result && result.settings) currentSettings = result.settings;
        applyTheme(changes.theme);
        applyResolvedLocale(changes.locale);
      });
    });
    $("set-cancel").addEventListener("click", function () { loadSettingsForm(); });
    $("set-locale").addEventListener("change", function () {
      applyResolvedLocale($("set-locale").value);
    });
    $("set-fix").addEventListener("click", function () {
      api("POST", "/api/fix/run").then(function () { pollFix(); });
    });
  }

  function pollFix() {
    api("GET", "/api/fix/status").then(function (status) {
      $("set-fix-status").textContent = JSON.stringify(status.steps || []);
      if (status.state === "running") setTimeout(pollFix, 800);
    });
  }

  // --------------------------------------------------------------- login
  var sessionToken = null;

  function refreshSession() {
    api("GET", "/api/session").then(function (session) {
      $("btn-login").hidden = !!session.logged_in;
      $("btn-logout").hidden = !session.logged_in;
      $("login-panel").hidden = !!session.logged_in;
    });
  }

  function wireSession() {
    $("btn-login").addEventListener("click", function () {
      $("login-panel").hidden = false;
      $("login-password").focus();
    });
    $("btn-login-send").addEventListener("click", function () {
      api("POST", "/api/session", {
        action: "login", password: $("login-password").value,
      }).then(function (result) {
        if (result && result.token) sessionToken = result.token;
        refreshSession();
      });
    });
    $("btn-logout").addEventListener("click", function () {
      api("POST", "/api/session", { action: "logout", token: sessionToken })
        .then(function () { sessionToken = null; refreshSession(); });
    });
  }

  // ------------------------------------------------------------ heartbeat
  // The watchdog (spec section 6) reads the console's liveness from these
  // beats; a visible tab counts as an open window.
  function sendHeartbeat() {
    api("POST", "/api/heartbeat", {
      window_open: document.visibilityState === "visible",
    }).catch(function () { /* the console survives a missed beat */ });
  }

  function wireHeartbeat() {
    sendHeartbeat();
    setInterval(sendHeartbeat, 15000);
    document.addEventListener("visibilitychange", sendHeartbeat);
  }

  // ------------------------------------------------------------ language
  function resolveSystemLocale() {
    var tag = (navigator.language || "en").toLowerCase().replace("_", "-");
    if (tag.indexOf("zh") === 0) {
      return (tag.indexOf("tw") >= 0 || tag.indexOf("hk") >= 0 ||
        tag.indexOf("mo") >= 0 || tag.indexOf("hant") >= 0) ? "zh-TW" : "zh-CN";
    }
    if (tag.indexOf("ja") === 0) return "ja";
    return "en";
  }

  function applyResolvedLocale(preferred) {
    var locale = (preferred === "system") ? resolveSystemLocale() : preferred;
    if (window.CosmoI18n) window.CosmoI18n.apply(locale);
    if (monitorCharts) monitorCharts.render();
  }

  // ----------------------------------------------------------------- boot
  function boot() {
    if (window.CosmoI18n) window.CosmoI18n.start();
    api("GET", "/api/settings").then(function (view) {
      var settings = view.settings || {};
      currentSettings = settings;
      applyTheme(settings.theme);
      applyResolvedLocale(settings.locale || "system");
      if (accentControl) {
        accentControl.apply();
        accentControl.syncPicker();
      }
      if (cardBoard) cardBoard.activate();
    });
    wireManage();
    wireLifecycle();
    wireRunPage();
    wireChat();
    wireSettings();
    wireSession();
    wireHeartbeat();
    loadSettingsForm();
    refreshSession();
    wireMonitor();
    showPage(currentPage());
    pollState();
    pollTimer = setInterval(function () {
      pollState();
      if (currentPage() === "monitor") pollMonitor();
      if (currentPage() === "overview") pollLogTail();
    }, 2000);
  }

  // Test hook: the Node console-render harness (tests/js/console_render_
  // harness.js) drives these render functions against a stub DOM; a browser
  // never reads this object.
  window.CosmoConsoleInternals = {
    cards: MONITOR_CARDS,
    renderMonitorCards: renderMonitorCards,
    renderOverview: renderOverview,
    renderRunStats: renderRunStats,
    fillEngineSelect: fillEngineSelect,
    fillModelSelect: fillModelSelect,
    activateEngineVersion: activateEngineVersion,
    currentPage: currentPage,
    refreshManage: refreshManage,
    renderEngineVersions: renderEngineVersions,
    renderModelList: renderModelList,
    renderToolsList: renderToolsList,
    fillMirrorSelect: fillMirrorSelect,
    renderEngineDownload: renderEngineDownload,
    renderModelDownload: renderModelDownload,
    downloadProgressParts: downloadProgressParts,
    setLastChatStats: function (stats) { lastChatStats = stats; },
    cardConditionFor: batteryCondition,
    batteryConditionMet: function () { return batteryConditionMet; },
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
