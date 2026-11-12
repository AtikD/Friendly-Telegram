"use strict";

const tg = window.Telegram && window.Telegram.WebApp;
const $ = (sel) => document.querySelector(sel);

const state = {
  tab: "status",
  modules: [],
  prefix: ".",
  current: null, // module opened in details view
  logLevel: "INFO",
  uptimeBase: 0,
  uptimeAt: 0,
};

/* ---------------------------------------------------------------- api */

class AccessError extends Error {}

async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: {
      Authorization: "tma " + (tg ? tg.initData : ""),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    /* not JSON */
  }

  if (res.status === 401 || res.status === 403) {
    throw new AccessError(data.error || "Access denied");
  }
  if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
  return data;
}

/* ---------------------------------------------------------------- ui helpers */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

let toastTimer = null;
function toast(text, isError = false) {
  const node = $("#toast");
  node.textContent = text;
  node.classList.toggle("error", isError);
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (node.hidden = true), isError ? 5000 : 2500);
  if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred(isError ? "error" : "success");
}

function confirmAction(text) {
  return new Promise((resolve) => {
    if (tg && tg.showConfirm && tg.initData) tg.showConfirm(text, resolve);
    else resolve(window.confirm(text));
  });
}

function handleError(err) {
  if (err instanceof AccessError) return showBlocked(err.message);
  toast(err.message, true);
}

function showBlocked(title, text) {
  document.querySelectorAll(".view").forEach((v) => (v.hidden = true));
  $(".tabs").classList.add("hidden");
  if (title) $("#blocked-title").textContent = title;
  if (text) $("#blocked-text").textContent = text;
  $("#view-blocked").hidden = false;
  if (tg) tg.BackButton.hide();
}

async function withBusy(button, fn) {
  button.disabled = true;
  try {
    return await fn();
  } finally {
    button.disabled = false;
  }
}

/* ---------------------------------------------------------------- navigation */

function showView(name) {
  document.querySelectorAll(".view").forEach((v) => (v.hidden = v.dataset.view !== name));
  window.scrollTo(0, 0);
}

function selectTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".tabs button").forEach((b) => {
    b.setAttribute("aria-selected", String(b.dataset.tab === tab));
  });
  closeModule();
  showView(tab);
  if (tab === "status") loadStatus().catch(handleError);
  if (tab === "modules") loadModules().catch(handleError);
  if (tab === "logs") loadLogs().catch(handleError);
}

function openModule(module) {
  state.current = module;
  renderModule(module);
  showView("module");
  if (tg) tg.BackButton.show();
}

function closeModule() {
  if (!state.current) return;
  state.current = null;
  if (tg) tg.BackButton.hide();
}

/* ---------------------------------------------------------------- status */

function formatUptime(seconds) {
  const d = Math.floor(seconds / 86400);
  const pad = (n) => String(n).padStart(2, "0");
  const hms = `${pad(Math.floor((seconds % 86400) / 3600))}:${pad(Math.floor((seconds % 3600) / 60))}:${pad(seconds % 60)}`;
  return d ? `${d}d ${hms}` : hms;
}

function tickUptime() {
  if (!state.uptimeAt) return;
  const seconds = state.uptimeBase + Math.floor((Date.now() - state.uptimeAt) / 1000);
  $("#uptime").textContent = formatUptime(seconds);
}

async function loadStatus() {
  const s = await api("/api/status");
  $("#acc-name").textContent = s.account.name;
  $("#acc-user").textContent = s.account.username ? "@" + s.account.username : `id ${s.account.id}`;
  $("#st-version").textContent = s.version;
  const build = $("#st-build");
  build.textContent = s.build || "unknown";
  if (s.build_url) build.href = s.build_url;
  else build.removeAttribute("href");
  $("#st-modules").textContent = s.modules;
  $("#st-bot").textContent = s.bot ? "@" + s.bot : "not ready";
  $("#st-python").textContent = s.python;
  $("#st-telethon").textContent = s.telethon;
  $("#st-aiogram").textContent = s.aiogram;
  state.uptimeBase = s.uptime;
  state.uptimeAt = Date.now();
  tickUptime();
}

