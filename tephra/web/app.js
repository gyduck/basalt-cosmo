// Console controller: hash routing, state polling, settings forms, login,
// and language application on top of window.TephraI18n.
(function () {
  "use strict";

  var PAGES = ["overview", "engines", "models", "run", "chat", "monitor",
    "settings"];
  var pollTimer = null;

  function $(id) { return document.getElementById(id); }

  function t(text) {
    return window.TephraI18n ? window.TephraI18n.translate(text,
      window.TephraI18n.locale()) : text;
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
    if (name === "engines") refreshEngines();
    if (name === "models") refreshModels();
    if (name === "run") refreshRunPage();
    if (name === "monitor") pollMonitor();
  }

  function currentPage() {
    var hash = (location.hash || "").replace(/^#\/?/, "");
    return PAGES.indexOf(hash) >= 0 ? hash : "overview";
  }

  window.addEventListener("hashchange", function () { showPage(currentPage()); });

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
    if (window.TephraI18n) window.TephraI18n.rememberSource(phaseNode, phase);
    phaseNode.textContent = phase;
    $("ov-model").textContent = (state.settings || {}).auto_model || "—";
    var models = state.models || [];
    if (models.length) {
      $("ov-model").textContent = models[0].name;
    }
  }

  function pollState() {
    api("GET", "/api/state").then(function (state) {
      renderOverview(state);
      window.TEPHRA_STATE = state;
      renderEngineState(state);
      renderRunStats();
    }).catch(function () { /* console survives a missed poll */ });
  }

  // ------------------------------------------------------------- engines
  function refreshEngines() {
    api("GET", "/api/engines").then(function (view) {
      var current = $("eng-current");
      current.textContent = view.current || "未安装引擎";
      var list = $("eng-list");
      list.textContent = "";
      var versions = view.versions || [];
      if (!versions.length) {
        var empty = document.createElement("li");
        empty.textContent = "未安装引擎";
        list.appendChild(empty);
        return;
      }
      for (var i = 0; i < versions.length; i++) {
        (function (item) {
          var row = document.createElement("li");
          var label = document.createElement("span");
          label.textContent = (item.version || "?") + (item.active ? " *" : "");
          var reveal = document.createElement("button");
          reveal.type = "button";
          reveal.textContent = "打开目录";
          reveal.addEventListener("click", function () {
            api("POST", "/api/engines/reveal", { path: item.path });
          });
          var activate = document.createElement("button");
          activate.type = "button";
          activate.textContent = "设为当前";
          activate.addEventListener("click", function () {
            api("POST", "/api/engines/activate", { path: item.path });
          });
          var remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = "删除";
          remove.addEventListener("click", function () {
            api("POST", "/api/engines/remove", { path: item.path,
              delete_files: false });
          });
          row.appendChild(label);
          row.appendChild(reveal);
          row.appendChild(activate);
          row.appendChild(remove);
          list.appendChild(row);
        })(versions[i]);
      }
    }).catch(function () { /* ignore */ });
  }

  function wireEngines() {
    $("eng-check").addEventListener("click", function () {
      api("POST", "/api/engines/check").then(refreshEngines);
    });
    $("eng-download").addEventListener("click", function () {
      api("POST", "/api/engines/download").then(refreshEngines);
    });
    $("eng-import").addEventListener("click", function () {
      api("POST", "/api/engines/import", { zip: $("eng-import-path").value })
        .then(refreshEngines);
    });
  }

  // ---------------------------------------------------------------- models
  function refreshModels() {
    api("GET", "/api/models").then(function (view) {
      var list = $("model-list");
      if (!list) return;
      list.textContent = "";
      var packages = view.packages || [];
      if (!packages.length) {
        var empty = document.createElement("li");
        empty.textContent = "暂无模型";
        list.appendChild(empty);
        return;
      }
      for (var i = 0; i < packages.length; i++) {
        (function (item) {
          var row = document.createElement("li");
          var label = document.createElement("span");
          label.textContent = item.name + (item.current ? " *" : "");
          var pick = document.createElement("button");
          pick.type = "button";
          pick.textContent = "设为当前";
          pick.addEventListener("click", function () {
            api("POST", "/api/models/pick", { path: item.path })
              .then(refreshModels);
          });
          row.appendChild(label);
          row.appendChild(pick);
          list.appendChild(row);
        })(packages[i]);
      }
    }).catch(function () { /* ignore */ });
  }

  // ------------------------------------------------------------- monitor
  var monitorUnits = "c";

  function pollMonitor() {
    api("GET", "/api/hw?units=" + monitorUnits).then(function (snap) {
      var out = $("monitor-out");
      if (!out) return;
      var lines = [];
      var gpus = (snap.gpu || {}).gpus || [];
      for (var i = 0; i < gpus.length; i++) {
        var gpu = gpus[i];
        lines.push((gpu.name || "gpu") + ": " +
          (gpu.temperature_c == null ? "?" : gpu.temperature_c) +
          (monitorUnits === "f" ? "F" : "C") + " / " +
          (gpu.power_draw_w == null ? "?" : gpu.power_draw_w) + "W" +
          (gpu.memory_used_mib == null ? "" :
            " / " + gpu.memory_used_mib + "MiB"));
      }
      var memory = snap.memory || {};
      if (memory.available) {
        lines.push("mem: " + memory.used_mib + "/" + memory.total_mib + " MiB");
      }
      var disk = snap.disk || {};
      if (disk.available) {
        lines.push("disk: " + disk.used_pct + "%");
      }
      var battery = snap.battery || {};
      if (battery.available) {
        lines.push("battery: " +
          (battery.percent == null ? "?" : battery.percent) + "%" +
          (battery.charging ? " charging" : "") +
          (battery.ac_line_status === 1 ? " on ac" : " on battery"));
      }
      var unavailable = snap.unavailable || [];
      for (var j = 0; j < unavailable.length; j++) {
        lines.push(unavailable[j].item + ": " + unavailable[j].reason);
      }
      out.textContent = lines.length ? lines.join("\n") : "—";
    }).catch(function () { /* ignore */ });
  }

  function wireMonitor() {
    var celsius = $("mon-celsius");
    var fahrenheit = $("mon-fahrenheit");
    if (celsius) celsius.addEventListener("click", function () {
      monitorUnits = "c"; pollMonitor();
    });
    if (fahrenheit) fahrenheit.addEventListener("click", function () {
      monitorUnits = "f"; pollMonitor();
    });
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
      if (window.TephraI18n) {
        window.TephraI18n.rememberSource(value, rows[i][1]);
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
    $("ov-refresh").addEventListener("click", pollState);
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

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme || "auto");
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
      api("POST", "/api/settings", changes).then(function () {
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
    if (window.TephraI18n) window.TephraI18n.apply(locale);
  }

  // ----------------------------------------------------------------- boot
  function boot() {
    if (window.TephraI18n) window.TephraI18n.start();
    api("GET", "/api/settings").then(function (view) {
      var settings = view.settings || {};
      applyTheme(settings.theme);
      applyResolvedLocale(settings.locale || "system");
    });
    wireEngines();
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
    }, 2000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();

