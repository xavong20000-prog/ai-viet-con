/* staff-ui.js - staff accounts in the dashboard (server: staff_accounts.py, staff_access.py, session_owners.py).

   Two jobs:
     - Who is signed in. GET /auth/status says `role` ("admin" or "staff") and, for staff, `staff_pages`: the only
       pages the rail shows and navigateTo opens (console.js asks JavisStaffUI.pageAllowed). The server refuses the
       rest on its own, so this is about not showing doors that are locked anyway.
     - The Account page. The admin gets a "Staff accounts" card: create, set a new password, lock, delete. A staff
       member gets a small page of their own: name, change password, sign out.

   Every string goes through t() (dashboard/i18n vi.json + en.json). No em dash in this file. */
(function (root) {
  "use strict";

  var state = { role: "", username: "", displayName: "", pages: null, loaded: false };

  function pageAllowed(id) {
    if (state.role !== "staff" || !state.pages) return true;
    return state.pages.indexOf(id) >= 0;
  }
  function isStaff() { return state.role === "staff"; }

  // ---- pure helpers (node-testable) ----
  var api = { pageAllowed: pageAllowed, isStaff: isStaff, state: function () { return Object.assign({}, state); } };
  api._adopt = adopt;
  function adopt(a) {
    var role = a && (a.role === "staff" || a.role === "admin") ? a.role : "";
    state.role = role;
    state.username = (a && a.username) || "";
    state.displayName = (a && a.display_name) || state.username;
    state.pages = role === "staff" && Array.isArray(a.staff_pages) ? a.staff_pages.slice() : null;
    state.loaded = true;
    return state;
  }
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (!root || typeof document === "undefined") return;
  root.JavisStaffUI = api;

  function t(key, vars) {
    try { return root.t ? root.t(key, vars) : key; } catch (e) { return key; }
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function icon(name) { try { return root.ic ? root.ic(name) : ""; } catch (e) { return ""; } }
  function post(url, fields) {
    var fd = new FormData();
    Object.keys(fields || {}).forEach(function (k) { fd.append(k, fields[k]); });
    return fetch(url, { method: "POST", body: fd, credentials: "same-origin" })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { d._status = r.status; return d; }); })
      .catch(function () { return { ok: false, error: t("staff.net_err") }; });
  }

  // ---- who is signed in ----
  function load() {
    return fetch("/auth/status", { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (a) {
        var before = state.role;
        adopt(a || {});
        document.body.classList.toggle("is-staff", state.role === "staff");
        if (before !== state.role) {
          try { root.dispatchEvent(new CustomEvent("javis:role", { detail: api.state() })); } catch (e) {}
        }
        return state;
      })
      .catch(function () { return state; });
  }
  api.load = load;
  load();

  // ---- Account page: the admin's "Staff accounts" card ----
  function renderAdminCard(host) {
    if (!host) return;
    var accounts = [], minPw = 8, note = null;
    function status() {
      if (!note) return "";
      return (note.ok ? icon("circle-check") : icon("triangle-alert")) + " " + esc(note.text);
    }
    function row(a) {
      var tags = [];
      if (a.disabled) tags.push('<span class="gcard-tag">' + esc(t("staff.locked")) + "</span>");
      tags.push('<span class="gcard-tag">' + esc(t("staff.chats", { n: a.chats || 0 })) + "</span>");
      if (a.devices) tags.push('<span class="gcard-tag">' + esc(t("staff.devices", { n: a.devices })) + "</span>");
      return '<div class="staff-row" data-user="' + esc(a.username) + '">' +
        '<div class="staff-who"><b>' + esc(a.display_name || a.username) + "</b> " +
        '<span class="staff-login">' + esc(a.username) + "</span> " + tags.join(" ") + "</div>" +
        '<div class="js-actions staff-acts">' +
        '<button type="button" class="gcard-btn ghost" data-st="pw">' + esc(t("staff.set_pw")) + "</button>" +
        '<button type="button" class="gcard-btn ghost" data-st="lock">' + esc(a.disabled ? t("staff.unlock") : t("staff.lock")) + "</button>" +
        '<button type="button" class="gcard-btn ghost" data-st="del">' + esc(t("common.delete")) + "</button>" +
        "</div></div>";
    }
    function draw() {
      host.innerHTML = '<div class="cview-section"><h3>' + esc(t("staff.head")) + "</h3>" +
        '<div class="gcard" style="max-width:560px" data-staff-card>' +
        '<div class="gcard-meta">' + esc(t("staff.desc")) + "</div>" +
        '<div class="staff-list">' + (accounts.length ? accounts.map(row).join("") :
          '<div class="gcard-meta">' + esc(t("staff.none")) + "</div>") + "</div>" +
        '<h4 class="staff-new-head">' + esc(t("staff.new_head")) + "</h4>" +
        '<label class="js-lbl">' + esc(t("staff.display_name")) + '</label><input class="js-input" data-sf="name" maxlength="60" placeholder="' + esc(t("staff.display_name_ph")) + '">' +
        '<label class="js-lbl">' + esc(t("staff.username")) + '</label><input class="js-input" data-sf="user" maxlength="32" autocomplete="off" spellcheck="false" placeholder="' + esc(t("staff.username_ph")) + '">' +
        '<label class="js-lbl">' + esc(t("staff.password")) + '</label><input class="js-input" data-sf="pw" type="password" autocomplete="new-password" placeholder="' + esc(t("staff.password_ph", { n: minPw })) + '">' +
        '<div class="js-actions"><button type="button" class="gcard-btn" data-st="create">' + esc(t("staff.create")) + "</button></div>" +
        '<div class="gcard-meta" role="status" aria-live="polite">' + status() + "</div>" +
        '<h4 class="staff-new-head">' + esc(t("staff.access_head")) + "</h4>" +
        '<div class="gcard-meta">' + esc(t("staff.access_warn")) + "</div>" +
        '<div data-staff-access class="staff-access"></div>' +
        "</div></div>";
      loadAccess();
    }

    // "What staff may use": one checkbox per area (ticked = open), plus "see each other's chats". Default: all open.
    function loadAccess() {
      var box = host.querySelector("[data-staff-access]");
      if (!box) return;
      fetch("/staff/access", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || !d.ok || !host.isConnected || !box.isConnected) return;
          box.innerHTML = '<div class="staff-areas">' + d.areas.map(function (a) {
            return '<label class="staff-area"><input type="checkbox" data-area="' + esc(a.id) + '"' + (a.open ? " checked" : "") + "> " +
              "<span>" + esc(a.label) + (a.needs_see_all ? ' <i class="staff-dim">' + esc(t("staff.access_needs_all")) + "</i>" : "") + "</span></label>";
          }).join("") + "</div>" +
            '<label class="staff-area staff-allchats"><input type="checkbox" data-allchats' + (d.see_all_chats ? " checked" : "") + "> <span><b>" +
            esc(t("staff.access_all_chats")) + "</b> <i class=\"staff-dim\">" + esc(t("staff.access_all_chats_hint")) + "</i></span></label>" +
            '<div class="js-actions"><button type="button" class="gcard-btn" data-access-save>' + esc(t("staff.access_save")) + "</button></div>" +
            '<div class="gcard-meta" data-access-status role="status" aria-live="polite"></div>';
          box.querySelector("[data-access-save]").onclick = function () {
            var closed = [].map.call(box.querySelectorAll("input[data-area]"), function (c) { return c.checked ? null : c.getAttribute("data-area"); })
              .filter(Boolean);
            var all = box.querySelector("input[data-allchats]").checked;
            var st = box.querySelector("[data-access-status]");
            post("/staff/access", { closed: JSON.stringify(closed), see_all_chats: all ? "1" : "0" }).then(function (r) {
              st.innerHTML = r && r.ok ? icon("circle-check") + " " + esc(t("staff.access_saved"))
                : icon("triangle-alert") + " " + esc((r && r.error) || t("staff.err"));
            });
          };
        })
        .catch(function () {});
    }
    function refresh() {
      return fetch("/staff", { credentials: "same-origin" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (d && d.ok) { accounts = d.accounts || []; minPw = d.min_password || 8; }
          if (host.isConnected) draw();
        })
        .catch(function () { if (host.isConnected) draw(); });
    }
    host.onclick = function (e) {
      var b = e.target.closest && e.target.closest("[data-st]");
      if (!b || !host.contains(b) || b.disabled) return;
      var kind = b.getAttribute("data-st");
      var rowEl = b.closest(".staff-row");
      var user = rowEl ? rowEl.getAttribute("data-user") : "";
      var acc = accounts.filter(function (a) { return a.username === user; })[0] || {};
      var done = function (d, okText) {
        note = d && d.ok ? { ok: true, text: okText } : { ok: false, text: (d && d.error) || t("staff.err") };
        return refresh();
      };
      if (kind === "create") {
        var name = host.querySelector('[data-sf="name"]').value.trim();
        var u = host.querySelector('[data-sf="user"]').value.trim();
        var pw = host.querySelector('[data-sf="pw"]').value;
        if (!u || !pw) { note = { ok: false, text: t("staff.need_fields") }; draw(); return; }
        b.disabled = true;
        post("/staff/create", { username: u, password: pw, display_name: name })
          .then(function (d) { return done(d, t("staff.created", { name: u })); });
        return;
      }
      if (kind === "pw") {
        var np = root.prompt(t("staff.new_pw_prompt", { name: acc.display_name || user, n: minPw }));
        if (!np) return;
        post("/staff/password", { username: user, password: np })
          .then(function (d) { return done(d, t("staff.pw_set", { name: acc.display_name || user })); });
        return;
      }
      if (kind === "lock") {
        post("/staff/update", { username: user, disabled: acc.disabled ? "0" : "1" })
          .then(function (d) { return done(d, acc.disabled ? t("staff.unlocked") : t("staff.locked_done")); });
        return;
      }
      if (kind === "del") {
        if (!root.confirm(t("staff.del_confirm", { name: acc.display_name || user }))) return;
        post("/staff/delete", { username: user })
          .then(function (d) { return done(d, t("staff.deleted", { name: acc.display_name || user })); });
      }
    };
    draw();
    refresh();
  }
  api.renderAdminCard = renderAdminCard;

  // ---- Account page of a staff member ----
  function renderStaffAccount(el) {
    if (!el) return;
    el.innerHTML = '<div class="ach ac-page"><div class="cview-section">' +
      '<h3>' + esc(t("staff.me_head")) + "</h3>" +
      '<div class="gcard" style="max-width:560px">' +
      '<div class="gcard-meta">' + icon("user") + " " + esc(t("staff.me_signed", { name: state.displayName || state.username })) +
      " <b>" + esc(state.username) + "</b></div>" +
      '<div class="gcard-meta">' + esc(t("staff.me_note")) + "</div>" +
      '<label class="js-lbl">' + esc(t("cs.ac_cur_pw")) + '</label><input class="js-input" id="stCur" type="password" autocomplete="current-password">' +
      '<label class="js-lbl">' + esc(t("cs.ac_new_pw")) + '</label><input class="js-input" id="stNew" type="password" autocomplete="new-password">' +
      '<label class="js-lbl">' + esc(t("cs.ac_new_pw2")) + '</label><input class="js-input" id="stNew2" type="password" autocomplete="new-password">' +
      '<div class="js-actions"><button type="button" class="gcard-btn" id="stSave">' + esc(t("cs.ac_change_pw")) + "</button>" +
      '<button type="button" class="gcard-btn ghost" id="stLogout">' + esc(t("cs.ac_logout")) + "</button></div>" +
      '<div class="gcard-meta" id="stStatus" role="status" aria-live="polite"></div>' +
      "</div></div></div>";
    var st = el.querySelector("#stStatus");
    el.querySelector("#stSave").onclick = function () {
      var cur = el.querySelector("#stCur").value, a = el.querySelector("#stNew").value, b = el.querySelector("#stNew2").value;
      if (!cur) { st.innerHTML = icon("triangle-alert") + " " + esc(t("cs.ac_need_cur")); return; }
      if (!a || a.length < 8) { st.innerHTML = icon("triangle-alert") + " " + esc(t("cs.ac_pw_min_new")); return; }
      if (a !== b) { st.innerHTML = icon("triangle-alert") + " " + esc(t("cs.ac_pw_mismatch")); return; }
      st.textContent = t("settings.saving");
      post("/auth/staff-password", { current_password: cur, password: a }).then(function (d) {
        st.innerHTML = d && d.ok ? icon("circle-check") + " " + esc(t("staff.me_pw_done"))
          : icon("triangle-alert") + " " + esc((d && d.error) || t("staff.err"));
        if (d && d.ok) { el.querySelector("#stCur").value = ""; el.querySelector("#stNew").value = ""; el.querySelector("#stNew2").value = ""; }
      });
    };
    el.querySelector("#stLogout").onclick = function () {
      post("/auth/logout", {}).then(function () { root.location.reload(); });
    };
  }
  api.renderStaffAccount = renderStaffAccount;
})(typeof window !== "undefined" ? window : null);