async function checkUpdates() {
  const box = $("#updates");
  const data = await api("/api/update/check", { method: "POST" });
  box.replaceChildren();
  box.hidden = false;

  if (!data.behind) {
    box.append(el("p", { text: "You have the latest version." }));
    $("#btn-update").hidden = true;
    return;
  }

  box.append(el("p", { text: `${data.behind} new ${data.behind === 1 ? "commit" : "commits"}:` }));
  const list = el("ul");
  for (const c of data.commits) {
    list.append(el("li", {}, el("span", { class: "sha", text: c.sha }), c.message));
  }
  box.append(list);
  $("#btn-update").hidden = false;
}

async function runRestart(kind) {
  const isUpdate = kind === "update";
  const ok = await confirmAction(
    isUpdate ? "Install updates and restart the userbot?" : "Restart the userbot?"
  );
  if (!ok) return;

  await api(isUpdate ? "/api/update" : "/api/restart", { method: "POST" });
  // The tunnel gets a new address after restart, so this page can't
  // reconnect: the bot menu button is updated with the new one
  showBlocked(
    isUpdate ? "Updating the userbot" : "Restarting the userbot",
    "The result will be posted to your Saved Messages. The panel address changes " +
      "after a restart, so close this window and open the panel from the bot menu again in a minute."
  );
}

/* ---------------------------------------------------------------- modules */

async function loadModules() {
  const data = await api("/api/modules");
  state.modules = data.modules;
  state.prefix = data.prefix;
  renderModules();
}

function renderModules() {
  const query = $("#module-search").value.trim().toLowerCase();
  const match = (m) =>
    !query ||
    m.name.toLowerCase().includes(query) ||
    m.commands.some((c) => c.name.toLowerCase().includes(query));

  for (const [target, core] of [["#list-external", false], ["#list-core", true]]) {
    const list = $(target);
    list.replaceChildren();
    const items = state.modules.filter((m) => m.core === core && match(m));

    if (!items.length) {
      list.append(
        el("p", {
          class: "empty",
          text: query
            ? "Nothing found."
            : core
              ? "No built-in modules loaded."
              : "No modules installed yet. Enter a module name above to add one.",
        })
      );
      continue;
    }

    for (const m of items) {
      const count = m.commands.length;
      list.append(
        el(
          "button",
          { class: "row module-row", onclick: () => openModule(m) },
          el("span", { class: "title", text: m.name }),
          el("span", { class: "meta", text: count ? `${count} ${count === 1 ? "command" : "commands"}` : "no commands" })
        )
      );
    }
  }
}

async function installModule(event) {
  event.preventDefault();
  const input = $("#install-source");
  const source = input.value.trim();
  if (!source) return input.focus();

  await withBusy($("#install-btn"), async () => {
    const data = await api("/api/modules/install", { method: "POST", body: { source } });
    input.value = "";
    toast(data.installed.length ? `Installed ${data.installed.join(", ")}` : "Module installed");
    await loadModules();
  });
}

function renderModule(m) {
  $("#md-name").textContent = m.name;
  $("#md-doc").textContent = m.doc;

  const commands = $("#md-commands");
  commands.replaceChildren();
  for (const c of m.commands) {
    commands.append(
      el(
        "div",
        { class: "row cmd" },
        el("div", { class: "name", text: state.prefix + c.name }),
        c.doc ? el("div", { class: "doc", text: c.doc }) : null
      )
    );
  }
  if (!m.commands.length) commands.append(el("p", { class: "empty", text: "This module has no commands." }));

  const config = $("#md-config");
  config.replaceChildren();
  $("#md-config-title").hidden = !m.config;
  if (m.config) loadConfig(m).catch(handleError);
}

async function loadConfig(m) {
  const data = await api(`/api/modules/${encodeURIComponent(m.class)}/config`);
  if (state.current !== m) return; // user already left

  const group = el("div", { class: "group" });
  for (const opt of data.options) group.append(renderOption(m, opt));
  $("#md-config").replaceChildren(group);
}

