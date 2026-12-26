// In-place interface translation (spec section 8).
//
// The DOM holds source-language (zh-CN) text. A dictionary per locale maps
// "source -> translation"; a MutationObserver re-applies translations to
// newly added nodes. Each node remembers its source text, so switching
// languages back and forth always restores exactly -- no residue, no
// freeze: the observer's loop guard compares the live node value against
// the expected translation of the remembered source before acting again.
//
// The factory below is what the page evaluates. It is also callable with
// an injected environment (dictionary, DOM, observer factory), which is how
// the Node-level module tests drive this logic without a browser.
function createTephraI18n(env) {
  "use strict";

  var win = env.window;
  var doc = env.document;
  var DICT = win.TEPHRA_I18N || {};
  var sourceMemory = new WeakMap();   // node -> original source text
  var currentLocale = "zh-CN";

  function translateText(text, locale) {
    if (locale === "zh-CN") return text;
    var table = DICT[locale];
    if (!table) return text;                       // missing dictionary: keep source
    return Object.prototype.hasOwnProperty.call(table, text) ? table[text] : text;
  }

  function isVerbatim(node) {
    // Conversation data and other verbatim content carries
    // data-no-translate on itself or an ancestor; the observer leaves it
    // alone and never learns a source for it.
    if (!node || !node.closest) return false;
    return !!node.closest("[data-no-translate]");
  }

  function translateTextNode(node, locale) {
    if (node.nodeType !== 3) return;
    var text = node.nodeValue;
    if (!text || !text.trim()) return;
    if (isVerbatim(node.parentElement)) return;
    if (!sourceMemory.has(node)) sourceMemory.set(node, text);
    var target = translateText(sourceMemory.get(node), locale);
    if (node.nodeValue !== target) node.nodeValue = target;
  }

  function translatePlaceholder(el, locale) {
    if (!el.getAttribute) return;
    var value = el.getAttribute("placeholder");
    if (value == null) return;
    if (isVerbatim(el)) return;
    if (!sourceMemory.has(el)) sourceMemory.set(el, value);
    el.setAttribute("placeholder", translateText(sourceMemory.get(el), locale));
  }

  function rememberSource(node, text) {
    // Re-educate a node whose live content the controller just replaced:
    // the next language switch restores this text, not a stale one.
    sourceMemory.set(node, text);
  }

  function translateSubtree(root, locale) {
    translatePlaceholder(root, locale);
    var walker = doc.createTreeWalker(root, env.NodeFilter.SHOW_TEXT, null);
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (var i = 0; i < nodes.length; i++) translateTextNode(nodes[i], locale);
    // placeholders live on descendant elements, not text nodes; walk them
    // too so every field hint follows the language like the prose does.
    var elementWalker = doc.createTreeWalker(root, env.NodeFilter.SHOW_ELEMENT, null);
    var hosts = [];
    while (elementWalker.nextNode()) hosts.push(elementWalker.currentNode);
    for (var j = 0; j < hosts.length; j++) translatePlaceholder(hosts[j], locale);
  }

  function apply(locale) {
    currentLocale = locale;
    translateSubtree(doc.body, locale);
    doc.documentElement.setAttribute("lang", locale);
  }

  var observer = new env.MutationObserver(function (records) {
    var pending = [];
    for (var i = 0; i < records.length; i++) {
      var record = records[i];
      if (record.type === "childList") {
        for (var j = 0; j < record.addedNodes.length; j++) {
          pending.push(record.addedNodes[j]);
        }
      } else if (record.type === "characterData") {
        pending.push(record.target);
      }
    }
    for (var k = 0; k < pending.length; k++) {
      var node = pending[k];
      if (node.nodeType === 1) {
        translateSubtree(node, currentLocale);
      } else if (node.nodeType === 3) {
        // loop guard: only re-translate when the value is not already the
        // expected translation of the remembered source (our own writes
        // are delivered asynchronously and must not retrigger us).
        if (sourceMemory.has(node)) {
          var expected = translateText(sourceMemory.get(node), currentLocale);
          if (node.nodeValue !== expected) translateTextNode(node, currentLocale);
        } else {
          translateTextNode(node, currentLocale);
        }
      }
    }
  });

  win.TephraI18n = {
    apply: apply,
    translate: translateText,
    rememberSource: rememberSource,
    locale: function () { return currentLocale; },
    start: function () {
      observer.observe(doc.body,
        { subtree: true, childList: true, characterData: true });
    },
  };
  return win.TephraI18n;
}

(function () {
  if (typeof window === "undefined" || typeof document === "undefined") {
    return;   // Node harness context: the factory is picked up via module.exports
  }
  createTephraI18n({
    window: window,
    document: document,
    MutationObserver: MutationObserver,
    NodeFilter: NodeFilter,
  });
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = { createTephraI18n: createTephraI18n };
}

