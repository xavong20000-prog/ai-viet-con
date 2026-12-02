/* menu-hide.js - the owner hides features the office does not use (server: menu_hide.py, settings.json `menu`).

   AI Viet Con brief: the menu was crowded with chat apps the office never uses (Discord, Lark, WeChat, WhatsApp,
   Slack...). Settings > Menu now has two checklists:
     - Pages: ticked = shown on the side menu. console.js asks JavisMenuHide.pageHidden(id) in railGroups().
     - Channels: ticked = offered in the Admin channels tabs and in "Add account" of the Chatbot page.
   Hiding is display only: nothing is switched off, disconnected or deleted, and ticking an item again brings it back.
   Chat, Settings and Account always stay (the server refuses to hide them too).

   The lists are cached in localStorage so the rail is right before the server answers. Every change fires
   "javis:menu-hide". Every string goes through t() (dashboard/i18n vi.json + en.json). No em dash in this file. */
(function (root) {
  "use strict";

  var CACHE_KEY = "javis.menu.hidden";
  var ALWAYS_SHOWN = ["chat", "settings", "account"];
  var state = { pages: [], channels: [] };

  function cleanList(x) {
    var out = [];
    (Array.isArray(x) ? x : []).forEach(function (v) {
      if (typeof v !== "string") return;
      var s = v.trim().toLowerCase();
      if (/^[a-z0-9_-]{1,40}$/.test(s) && out.indexOf(s) < 0) out.push(s);
    });
    return out;
  }
  function adopt(menu) {
    var m = menu && typeof menu === "object" ? menu : {};
    state.pages = cleanList(m.hidden_pages).filter(function (id) { return ALWAYS_SHOWN.indexOf(id) < 0; });
    state.channels = cleanList(m.hidden_channels);
    return state;
  }
  function pageHidden(id) { return state.pages.indexOf(String(id || "")) >= 0; }
  function channelHidden(id) { return state.channels.indexOf(String(id || "").toLowerCase()) >= 0; }

  var api = {
    ALWAYS_SHOWN: ALWAYS_SHOWN.slice(), pageHidden: pageHidden, channelHidden: channelHidden,
    _adopt: adopt, state: function () { return { pages: state.pages.slice(), channels: state.channels.slice() }; },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (!root || typeof document === "undefined") return;
  root.JavisMenuHide = api;

  function t(key, vars) { try { return root.t ? root.t(key, vars) : key; } catch (e) { return key; } }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function icon(name) { try { return root.ic ? root.ic(name) : ""; } catch (e) { return ""; } }
  function announce() {
    try { root.localStorage.setItem(CACHE_KEY, JSON.stringify({ hidden_pages: state.pages, hidden_channels: state.channels })); } catch (e) {}
    try { root.dispatchEvent(new CustomEvent("javis:menu-hide", { detail: api.state() })); } catch (e) {}
  }

  try { adopt(JSON.parse(root.localStorage.getItem(CACHE_KEY) || "null")); } catch (e) {}

  function load() {
    return fetch("/settings", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) {
        if (!s) return state;
        var before = JSON.stringify(state);
        adopt(s.menu || {});
        if (JSON.stringify(state) !== before) announce();
        return state;
      })
      .catch(function () { return state; });
  }
  api.load = load;
  load();

  function save(pages, channels) {
    var fd = new FormData();
    fd.append("section", "menu");
    fd.append("data", JSON.stringify({ hidden_pages: pages, hidden_channels: channels }));
    return fetch("/settings", { method: "POST", body: fd, credentials: "same-origin" })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { return r.ok && d && d.ok !== false; }); })
      .catch(function () { return false; })
      .then(function (ok) {
        if (ok) { adopt({ hidden_pages: pages, hidden_channels: channels }); announce(); }
        return ok;
      });
  }
  api.save = save;

  // Every channel the two pickers can offer: the admin channel tabs (console.js) and the chatbot channel types the
  // server lists for the open brain. One id may be both (telegram): hiding it hides it in both places.
  function channelChoices() {
    var list = [];
    var add = function (id, label) {
      id = String(id || "").toLowerCase();
      if (!id || list.some(function (c) { return c.id === id; })) return;
      list.push({ id: id, label: label || id });
    };
    try { (root.JavisAdminChannels || []).forEach(function (c) { add(c.key, c.title); }); } catch (e) {}
    return fetch("/channels/accounts", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        ((d && d.channels) || []).forEach(function (c) { add(c.id, c.nhan); });
        return list;
      })
      .catch(function () { return list; });
  }

  // ---- Settings > Menu card ----
  function renderSettingsCard(host) {
    if (!host) return;
    var pages = [], channels = [], draftPages = state.pages.slice(), draftCh = state.channels.slice(), note = null;
    try { pages = (root.JavisNav && root.JavisNav.railItems) ? root.JavisNav.railItems() : []; } catch (e) {}
    function box(kind, id, label, locked) {
      var hidden = kind === "page" ? draftPages.indexOf(id) >= 0 : draftCh.indexOf(id) >= 0;
      return '<label class="mh-item' + (locked ? " mh-locked" : "") + '"><input type="checkbox" data-mh="' + kind + '" value="' +
        esc(id) + '"' + (hidden ? "" : " checked") + (locked ? " disabled" : "") + "> <span>" + esc(label) + "</span></label>";
    }
    function draw() {
      host.innerHTML = '<div class="settings-card mh-card" data-menu-hide-card>' +
        '<p>' + esc(t("menuhide.desc")) + "</p>" +
        '<div class="mh-head">' + esc(t("menuhide.pages")) + "</div>" +
        '<div class="mh-grid">' + pages.map(function (p) {
          return box("page", p.id, p.label, ALWAYS_SHOWN.indexOf(p.id) >= 0);
        }).join("") + "</div>" +
        '<div class="mh-head">' + esc(t("menuhide.channels")) + "</div>" +
        '<div class="mh-grid">' + (channels.length ? channels.map(function (c) { return box("ch", c.id, c.label, false); }).join("")
          : '<span class="gcard-meta">' + esc(t("common.loading")) + "</span>") + "</div>" +
        '<div class="js-actions"><button type="button" class="gcard-btn" data-mh-save>' + esc(t("common.save")) + "</button>" +
        '<button type="button" class="gcard-btn ghost" data-mh-all>' + esc(t("menuhide.show_all")) + "</button></div>" +
        '<div class="gcard-meta" role="status" aria-live="polite">' +
        (note ? (note.ok ? icon("circle-check") : icon("triangle-alert")) + " " + esc(note.text) : "") + "</div></div>";
    }
    host.onchange = function (e) {
      var cb = e.target;
      if (!cb || !cb.getAttribute || !cb.getAttribute("data-mh")) return;
      var list = cb.getAttribute("data-mh") === "page" ? draftPages : draftCh;
      var i = list.indexOf(cb.value);
      if (cb.checked && i >= 0) list.splice(i, 1);
      if (!cb.checked && i < 0) list.push(cb.value);
      note = null;
    };
    host.onclick = function (e) {
      var b = e.target.closest && e.target.closest("button");
      if (!b || !host.contains(b) || b.disabled) return;
      if (b.hasAttribute("data-mh-all")) { draftPages = []; draftCh = []; note = null; draw(); return; }
      if (b.hasAttribute("data-mh-save")) {
        b.disabled = true;
        save(draftPages.slice(), draftCh.slice()).then(function (ok) {
          note = ok ? { ok: true, text: t("menuhide.saved") } : { ok: false, text: t("settings.save_failed") };
          if (host.isConnected) draw();
        });
      }
    };
    draw();
    channelChoices().then(function (list) { channels = list; if (host.isConnected) draw(); });
  }
  api.renderSettingsCard = renderSettingsCard;
})(typeof window !== "undefined" ? window : null);