function renderOption(m, opt) {
  const id = `opt-${opt.key}`;
  const input = el("input", { id, type: "text", autocomplete: "off", spellcheck: "false" });
  input.value = opt.value;

  const save = el("button", { class: "primary", type: "button", text: "Save" });
  const reset = el("button", { class: "secondary", type: "button", text: "Reset to default" });

  // Save is active only for a changed value, reset only for a non-default one
  const refresh = () => {
    save.disabled = input.value === opt.value;
    reset.hidden = opt.value === opt.default;
  };

  const submit = (value) =>
    withBusy(save, async () => {
      const data = await api(`/api/modules/${encodeURIComponent(m.class)}/config`, {
        method: "POST",
        body: { key: opt.key, value },
      });
      input.value = data.value;
      opt.value = data.value;
      toast(value === null ? `${opt.key} reset to default` : `${opt.key} saved`);
    })
      .catch(handleError)
      .finally(refresh);

  save.addEventListener("click", () => submit(input.value));
  reset.addEventListener("click", () => submit(null));
  input.addEventListener("input", refresh);
  input.addEventListener("keydown", (e) => e.key === "Enter" && !save.disabled && submit(input.value));
  refresh();

  return el(
    "div",
    { class: "option" },
    el("label", { for: id, text: opt.key }),
    opt.doc ? el("p", { class: "doc", text: opt.doc }) : null,
    input,
    el("p", { class: "default", text: `Default: ${opt.default === "" ? "empty" : opt.default}` }),
    el("div", { class: "opt-actions" }, save, reset)
  );
}

async function unloadModule() {
  const m = state.current;
  if (!m || !(await confirmAction(`Unload ${m.name}? It won't be loaded after restart.`))) return;

  await api("/api/modules/unload", { method: "POST", body: { name: m.class } });
  toast(`${m.name} unloaded`);
  selectTab("modules");
}

/* ---------------------------------------------------------------- logs */

async function loadLogs() {
  const data = await api(`/api/logs?level=${state.logLevel}&limit=500`);
  const box = $("#logs");
  box.replaceChildren();

  if (!data.lines.length) {
    box.append(el("p", { class: "empty", text: "No log entries at this level." }));
    return;
  }

  for (const line of data.lines) {
    const time = new Date(line.time * 1000).toLocaleTimeString([], { hour12: false });
    box.append(el("p", { class: `log-line ${line.level}` }, el("time", { text: time }), line.text));
  }
  window.scrollTo(0, document.body.scrollHeight);
}

/* ---------------------------------------------------------------- init */

function init() {
  if (tg) {
    tg.ready();
    tg.expand();
    tg.BackButton.onClick(() => selectTab("modules"));
  }

  if (!tg || !tg.initData) return showBlocked();

  document.querySelectorAll(".tabs button").forEach((b) => {
    b.addEventListener("click", () => selectTab(b.dataset.tab));
  });

  $("#btn-check").addEventListener("click", (e) => withBusy(e.currentTarget, checkUpdates).catch(handleError));
  $("#btn-update").addEventListener("click", () => runRestart("update").catch(handleError));
  $("#btn-restart").addEventListener("click", () => runRestart("restart").catch(handleError));
  $("#install-form").addEventListener("submit", (e) => installModule(e).catch(handleError));
  $("#module-search").addEventListener("input", renderModules);
  $("#md-unload").addEventListener("click", () => unloadModule().catch(handleError));
  $("#logs-refresh").addEventListener("click", () => loadLogs().catch(handleError));

  document.querySelectorAll(".levels button").forEach((b) => {
    b.addEventListener("click", () => {
      state.logLevel = b.dataset.level;
      document.querySelectorAll(".levels button").forEach((x) => {
        x.setAttribute("aria-checked", String(x === b));
      });
      loadLogs().catch(handleError);
    });
  });

  setInterval(tickUptime, 1000);
  selectTab("status");
}

init();
