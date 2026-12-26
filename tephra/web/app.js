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
    $("ov-phase").textContent = t(PHASE_KEYS[engine.phase] || "空闲");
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
    }).catch(function () { /* console survives a missed poll */ });
  }

  // ------------------------------------------------------------- engines
  function refreshEngines() {
    api("GET", "/api/engines").then(function (view) {
      var current = $("eng-current");
      current.textContent = view.current || t("未安装引擎");
      var list = $("eng-list");
      list.textContent = "";
      var versions = view.versions || [];
      if (!versions.length) {
        var empty = document.createElement("li");
        empty.textContent = t("未安装引擎");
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
          reveal.textContent = t("打开目录");
          reveal.addEventListener("click", function () {
            api("POST", "/api/engines/reveal", { path: item.path });
          });
          var activate = document.createElement("button");
          activate.type = "button";
          activate.textContent = t("设为当前");
          activate.addEventListener("click", function () {
            api("POST", "/api/engines/activate", { path: item.path });
          });
          var remove = document.createElement("button");
          remove.type = "button";
          remove.textContent = t("删除");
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
        empty.textContent = t("暂无模型");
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
          pick.textContent = t("设为当前");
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
          api("POST", "/api/engine/" + action).then(pollState);
        });
      })(pairs[i][0], pairs[i][1]);
    }
    $("ov-refresh").addEventListener("click", pollState);
  }

  // ---------------------------------------------------------------- chat
  function wireChat() {
    $("chat-send").addEventListener("click", function () {
      var input = $("chat-input");
      var text = input.value.trim();
      if (!text) return;
      var log = $("chat-log");
      var entry = document.createElement("li");
      entry.textContent = text;
      log.appendChild(entry);
      api("POST", "/api/chat", { messages: [{ role: "user", content: text }] })
        .then(function (result) {
          var reply = document.createElement("li");
          reply.textContent = (result && result.reply) || JSON.stringify(result);
          log.appendChild(reply);
        })
        .catch(function () {
          var reply = document.createElement("li");
          reply.textContent = "{ error: true }";
          log.appendChild(reply);
        });
      input.value = "";
    });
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
    wireChat();
    wireSettings();
    wireSession();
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

