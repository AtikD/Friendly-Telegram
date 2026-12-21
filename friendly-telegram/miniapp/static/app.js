/*
    Friendly Telegram (telegram userbot)
    Copyright (C) 2026 AtikD

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU Affero General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU Affero General Public License for more details.

    You should have received a copy of the GNU Affero General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
*/

"use strict";

const tg = window.Telegram && window.Telegram.WebApp;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const SVG_NS = "http://www.w3.org/2000/svg";
const TABS = ["status", "menus", "modules", "logs"];
// Followed live: the system setting can change while the panel is open
const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
let reducedMotion = motionQuery.matches;
const onMotionChange = (e) => (reducedMotion = e.matches);
if (motionQuery.addEventListener) motionQuery.addEventListener("change", onMotionChange);
else if (motionQuery.addListener) motionQuery.addListener(onMotionChange); // old WebViews
// A view waits this long for its data, so it slides in already filled
const WAIT_FOR_DATA = 350;

const state = {
  tab: "status",
  modules: [],
  prefix: ".",
  current: null, // module opened in details view
  mode: "module", // what it shows: "menu" (its page) or "module" (settings, commands)
  moduleData: null, // its page and config, kept to re-render on language change
  status: null,
  logLevel: "INFO",
  logLines: null,
  lastLogTime: 0, // newer lines are highlighted after refresh
  uptimeBase: 0,
  uptimeAt: 0,
};

/* ---------------------------------------------------------------- i18n */

// Russian plural: 1 модуль, 2 модуля, 5 модулей
function ruPlural(n, one, few, many) {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

const I18N = {
  en: {
    "tab.status": "Status",
    "tab.menus": "Menus",
    "tab.modules": "Modules",
    "tab.logs": "Logs",
    "status.uptime": "Uptime",
    "status.running": "running without a restart",
    "status.version": "Version",
    "status.build": "Build",
    "status.modules": "Modules",
    "status.bot": "Inline bot",
    "status.bot_missing": "not ready",
    "status.check": "Check for updates",
    "status.update": "Install updates and restart",
    "status.restart": "Restart userbot",
    "status.note": "After a restart or update the result is posted to your Saved Messages.",
    "status.language": "Language",
    "status.language_note": "The userbot uses the same language, like .setlang",
    "status.latest": "You have the latest version.",
    "status.behind": ({ n }) => `${n} new ${n === 1 ? "commit" : "commits"}:`,
    "status.build_unknown": "unknown",
    "confirm.update": "Install updates and restart the userbot?",
    "confirm.restart": "Restart the userbot?",
    "blocked.title": "Open the panel from Telegram",
    "blocked.text": "Use the Panel button in the menu of the chat with your userbot's inline bot",
    "blocked.updating": "Updating the userbot",
    "blocked.restarting": "Restarting the userbot",
    "blocked.after_restart":
      "The result will be posted to your Saved Messages. The panel address changes after a restart, " +
      "so close this window and open the panel from the bot menu again in a minute.",
    "blocked.after_restart_same":
      "The result will be posted to your Saved Messages. The panel will open again by itself when the userbot is back.",
    "blocked.not_restarted": "The userbot didn't restart. The reason is in your Saved Messages and in the logs.",
    "modules.source": "Link to a module file (.py or .zip)",
    // Placeholder: fits next to the button at 320px, the full hint is under the field
    "modules.source_short": "Module URL",
    "modules.install": "Install",
    "modules.search": "Search modules",
    "menus.empty": "No module has a menu yet. A module gets one by defining miniapp_page().",
    "boot.loading": "Loading…",
    "modules.not_found": "Nothing found.",
    "modules.empty": "No modules loaded. Enter a link to a module above to install one.",
    "modules.commands": ({ n }) => (n ? `${n} ${n === 1 ? "command" : "commands"}` : "no commands"),
    "modules.installed_toast": ({ names }) => `Installed ${names}`,
    "modules.installed_one": "Module installed",
    "module.settings": "Settings",
    "module.open_menu": "Open menu",
    "module.open_module": "Settings and commands",
    "module.commands": "Commands",
    "module.unload": "Unload module",
    "module.no_commands": "This module has no commands.",
    "module.unload_confirm": ({ name }) => `Unload ${name}? It won't be loaded after restart.`,
    "module.unload_confirm_core": ({ name }) =>
      `Unload ${name}? It is a built-in module: it will be loaded again after a restart.`,
    "module.unloaded": ({ name }) => `${name} unloaded`,
    "module.unload_locked": "This module can't be unloaded here: without it the userbot couldn't restart, update or install modules.",
    "module.unsupported": ({ type }) => `Unsupported widget: ${type}`,
    "color.custom": "Another color",
    "config.save": "Save",
    "config.reset": "Reset",
    "config.default": ({ value }) => `Default: ${value}`,
    "config.on": "on",
    "config.off": "off",
    "config.empty": "empty",
    "config.not_set": "not set",
    "config.as_text": "Edit as text",
    "config.as_typed": "Use the switch / field",
    "config.literal": "Python literal: 'text', 10, True, [1, 2]",
    "config.saved": ({ key }) => `${key} saved`,
    "config.reset_done": ({ key }) => `${key} reset to default`,
    "logs.level": "Minimum level",
    "logs.controls": "Log controls",
    "logs.debug": "Debug",
    "logs.info": "Info",
    "logs.warning": "Warning",
    "logs.error": "Error",
    "logs.refresh": "Refresh logs",
    "logs.more": "More",
    "logs.copy_all": "Copy all",
    "logs.clear": "Clear log",
    "logs.clear_confirm": "Clear the log? Entries are removed for .logs too.",
    "logs.cleared": "Log cleared",
    "logs.copied": "Copied",
    "logs.copied_all": ({ n }) => `Copied ${n} ${n === 1 ? "entry" : "entries"}`,
    "logs.copy_failed": "Can't copy: the client doesn't allow it",
    "logs.nothing": "The log is empty",
    "logs.empty": "No log entries at this level.",
    "logs.no_new": "No new entries",
    "logs.shown": ({ n }) => `${n} ${n === 1 ? "entry" : "entries"}`,
    "logs.new": ({ n }) => `${n} new ${n === 1 ? "entry" : "entries"}`,
    "nav.sections": "Sections",
    "modules.source_required": "Enter a link to a module file",
    "error.access": "Access denied",
    "error.request": ({ status }) => `Request failed (${status})`,
  },
  ru: {
    "tab.status": "Статус",
    "tab.menus": "Меню",
    "tab.modules": "Модули",
    "tab.logs": "Логи",
    "status.uptime": "Время работы",
    "status.running": "работает без перезапуска",
    "status.version": "Версия",
    "status.build": "Сборка",
    "status.modules": "Модули",
    "status.bot": "Инлайн-бот",
    "status.bot_missing": "не готов",
    "status.check": "Проверить обновления",
    "status.update": "Обновить и перезапустить",
    "status.restart": "Перезапустить юзербот",
    "status.note": "После перезапуска или обновления результат придёт в «Избранное».",
    "status.language": "Язык",
    "status.language_note": "Юзербот использует тот же язык, что и .setlang",
    "status.latest": "У вас последняя версия.",
    "status.behind": ({ n }) => `${n} ${ruPlural(n, "новый коммит", "новых коммита", "новых коммитов")}:`,
    "status.build_unknown": "неизвестно",
    "confirm.update": "Установить обновления и перезапустить юзербот?",
    "confirm.restart": "Перезапустить юзербот?",
    "blocked.title": "Откройте панель из Telegram",
    "blocked.text": "Нажмите кнопку «Панель» в меню чата с инлайн-ботом юзербота",
    "blocked.updating": "Юзербот обновляется",
    "blocked.restarting": "Юзербот перезапускается",
    "blocked.after_restart":
      "Результат придёт в «Избранное». После перезапуска адрес панели меняется: закройте это окно " +
      "и через минуту снова откройте панель из меню бота.",
    "blocked.after_restart_same":
      "Результат придёт в «Избранное». Панель откроется сама, когда юзербот снова запустится.",
    "blocked.not_restarted": "Юзербот не перезапустился. Причина — в «Избранном» и в логах.",
    "modules.source": "Ссылка на файл модуля (.py или .zip)",
    "modules.source_short": "URL модуля",
    "modules.install": "Установить",
    "modules.search": "Поиск модулей",
    "menus.empty": "Пока ни у одного модуля нет меню. Модуль добавляет его методом miniapp_page().",
    "boot.loading": "Загрузка…",
    "modules.not_found": "Ничего не найдено.",
    "modules.empty": "Модули не загружены. Введите ссылку на модуль выше, чтобы установить.",
    "modules.commands": ({ n }) => (n ? `${n} ${ruPlural(n, "команда", "команды", "команд")}` : "нет команд"),
    "modules.installed_toast": ({ names }) => `Установлено: ${names}`,
    "modules.installed_one": "Модуль установлен",
    "module.settings": "Настройки",
    "module.open_menu": "Открыть меню",
    "module.open_module": "Настройки и команды",
    "module.commands": "Команды",
    "module.unload": "Выгрузить модуль",
    "module.no_commands": "У модуля нет команд.",
    "module.unload_confirm": ({ name }) => `Выгрузить ${name}? После перезапуска он не загрузится.`,
    "module.unload_confirm_core": ({ name }) =>
      `Выгрузить ${name}? Это встроенный модуль: после перезапуска он загрузится снова.`,
    "module.unloaded": ({ name }) => `${name} выгружен`,
    "module.unload_locked": "Этот модуль нельзя выгрузить здесь: без него юзербот не сможет перезапуститься, обновиться и установить модули.",
    "module.unsupported": ({ type }) => `Неизвестный виджет: ${type}`,
    "color.custom": "Другой цвет",
    "config.save": "Сохранить",
    "config.reset": "Сбросить",
    "config.default": ({ value }) => `По умолчанию: ${value}`,
    "config.on": "вкл",
    "config.off": "выкл",
    "config.empty": "пусто",
    "config.not_set": "не задано",
    "config.as_text": "Как текст",
    "config.as_typed": "Обычный режим",
    "config.literal": "Литерал Python: 'текст', 10, True, [1, 2]",
    "config.saved": ({ key }) => `${key}: сохранено`,
    "config.reset_done": ({ key }) => `${key}: сброшено`,
    "logs.level": "Минимальный уровень",
    "logs.controls": "Управление логами",
    // A minimum level filter in a ~61px cell at 320px: "Отладка" and
    // "Предупреждения" don't fit, so the labels say what is shown
    "logs.debug": "Все",
    "logs.info": "Инфо",
    "logs.warning": "Важные",
    "logs.error": "Ошибки",
    "logs.refresh": "Обновить логи",
    "logs.more": "Ещё",
    "logs.copy_all": "Скопировать всё",
    "logs.clear": "Очистить лог",
    "logs.clear_confirm": "Очистить лог? Записи пропадут и из .logs.",
    "logs.cleared": "Лог очищен",
    "logs.copied": "Скопировано",
    "logs.copied_all": ({ n }) => `Скопировано: ${n} ${ruPlural(n, "запись", "записи", "записей")}`,
    "logs.copy_failed": "Не удалось скопировать: клиент не разрешает",
    "logs.nothing": "Лог пуст",
    "logs.empty": "Нет записей этого уровня.",
    "logs.no_new": "Новых записей нет",
    "logs.shown": ({ n }) => `${n} ${ruPlural(n, "запись", "записи", "записей")}`,
    "logs.new": ({ n }) => `${n} ${ruPlural(n, "новая запись", "новые записи", "новых записей")}`,
    "nav.sections": "Разделы",
    "modules.source_required": "Введите ссылку на файл модуля",
    "error.access": "Нет доступа",
    "error.request": ({ status }) => `Ошибка запроса (${status})`,
  },
};

let lang = "en";

function t(key, vars = {}) {
  const value = (I18N[lang] && I18N[lang][key]) || I18N.en[key];
  if (value === undefined) return key;
  return typeof value === "function" ? value(vars) : value;
}

// Before the saved choice is loaded: the language of the Telegram app
function detectLanguage() {
  const user = tg && tg.initDataUnsafe && tg.initDataUnsafe.user;
  const code = (user && user.language_code) || navigator.language || "en";
  return code.toLowerCase().startsWith("ru") ? "ru" : "en";
}

function applyLanguage(code) {
  if (!I18N[code]) code = "en";
  const changed = code !== lang;
  lang = code;
  document.documentElement.lang = code;
  $("#language").value = code;
  $$("[data-i18n]").forEach((n) => (n.textContent = t(n.dataset.i18n)));
  $$("[data-i18n-placeholder]").forEach((n) => n.setAttribute("placeholder", t(n.dataset.i18nPlaceholder)));
  $$("[data-i18n-label]").forEach((n) => n.setAttribute("aria-label", t(n.dataset.i18nLabel)));
  // Each level keeps the width of its bold (checked) label, see .levels
  $$(".levels button").forEach((b) => (b.dataset.text = b.textContent));
  if (!changed) return;

  // Re-render what was built from data, without new requests
  if (state.status) renderStatus(state.status);
  // Once rendered, also with no modules: the empty list texts are translated
  if (modulesKey !== null) renderModules();
  if (state.current) {
    renderModuleHead(state.current, state.mode);
    if (state.moduleData) renderModuleData(state.current, state.moduleData);
  }
  if (state.logLines) renderLogs(state.logLines, { keepNew: true });
  if ($("#updates-wrap").classList.contains("open")) $("#updates-wrap").classList.remove("open");
  requestAnimationFrame(() => placeAllPills(true));
}

/* ---------------------------------------------------------------- telegram helpers */

const haptic = {
  select() {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.selectionChanged();
  },
  impact(style = "light") {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.impactOccurred(style);
  },
  notify(type) {
    if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred(type);
  },
};

// Native parts (select popups, scrollbars, the search clear button) follow
// color-scheme. Telegram's theme can differ from the OS one (night mode in
// the app on a light phone), so it's taken from Telegram, not the media query
function applyColorScheme() {
  const scheme = tg && tg.colorScheme;
  if (scheme === "light" || scheme === "dark") document.documentElement.style.colorScheme = scheme;
}

// Methods missing in old clients throw or log warnings: they are optional
function tgCall(method, ...args) {
  try {
    if (tg && typeof tg[method] === "function") tg[method](...args);
  } catch (e) {
    /* unsupported by this client */
  }
}

/* ---------------------------------------------------------------- api */

class AccessError extends Error {}

// `blob`: the answer is a file, not JSON (errors are JSON anyway)
async function api(path, { method = "GET", body, blob = false } = {}) {
  const res = await fetch(path, {
    method,
    headers: {
      Authorization: "tma " + (tg ? tg.initData : ""),
      // Errors before the account is known come in the language shown
      "Accept-Language": lang,
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  if (blob && res.ok) return res.blob();

  let data = {};
  try {
    data = await res.json();
  } catch (e) {
    /* not JSON */
  }

  if (res.status === 401 || res.status === 403) {
    throw new AccessError(data.error || t("error.access"));
  }
  if (!res.ok) throw new Error(data.error || t("error.request", { status: res.status }));
  return data;
}

const enc = encodeURIComponent;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/* ---------------------------------------------------------------- ui helpers */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

function chevron() {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 8 13");
  svg.setAttribute("class", "chevron");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", "M1.5 1.5 6.5 6.5 1.5 11.5");
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "2");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("stroke-linejoin", "round");
  svg.append(path);
  return svg;
}

// Pending end handlers of `replay`: node -> {class: handler}
const replays = new WeakMap();

// With reduced motion app.css turns these into a short fade; the other
// classes (flash, shake, stagger...) have no animation then
const CALM_CLASSES = new Set(["enter-fade", "enter-right", "enter-left", "enter-push", "enter-pop", "fade-in", "loaded"]);

// Play a CSS animation class on `node` once. The class is removed at the
// end: otherwise the animation replays every time the view is shown again.
// `animated`: the element that runs the animation, when the class on `node`
// animates a child
function replay(node, cls, animated = node) {
  if (!node || (reducedMotion && !CALM_CLASSES.has(cls))) return;
  const pending = replays.get(node) || {};
  if (pending[cls]) pending[cls](); // a replay before the end: drop the old handler
  node.classList.remove(cls);
  void node.offsetWidth; // reflow, so the animation starts again
  node.classList.add(cls);
  const finish = () => {
    node.classList.remove(cls);
    node.removeEventListener("animationend", done);
    node.removeEventListener("animationcancel", done);
    delete pending[cls];
  };
  // Nothing started (a hidden node, no animation for this class): no end
  // event would come, the class must not stay
  if (animated.getAnimations && !animated.getAnimations().some((a) => a.animationName)) {
    node.classList.remove(cls);
    return;
  }
  // Other animations of children bubble up too: they don't end this one.
  // A cancel comes late, also from the animation this replay restarted:
  // it counts only if nothing runs any more (e.g. the view was hidden)
  const done = (e) => {
    if (e.target !== animated) return;
    if (e.type === "animationcancel" && animated.getAnimations && animated.getAnimations().length) return;
    finish();
  };
  pending[cls] = finish;
  replays.set(node, pending);
  node.addEventListener("animationend", done);
  node.addEventListener("animationcancel", done);
}

const flash = (node) => replay(node, "flash");
const shake = (node) => replay(node, "shake");
const fadeIn = (node) => replay(node, "fade-in");

// Resolves when the running transitions and animations of `node` and its
// pseudo-elements (a switch knob) end, at most `limit` ms later
function settled(node, limit = 400) {
  const running = node.getAnimations ? node.getAnimations({ subtree: true }) : [];
  if (!running.length) return Promise.resolve();
  return Promise.race([Promise.all(running.map((a) => a.finished.catch(() => {}))), sleep(limit)]);
}

// The icon of `button` turns at a constant speed while `promise` runs, then
// finishes its turn instead of snapping back
const SPIN_TURN = 700;
function spinWhile(button, promise) {
  const svg = $("svg", button);
  if (reducedMotion || !svg) return promise;
  button.classList.add("spinning");
  const stop = () => {
    const turn = svg.getAnimations ? svg.getAnimations().find((a) => a.animationName === "spin") : null;
    if (!turn) return button.classList.remove("spinning");
    const left = SPIN_TURN - ((turn.currentTime || 0) % SPIN_TURN);
    let timer = 0;
    const end = () => {
      clearTimeout(timer);
      svg.removeEventListener("animationiteration", end);
      button.classList.remove("spinning");
    };
    svg.addEventListener("animationiteration", end);
    timer = setTimeout(end, left + 50); // the event is missed if the view was hidden
  };
  return promise.finally(stop);
}

// Children of `node` appear one after another (first screen only)
function stagger(node) {
  if (reducedMotion) return;
  const children = [...node.children];
  children.forEach((child, i) => child.style.setProperty("--i", i));
  node.classList.add("stagger-items");
  const total = 380 + Math.min(children.length, 14) * 28 + 80;
  setTimeout(() => node.classList.remove("stagger-items"), total);
}

// Sliding highlight under the active button of a segmented control
function placePill(container, active, instant = false) {
  const pill = $(".pill", container);
  if (!pill || !active || !active.offsetWidth) return;
  if (instant) pill.style.transition = "none";
  pill.style.width = active.offsetWidth + "px";
  pill.style.height = active.offsetHeight + "px";
  pill.style.transform = `translate(${active.offsetLeft}px, ${active.offsetTop}px)`;
  if (instant) {
    void pill.offsetWidth;
    pill.style.transition = "";
  }
}

const activeButton = (container) => $("button[aria-selected='true'], button[aria-checked='true']", container);

function placeAllPills(instant = false) {
  for (const container of $$(".tabs, .levels")) placePill(container, activeButton(container), instant);
}

let toastTimer = null;
let toastLeaveTimer = null;
// #toast is a permanent status region (never display: none, which isn't
// announced reliably): shown with .shown, emptied once it has faded out
function toast(text, isError = false) {
  const node = $("#toast");
  clearTimeout(toastTimer);
  clearTimeout(toastLeaveTimer);
  node.classList.toggle("error", isError);
  node.classList.remove("expanded");
  const show = () => {
    node.textContent = text;
    node.classList.add("shown");
  };
  // The same text again isn't a change: cleared first, so it's read out
  if (node.textContent === text) {
    node.textContent = "";
    requestAnimationFrame(show);
  } else {
    show();
  }
  toastTimer = setTimeout(hideToast, isError ? 5000 : 2600);
  haptic.notify(isError ? "error" : "success");
}

// A long toast (a module's exception) is cut to a few lines: a tap shows
// all of it and keeps it on screen a while longer
function expandToast() {
  const node = $("#toast");
  if (!node.classList.contains("shown") || node.scrollHeight <= node.clientHeight) return;
  node.classList.add("expanded");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(hideToast, 10000);
}

function hideToast() {
  const node = $("#toast");
  node.classList.remove("shown", "expanded");
  toastLeaveTimer = setTimeout(() => (node.textContent = ""), 180); // after the fade out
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
  navToken++;
  endBoot();
  $$(".view").forEach((v) => (v.hidden = true));
  $("#tabbar").hidden = true;
  document.body.classList.remove("has-bottom-bar");
  if (title) $("#blocked-title").textContent = title;
  if (text) $("#blocked-text").textContent = text;
  const view = $("#view-blocked");
  view.hidden = false;
  replay(view, "enter-fade");
  if (tg) tg.BackButton.hide();
}

async function withBusy(button, fn) {
  button.disabled = true;
  button.classList.add("busy");
  try {
    return await fn();
  } finally {
    button.disabled = false;
    button.classList.remove("busy");
  }
}

// Error of a text field: the text is shown under it (`errorNode`, role
// "alert", so it's read out once) and tied to it with aria-describedby
function setFieldError(field, errorNode, message) {
  const ids = (field.getAttribute("aria-describedby") || "").split(" ").filter((id) => id && id !== errorNode.id);
  errorNode.textContent = message || "";
  errorNode.hidden = !message;
  if (message) {
    field.setAttribute("aria-invalid", "true");
    ids.unshift(errorNode.id);
  } else {
    field.removeAttribute("aria-invalid");
  }
  if (ids.length) field.setAttribute("aria-describedby", ids.join(" "));
  else field.removeAttribute("aria-describedby");
}

// Error handler of a field's action: instead of a toast, the message stays
// under the field until it's edited. Access errors still block the panel
function failField(field, errorNode, shakeNode) {
  return (err) => {
    if (err instanceof AccessError) return handleError(err);
    shake(shakeNode);
    haptic.notify("error");
    setFieldError(field, errorNode, err.message);
  };
}

function fieldErrorNode(id) {
  return el("p", { class: "field-error", id, role: "alert", hidden: true });
}

// Tablist and radiogroup keyboard: one Tab stop (the selected item has
// tabindex 0), ←/→ (↑/↓) and Home/End move and activate, like native radios
function rovingKeys(container, activate) {
  container.addEventListener("keydown", (e) => {
    const items = $$("button", container).filter((b) => !b.disabled);
    const at = items.indexOf(document.activeElement);
    if (at < 0) return;
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    let next;
    if (step) next = items[(at + step + items.length) % items.length];
    else if (e.key === "Home") next = items[0];
    else if (e.key === "End") next = items[items.length - 1];
    else return;
    e.preventDefault();
    next.focus();
    activate(next);
  });
}

function autoGrow(textarea) {
  const fit = () => {
    textarea.style.height = "auto";
    textarea.style.height = textarea.scrollHeight + "px";
  };
  textarea.addEventListener("input", fit);
  requestAnimationFrame(fit);
}

/* ---------------------------------------------------------------- navigation */

const VIEW_ANIMATIONS = ["enter-fade", "enter-right", "enter-left", "enter-push", "enter-pop"];

// Increased by every navigation: late responses of a page the user has
// already left must not switch the view back
let navToken = 0;

function showView(name, animation = "fade") {
  let shown = null;
  for (const view of $$(".view")) {
    view.hidden = view.dataset.view !== name;
    view.classList.remove(...VIEW_ANIMATIONS);
    if (!view.hidden) shown = view;
  }
  document.body.classList.toggle("has-bottom-bar", name === "logs");
  if (name !== "logs") toggleLogsMenu(false);
  window.scrollTo(0, 0);
  if (shown && animation) replay(shown, "enter-" + animation);
}

/* The view slides in as one piece: its data is rendered first (waiting at
   most WAIT_FOR_DATA), so content doesn't jump or animate inside a moving
   view. Data that comes later only fades in, in `fadeTargets` (selectors
   or nodes, or a function returning them, called after the data is in). */
async function navigate(token, view, animation, request, onData, { fadeTargets = [], after, onFail } = {}) {
  let data = null;
  let failed = null;
  const settled = request.then(
    (d) => (data = d),
    (e) => (failed = e || new Error("Failed"))
  );
  // `onFail` takes away what was shown while waiting (skeletons)
  const fail = () => {
    if (onFail) onFail();
    handleError(failed);
  };
  await Promise.race([settled, sleep(WAIT_FOR_DATA)]);
  if (token !== navToken) return;

  if (data) onData(data);
  showView(view, animation);
  if (data && after) after(false);
  if (data || failed) return failed && fail();

  await settled;
  if (token !== navToken) return;
  if (failed) return fail();
  onData(data);
  const targets = typeof fadeTargets === "function" ? fadeTargets() : fadeTargets;
  targets.forEach((target) => fadeIn(typeof target === "string" ? $(target) : target));
  if (after) after(true);
}

// `node` and the blocks after it in its view: when late data changes its
// height, they move, so they fade in with it instead of jumping
function fromNode(node) {
  const out = [];
  for (let n = node; n; n = n.nextElementSibling) if (!n.hidden) out.push(n);
  return out;
}

// The active tab and its pill, without switching the view
function markTab(tab, instant = false) {
  state.tab = tab;
  $$(".tabs button").forEach((b) => {
    b.setAttribute("aria-selected", String(b.dataset.tab === tab));
    b.tabIndex = b.dataset.tab === tab ? 0 : -1;
  });
  placePill($(".tabs"), $(`.tabs button[data-tab="${tab}"]`), instant);
}

// `keyboard`: arrows on the tablist switch views without a slide, a key
// held down or pressed quickly must not queue up motion
function selectTab(tab, { initial = false, keyboard = false } = {}) {
  const token = ++navToken;
  const from = TABS.indexOf(state.tab);
  const to = TABS.indexOf(tab);
  let animation = to > from ? "right" : to < from ? "left" : "fade";
  // Back from a module to the tab it was opened from
  if (state.current && tab === state.tab) animation = "pop";
  if (initial || keyboard) animation = null; // the first screen uses its own entrance
  if (tab !== state.tab) haptic.select();

  markTab(tab, initial);
  closeModule();

  if (tab === "status") {
    // Already filled: show at once and refresh the numbers in place
    showView("status", animation);
    loadStatus(takeBoot("status")).catch(handleError);
  } else if (tab === "modules" || tab === "menus") {
    // Both tabs are built from one module list
    if (modulesKey !== null) {
      // Already rendered: shown as is, refreshed in place only if outdated
      showView(tab, animation);
      if (modulesStale()) {
        fetchModules()
          .then((data) => token === navToken && applyModules(data))
          .catch(handleError);
      }
    } else {
      const lists = tab === "menus" ? "#list-menus" : "#module-lists";
      navigate(token, tab, animation, fetchModules(), applyModules, { fadeTargets: [lists] });
    }
  } else if (tab === "logs") {
    const show = (data) => {
      if (!isCurrentLogs(data)) return;
      renderLogs(data, { initial: true });
      announceLogs(t("logs.shown", { n: data.lines.length }));
    };
    // The first time, the lines loaded by boot() show at once; if they may be
    // outdated, the newer ones are added in place, like the refresh button
    const preloaded = takeBoot("logs");
    const stale = preloaded && Date.now() - preloaded.at > LOGS_FRESH;
    const request = preloaded
      ? Promise.resolve({ ...preloaded.data, level: preloaded.level, seq: logsSeq })
      : fetchLogs();
    navigate(token, "logs", animation, request, show, {
      fadeTargets: ["#logs"],
      after: () => {
        placePill($(".levels"), $(".levels button[aria-checked='true']"), true);
        scrollLogsDown(false);
        if (stale) {
          fetchLogs({ newer: true })
            .then((data) => {
              if (token !== navToken || !isCurrentLogs(data)) return;
              const fresh = renderLogs(data);
              if (fresh) {
                scrollLogsDown(true);
                announceLogs(t("logs.new", { n: fresh }));
              }
            })
            .catch(handleError);
        }
      },
    });
  }
}

function closeModule() {
  if (!state.current) return;
  state.current = null;
  state.moduleData = null;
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
  $("#uptime-value").textContent = formatUptime(seconds);
  // With days ("412d 01:02:03") a smaller size keeps it on one line at 320px
  $("#uptime").classList.toggle("days", seconds >= 86400);
}

// Fill a placeholder: only the first time it leaves the skeleton, with
// `reveal` it fades in then
function fill(selector, text, reveal = false) {
  const node = $(selector);
  node.textContent = text;
  if (node.classList.contains("skeleton")) {
    node.classList.remove("skeleton");
    if (reveal) replay(node, "loaded");
  }
  return node;
}

// Status rows are filled without a reveal: on the first show they appear
// one after another (stagger in loadStatus), a second effect was too much
function renderStatus(s) {
  fill("#acc-name", s.account.name, true);
  fill("#acc-user", s.account.username ? "@" + s.account.username : `id ${s.account.id}`, true);
  fill("#st-version", s.version);
  const build = fill("#st-build", s.build || t("status.build_unknown"));
  if (s.build_url) build.href = s.build_url;
  else build.removeAttribute("href");
  fill("#st-modules", s.modules);
  fill("#st-bot", s.bot ? "@" + s.bot : t("status.bot_missing"));
  fill("#st-python", s.python);
  fill("#st-telethon", s.telethon);
  fill("#st-aiogram", s.aiogram);
}

// Changed by every language switch. A status requested before the switch
// (or answered while it is saved) carries the old language: it's ignored
let languageVersion = 0;
let languagePending = 0;

// `preloaded`: the status fetched by boot()
async function loadStatus(preloaded = null) {
  const version = languageVersion;
  const s = preloaded || (await api("/api/status"));
  const first = !state.status;
  state.status = s;
  // The panel shares the language with the userbot (.setlang). If it was
  // never set, the Telegram language becomes the language of both
  const switched = version !== languageVersion || languagePending > 0;
  if (switched) {
    // the user has just chosen a language: it wins
  } else if (s.language && s.language !== lang) applyLanguage(s.language);
  else if (!s.language) api("/api/language", { method: "POST", body: { language: lang } }).catch(() => {});
  renderStatus(s);

  state.uptimeBase = s.uptime;
  state.uptimeAt = Date.now();
  tickUptime();
  if (first) {
    replay($("#uptime"), "loaded");
    stagger($("#status-info"));
  }
}

async function setLanguage(code) {
  haptic.select();
  languageVersion++;
  languagePending++;
  applyLanguage(code);
  modulesChanged(); // descriptions of modules are translated by the userbot
  try {
    await api("/api/language", { method: "POST", body: { language: code } });
  } finally {
    languagePending--;
  }
}

async function checkUpdates() {
  const box = $("#updates");
  const data = await api("/api/update/check", { method: "POST" });
  box.replaceChildren();

  if (!data.behind) {
    box.append(el("p", { text: t("status.latest") }));
    $("#btn-update").hidden = true;
  } else {
    box.append(el("p", { text: t("status.behind", { n: data.behind }) }));
    const list = el("ul");
    for (const c of data.commits) {
      list.append(el("li", {}, el("span", { class: "sha", text: c.sha }), c.message));
    }
    box.append(list);
    $("#btn-update").hidden = false;
    flash($("#btn-update"));
  }
  $("#updates-wrap").classList.add("open");
}

async function runRestart(kind) {
  const isUpdate = kind === "update";
  const ok = await confirmAction(t(isUpdate ? "confirm.update" : "confirm.restart"));
  if (!ok) return;

  const before = state.status || {};
  await api(isUpdate ? "/api/update" : "/api/restart", { method: "POST" });
  // The tunnel gets a new address after restart, so this page can't
  // reconnect: the bot menu button is updated with the new one. An own
  // domain stays, there the panel comes back by itself
  showBlocked(
    t(isUpdate ? "blocked.updating" : "blocked.restarting"),
    t(before.permanent ? "blocked.after_restart_same" : "blocked.after_restart"),
  );
  waitRestart(before.started);
}

// How long the old process may keep answering (an update downloads and
// installs first) before the panel decides that nothing was restarted
const RESTART_WAIT = 180000;
const RESTART_POLL = 2000;

// After a restart was asked: reloads the panel when a new process answers
// (own domain), and gives the panel back if the old one is still there
// (an update that failed or had nothing to restart for)
async function waitRestart(started) {
  const token = navToken;
  const until = Date.now() + RESTART_WAIT;
  let same = false;
  while (Date.now() < until) {
    await sleep(RESTART_POLL);
    if (token !== navToken) return;
    try {
      const s = await api("/api/status");
      if (s.started !== started) return location.reload();
      same = true;
    } catch {
      same = false; // down: restarting, or the tunnel address is gone
    }
  }
  if (!same || token !== navToken) return;
  $("#tabbar").hidden = false;
  selectTab("status");
  toast(t("blocked.not_restarted"), true);
}

/* ---------------------------------------------------------------- modules */

// The answer remembers when it was asked for: a list requested before the
// panel changed something (`modulesAt = 0`) is shown, but isn't taken as fresh
const fetchModules = () => {
  const asked = Date.now();
  return api("/api/modules").then((data) => ({ ...data, asked }));
};
// The list is fetched again on the tab only when it may be outdated
const MODULES_MAX_AGE = 30000;
let modulesKey = null; // the last list as JSON: an unchanged one isn't re-rendered
let modulesAt = 0; // when it was fetched, 0: changed by the panel, fetch again
let modulesChangedAt = 0; // when the panel last changed something in it

const modulesStale = () => Date.now() - modulesAt > MODULES_MAX_AGE;
function modulesChanged() {
  modulesAt = 0;
  modulesChangedAt = Date.now();
}

function applyModules({ asked = Date.now(), ...data }) {
  if (asked >= modulesChangedAt) modulesAt = Date.now();
  const key = JSON.stringify(data);
  if (key === modulesKey) return;
  modulesKey = key;
  state.modules = data.modules;
  state.prefix = data.prefix;
  renderModules();
}

async function loadModules() {
  applyModules(await fetchModules());
}

function moduleIcon(m) {
  return m.icon ? el("span", { class: "module-icon", text: m.icon }) : null;
}

// Own element, so a too long name is cut with an ellipsis (see .module-row).
// dir="auto": an Arabic or Hebrew name is cut at its end, not its start
function moduleName(text) {
  return el("span", { class: "name", dir: "auto", text });
}

function renderModules() {
  const query = $("#module-search").value.trim().toLowerCase();
  const match = (m) =>
    !query ||
    m.name.toLowerCase().includes(query) ||
    m.commands.some((c) => c.name.toLowerCase().includes(query));

  // Menus tab: modules with their own page in the panel, not filtered by the
  // search of the Modules tab
  const menus = state.modules.filter((m) => m.page);
  $("#list-menus").replaceChildren(
    ...(menus.length
      ? menus.map((m) =>
          el(
            "button",
            { class: "row module-row", type: "button", onclick: () => openModule(m, "menu") },
            el("span", { class: "title" }, moduleIcon(m) || el("span", { class: "module-icon", text: "▦" }), moduleName(m.name)),
            chevron()
          )
        )
      : [el("p", { class: "empty", text: t("menus.empty") })])
  );

  // One list, built-in and installed together, by name (server order)
  const list = $("#list-modules");
  const items = state.modules.filter(match);
  if (!items.length) {
    list.replaceChildren(el("p", { class: "empty", text: query ? t("modules.not_found") : t("modules.empty") }));
  } else {
    list.replaceChildren(
      ...items.map((m) =>
        el(
          "button",
          { class: "row module-row", type: "button", onclick: () => openModule(m, "module") },
          // No icons on the Modules tab: they belong to the Menus tab
          el("span", { class: "title" }, moduleName(m.name)),
          el(
            "span",
            { class: "meta" },
            t("modules.commands", { n: m.commands.length }),
            chevron()
          )
        )
      )
    );
  }
}

async function installModule(event) {
  event.preventDefault();
  const input = $("#install-source");
  const source = input.value.trim();
  const fail = failField(input, $("#install-error"), $("#install-form"));
  if (!source) {
    fail(new Error(t("modules.source_required")));
    return input.focus();
  }

  setFieldError(input, $("#install-error"), null);
  await withBusy($("#install-btn"), async () => {
    let data;
    try {
      data = await api("/api/modules/install", { method: "POST", body: { source } });
    } catch (err) {
      return fail(err);
    }
    input.value = "";
    toast(
      data.installed.length
        ? t("modules.installed_toast", { names: data.installed.join(", ") })
        : t("modules.installed_one")
    );
    await loadModules();
  });
}

function skeletonGroup(rows = 3) {
  const group = el("div", { class: "group" });
  for (let i = 0; i < rows; i++) {
    group.append(
      el("div", { class: "row" }, el("span", { class: "skeleton", text: "Loading setting" }), el("span", { class: "skeleton", text: "value" }))
    );
  }
  return group;
}

// "menu": only the page; "module": only the settings
async function fetchModuleData(m, mode) {
  const [page, config] = await Promise.all([
    mode === "menu" && m.page ? api(`/api/modules/${enc(m.class)}/page`) : null,
    mode === "module" && m.config ? api(`/api/modules/${enc(m.class)}/config`) : null,
  ]);
  return { page: page && page.sections, config: config && config.options };
}

// `mode` "menu" (Menus tab): the module's page; "module" (Modules tab): its
// settings, commands and Unload. Back returns to the tab it was opened from
// `animation`: "push" by default (from a list or a link on a page)
function openModule(m, mode = "module", animation = "push") {
  const token = ++navToken;
  const isMenu = mode === "menu" && m.page;
  mode = isMenu ? "menu" : "module";
  state.current = m;
  state.mode = mode;
  state.moduleData = null;
  haptic.impact("light");
  renderModuleHead(m, mode);
  // Shown only if the data is late: the view slides in without waiting more
  $("#md-page").replaceChildren(...(isMenu ? [skeletonGroup()] : []));
  $("#md-config").replaceChildren(...(!isMenu && m.config ? [skeletonGroup(2)] : []));
  $("#view-module").setAttribute("aria-labelledby", `tab-${state.tab}`);
  if (tg) tg.BackButton.show();

  navigate(
    token,
    "module",
    animation,
    fetchModuleData(m, mode),
    (data) => {
      if (state.current !== m || state.mode !== mode) return;
      state.moduleData = data;
      renderModuleData(m, data);
    },
    // The page and settings replace skeletons of another height: the titles,
    // commands and Unload under them fade in too, instead of jumping
    {
      fadeTargets: () => fromNode(isMenu ? $("#md-page") : m.config ? $("#md-config") : null),
      // Nothing came: the error is in the toast, skeletons would shimmer forever
      onFail: () => {
        $("#md-page").replaceChildren();
        $("#md-config").replaceChildren();
      },
    }
  );
}

// From a `ui.row(module=...)` link on a module page:
// opens its settings and commands
async function openModuleByClass(className) {
  if (!state.modules.length) applyModules(await fetchModules());
  const target = state.modules.find((m) => m.class === className);
  if (target) openModule(target, "module");
}

function renderModuleHead(m, mode) {
  const isMenu = mode === "menu";
  $("#md-name").textContent = m.name;
  // The icon only in the menu mode, like the lists of the two tabs
  const icon = $("#md-icon");
  icon.hidden = !isMenu || !m.icon;
  icon.textContent = isMenu ? m.icon || "" : "";
  $("#md-doc").textContent = m.doc;
  // Links between the two modes of a module with a page
  $("#md-to-menu").hidden = isMenu || !m.page;
  $("#md-to-module").hidden = !isMenu;
  $("#md-page").hidden = !isMenu;
  $("#md-config-title").hidden = isMenu || !m.config;
  $("#md-config").hidden = isMenu;
  $("#md-commands-title").hidden = isMenu;
  $("#md-commands").hidden = isMenu;
  // Updater and Loader: the server refuses to unload them
  $("#md-actions").hidden = isMenu || !!m.locked;
  $("#md-unload-note").hidden = isMenu || !m.locked;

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
  if (!m.commands.length) commands.append(el("p", { class: "empty", text: t("module.no_commands") }));
}

function renderModuleData(m, data) {
  if (data.page) renderPage(m, data.page);
  if (data.config) {
    const group = el("div", { class: "group" });
    for (const opt of data.config) group.append(renderOption(m, opt));
    $("#md-config").replaceChildren(group);
  }
}

/* ---------------------------------------------------------------- module page */

// Text typed but not saved in the page's fields, by widget id. An action
// renders the whole page anew: without this it would wipe the other fields
function pageDrafts() {
  const drafts = new Map();
  for (const box of $$("#md-page .option[data-wid]")) {
    const draft = box.draft && box.draft();
    if (draft && draft.value !== draft.server) drafts.set(box.dataset.wid, draft);
  }
  return drafts;
}

// Puts `drafts` back, except `skip` (the field just sent: its text is used)
// and fields whose value was changed on the server meanwhile
function restoreDrafts(drafts, skip) {
  for (const box of $$("#md-page .option[data-wid]")) {
    const draft = drafts.get(box.dataset.wid);
    if (!draft || box.dataset.wid === skip || !box.draft || box.draft().server !== draft.server) continue;
    box.restore(draft.value);
  }
}

function renderPage(m, sections) {
  const nodes = [];
  for (const section of sections) {
    const items = section.items.map((widget) => renderWidget(m, widget)).filter(Boolean);
    if (!items.length) {
      // Nothing in it (e.g. no rules yet): its note is the empty state, no
      // title over an empty block; without a note the section isn't shown
      if (section.note) nodes.push(el("div", { class: "group" }, el("p", { class: "empty", text: section.note })));
      continue;
    }
    if (section.title) nodes.push(el("h2", { class: "group-title", text: section.title }));
    nodes.push(el("div", { class: "group" }, ...items));
    if (section.note) nodes.push(el("p", { class: "note", text: section.note }));
  }
  $("#md-page").replaceChildren(...nodes);
}

// `ready`: resolves when the control may be replaced (a switch knob has
// finished sliding)
async function pageAction(m, widget, value, ready) {
  const data = await api(`/api/modules/${enc(m.class)}/page`, {
    method: "POST",
    body: { id: widget.id, value },
  });
  modulesChanged(); // an action may load or unload modules
  await ready;
  if (state.current !== m || state.mode !== "menu") return;

  if (state.moduleData) state.moduleData.page = data.sections;
  const drafts = pageDrafts();
  renderPage(m, data.sections);
  // An id may be a number, `dataset` holds strings
  restoreDrafts(drafts, String(widget.id));
  const fresh = $$("#md-page [data-wid]").find((n) => n.dataset.wid === String(widget.id));
  flash(fresh);
  if (data.message) toast(data.message);
  else haptic.notify("success");
}

// Links of page rows: the server allows only these schemes too (`ui.row`),
// a `javascript:` link would run on the panel's origin
const URL_SCHEMES = ["https:", "http:", "tg:"];
function safeUrl(url) {
  if (!url) return false;
  try {
    return URL_SCHEMES.includes(new URL(url).protocol);
  } catch {
    return false; // relative or broken
  }
}

let widgetSeq = 0;
// Shown for an empty value or title of a page widget
const EMPTY_VALUE = "—";

// Error of a control: `node` shakes, the message is shown
const failWith = (node) => (err) => {
  shake(node);
  handleError(err);
};

// Switch that saves itself with `save(checked, ready)`; turned back if it
// fails. The saved row is rendered anew: `ready` holds that back until the
// knob has slid (260 ms), a faster answer made it jump to the end
function bindSwitch(input, row, save) {
  input.addEventListener("change", () => {
    haptic.impact("light");
    input.disabled = true;
    save(input.checked, settled(input)).catch((err) => {
      input.checked = !input.checked;
      input.disabled = false;
      failWith(row)(err);
    });
  });
}

// Button of a page widget (button or list item) without a value
function bindPageButton(button, shakeNode, m, w) {
  button.addEventListener("click", async () => {
    if (w.confirm && !(await confirmAction(w.confirm))) return;
    haptic.impact("medium");
    withBusy(button, () => pageAction(m, w, null)).catch(failWith(shakeNode));
  });
}

function labelBlock(text, doc, forId) {
  return el(
    "span",
    { class: "label" },
    forId ? el("label", { for: forId, text }) : el("span", { text }),
    doc ? el("span", { class: "doc", text: doc }) : null
  );
}

// Ready colors and the system palette. The palette's circle has a rainbow
// edge and shows the current color, also when it isn't one of the ready ones
function renderColor(m, w, id) {
  const labelId = `${id}-label`;
  const custom = el("input", { type: "color", class: "swatch custom", value: w.value, "aria-label": t("color.custom") });
  const swatches = w.presets.map((color) => {
    const swatch = el("button", {
      class: "swatch",
      type: "button",
      "aria-label": color,
      "aria-pressed": String(color === w.value),
      onclick: () => color !== w.value && save(color),
    });
    swatch.style.setProperty("--swatch", color);
    return swatch;
  });
  const controls = [...swatches, custom];
  const box = el(
    "div",
    { class: "option", "data-wid": w.id, role: "group", "aria-labelledby": labelId },
    el("span", { class: "option-title", id: labelId, text: w.label }),
    w.doc ? el("p", { class: "doc", text: w.doc }) : null,
    el("div", { class: "swatches" }, ...controls)
  );

  function save(color) {
    haptic.select();
    for (const c of controls) c.disabled = true;
    pageAction(m, w, color).catch((err) => {
      custom.value = w.value;
      for (const c of controls) c.disabled = false;
      failWith(box)(err);
    });
  }

  // "change" comes when the palette is closed, "input" on every move in it
  custom.addEventListener("change", () => custom.value !== w.value && save(custom.value));
  return box;
}

// Pictures already loaded, by module and widget: {version, url}. The page is
// rendered anew after every action, the old picture stays until the new one
const pageImages = new Map();

function renderImage(m, w) {
  const key = `${m.class}/${w.id}`;
  const shown = pageImages.get(key);
  const box = el("div", { class: "page-image" });
  box.style.height = `${w.height}px`;
  const img = el("img", { alt: w.alt });
  if (shown) {
    img.src = shown.url;
    box.append(img);
    if (w.version !== undefined && shown.version === w.version) return box;
  }

  box.classList.add(shown ? "stale" : "skeleton");
  box.setAttribute("aria-busy", "true");
  api(`/api/modules/${enc(m.class)}/image?id=${enc(w.id)}`, { blob: true })
    .then(async (blob) => {
      const url = URL.createObjectURL(blob);
      // Decoded before it's shown: no blank frame between the two pictures
      const next = el("img", { alt: w.alt, src: url });
      await next.decode();
      if (!box.isConnected) return URL.revokeObjectURL(url); // a newer page is shown
      const old = pageImages.get(key);
      pageImages.set(key, { version: w.version, url });
      box.replaceChildren(next);
      if (old) URL.revokeObjectURL(old.url);
      if (!shown) replay(next, "fade-in");
    })
    .catch((err) => {
      // The old picture would show settings which are gone. A long text makes
      // the block higher
      box.style.minHeight = box.style.height;
      box.style.height = "";
      box.replaceChildren(el("p", { class: "page-text hint", text: err.message }));
    })
    .finally(() => {
      box.classList.remove("stale", "skeleton");
      box.removeAttribute("aria-busy");
    });
  return box;
}

function renderWidget(m, w) {
  const id = `w-${++widgetSeq}`;

  if (w.type === "color") return renderColor(m, w, id);
  if (w.type === "image") return renderImage(m, w);

  if (w.type === "text") {
    if (!w.text.trim()) return null; // a blank line would be an empty stripe
    return el("p", { class: "page-text" + (w.hint ? " hint" : "") + (w.mono ? " mono" : ""), text: w.text });
  }

  if (w.type === "row" && w.module) {
    // Link to another module of the panel
    return el(
      "button",
      { class: "row module-row", type: "button", onclick: () => openModuleByClass(w.module).catch(handleError) },
      el("span", { class: "title" }, moduleName(w.label)),
      el("span", { class: "meta" }, w.value || null, chevron())
    );
  }

  if (w.type === "row" && w.page) {
    // The module's own site (miniapp_public). Same origin, so Telegram's
    // script there still knows the user; its Back button returns here
    const path = `/p/${enc(m.class)}/${String(w.page).split("/").map(enc).join("/")}`;
    return el(
      "button",
      { class: "row module-row", type: "button", onclick: () => location.assign(path) },
      el("span", { class: "title" }, moduleName(w.label)),
      el("span", { class: "meta" }, w.value || null, chevron())
    );
  }

  if (w.type === "row") {
    return el(
      "div",
      { class: "row" },
      el("span", { text: w.label }),
      safeUrl(w.url)
        ? el("a", { href: w.url, target: "_blank", rel: "noopener", text: w.value || w.url })
        : el("span", { text: w.value || EMPTY_VALUE }) // unset, not a blank
    );
  }

  if (w.type === "item") {
    const row = el(
      "div",
      { class: "row item-row", "data-wid": w.id },
      el("span", { class: "label" }, el("span", { text: w.title || EMPTY_VALUE }), w.subtitle ? el("span", { class: "doc", text: w.subtitle }) : null)
    );
    if (w.action) {
      const action = el("button", { class: "item-action", type: "button", text: w.action });
      bindPageButton(action, row, m, w);
      row.append(action);
    }
    return row;
  }

  if (w.type === "toggle") {
    const input = el("input", { id, type: "checkbox", class: "switch", role: "switch" });
    input.checked = w.value;
    const row = el("div", { class: "row switch-row", "data-wid": w.id }, labelBlock(w.label, w.doc, id), input);
    // The whole row toggles, like in Telegram settings
    row.addEventListener("click", (e) => {
      if (e.target === input || e.target.tagName === "LABEL") return; // native
      input.click();
    });
    bindSwitch(input, row, (checked, ready) => pageAction(m, w, checked, ready));
    return row;
  }

  if (w.type === "select") {
    const select = el("select", { id });
    for (const o of w.options) select.append(el("option", { value: o.value, text: o.label }));
    // A value that isn't an option (unset, or the option is gone) is shown
    // as a disabled entry instead of a blank select; no options: "empty"
    if (!w.options.some((o) => o.value === w.value)) {
      const label = w.options.length ? w.value || EMPTY_VALUE : t("config.empty");
      select.prepend(el("option", { value: w.value, text: label, disabled: true }));
    }
    select.disabled = !w.options.length;
    select.value = w.value;
    const row = el("div", { class: "row select-row", "data-wid": w.id }, labelBlock(w.label, w.doc, id), select);
    select.addEventListener("change", () => {
      haptic.select();
      select.disabled = true;
      pageAction(m, w, select.value).catch((err) => {
        select.value = w.value;
        select.disabled = false;
        failWith(row)(err);
      });
    });
    return row;
  }

  if (w.type === "button") {
    const style = w.style && w.style !== "default" ? " " + w.style : "";
    const button = el("button", { class: "row action" + style, type: "button", "data-wid": w.id, text: w.label });
    bindPageButton(button, button, m, w);
    return button;
  }

  if (w.type === "input") {
    const multiline = w.kind === "multiline";
    const field = multiline
      ? el("textarea", { id, rows: "2", placeholder: w.placeholder, maxlength: w.max_length })
      : el("input", {
          id,
          type: "text",
          autocomplete: "off",
          spellcheck: "false",
          placeholder: w.placeholder,
          maxlength: w.max_length,
          inputmode: w.kind === "number" ? "decimal" : undefined,
        });
    field.value = w.value;
    if (multiline) autoGrow(field);

    if (w.doc) field.setAttribute("aria-describedby", `${id}-doc`);
    const error = fieldErrorNode(`${id}-error`);
    const save = el("button", { class: "btn", type: "button", text: w.submit || t("config.save") });
    const box = el(
      "div",
      { class: "option", "data-wid": w.id },
      el("label", { for: id, text: w.label }),
      w.doc ? el("p", { class: "doc", id: `${id}-doc`, text: w.doc }) : null,
      field,
      error,
      el("div", { class: "opt-actions" }, save)
    );

    // "Save" needs a change, an action ("Add", "Run") needs any text
    const refresh = () => (save.disabled = w.submit ? !field.value.trim() : field.value === w.value);
    const submit = async () => {
      if (w.confirm && !(await confirmAction(w.confirm))) return;
      return withBusy(save, () => pageAction(m, w, field.value))
        .catch(failField(field, error, box))
        .finally(refresh);
    };

    save.addEventListener("click", submit);
    field.addEventListener("input", () => {
      setFieldError(field, error, null);
      refresh();
    });
    if (!multiline) field.addEventListener("keydown", (e) => e.key === "Enter" && !save.disabled && submit());
    refresh();
    // Kept over a re-render of the page, see pageDrafts
    box.draft = () => ({ server: w.value, value: field.value });
    box.restore = (value) => {
      field.value = value;
      field.dispatchEvent(new Event("input")); // the button state, the height of a textarea
    };
    return box;
  }

  return el("p", { class: "page-text hint", text: t("module.unsupported", { type: w.type }) });
}

/* ---------------------------------------------------------------- config */

const showDefault = (opt) =>
  opt.default_unset
    ? t("config.not_set")
    : opt.kind === "bool"
      ? t(opt.default === "True" ? "config.on" : "config.off")
      : opt.default === ""
        ? t("config.empty")
        : opt.default;

// "Default: …" on one line, cut with an ellipsis (a list of 120 chat ids);
// the full value is in the title and opens with a tap
function defaultValue(opt) {
  const text = t("config.default", { value: showDefault(opt) });
  return el("span", {
    class: "default-value",
    title: text,
    text,
    onclick: (e) => e.currentTarget.classList.toggle("open"),
  });
}

// `ready`: as in pageAction
async function saveOption(m, opt, value, node, ready) {
  const data = await api(`/api/modules/${enc(m.class)}/config`, {
    method: "POST",
    body: { key: opt.key, value, raw: Boolean(opt.raw) },
  });
  await ready;
  Object.assign(opt, data, { raw: false });
  const fresh = renderOption(m, opt);
  node.replaceWith(fresh);
  flash(fresh);
  toast(value === null ? t("config.reset_done", { key: opt.key }) : t("config.saved", { key: opt.key }));
}

function renderOption(m, opt) {
  const id = `opt-${++widgetSeq}`;
  const kind = opt.raw ? "raw" : opt.kind;
  let node;
  const rerender = () => {
    const fresh = renderOption(m, opt);
    node.replaceWith(fresh);
    fadeIn(fresh);
  };

  // Typed controls guess the type, raw text accepts any Python literal
  const modeText = kind === "raw" ? (opt.kind !== "raw" ? t("config.as_typed") : null) : t("config.as_text");
  const modeLink = el("button", {
    class: "text-link",
    type: "button",
    text: modeText,
    hidden: !modeText,
    onclick: () => {
      opt.raw = kind !== "raw";
      rerender();
    },
  });

  if (kind === "bool") {
    const input = el("input", { id, type: "checkbox", class: "switch", role: "switch" });
    input.checked = opt.value === "True";
    node = el(
      "div",
      { class: "row switch-row" },
      el(
        "span",
        { class: "label" },
        el("label", { for: id, text: opt.key }),
        opt.doc ? el("span", { class: "doc", text: opt.doc }) : null,
        el("span", { class: "doc" }, defaultValue(opt), " · ", modeLink)
      ),
      input
    );
    bindSwitch(input, node, (checked, ready) => saveOption(m, opt, checked ? "True" : "False", node, ready));
    return node;
  }

  const numeric = kind === "int" || kind === "float";
  let field;
  if (numeric) {
    field = el("input", {
      id,
      type: "text",
      class: "mono",
      autocomplete: "off",
      spellcheck: "false",
      inputmode: kind === "int" ? "numeric" : "decimal",
    });
    field.value = opt.value;
  } else {
    field = el("textarea", { id, rows: "1", spellcheck: "false", class: kind === "raw" ? "mono" : undefined });
    // A string switched to raw mode is shown as a literal: "text". An unset
    // (None) value is an empty field saying "not set", typed as a literal
    field.value = opt.unset ? "" : kind === "raw" && opt.kind === "str" ? JSON.stringify(opt.value) : opt.value;
    if (opt.unset) field.placeholder = t("config.not_set");
    autoGrow(field);
  }
  const initial = field.value;
  field.setAttribute("aria-describedby", (opt.doc ? `${id}-doc ` : "") + `${id}-default`);
  const error = fieldErrorNode(`${id}-error`);

  const save = el("button", { class: "btn", type: "button", text: t("config.save") });
  const reset = el("button", { class: "btn secondary", type: "button", text: t("config.reset") });
  node = el(
    "div",
    { class: "option" },
    el("label", { for: id, text: opt.key }),
    opt.doc ? el("p", { class: "doc", id: `${id}-doc`, text: opt.doc }) : null,
    field,
    error,
    // The mode link sits in the hint line, like in switch rows: in the
    // actions row it pushed Reset to a new line on narrow screens
    el(
      "p",
      { class: "default", id: `${id}-default` },
      defaultValue(opt),
      kind === "raw" ? " · " + t("config.literal") : null,
      modeText ? " · " : null,
      modeLink
    ),
    el("div", { class: "opt-actions" }, save, reset)
  );

  // Save is active only for a changed value, reset only for a non-default one
  const refresh = () => {
    save.disabled = field.value === initial && !opt.raw;
    reset.hidden = opt.value === opt.default;
  };
  const submit = (value) =>
    withBusy(value === null ? reset : save, () => saveOption(m, opt, value, node))
      .catch(failField(field, error, node))
      .finally(refresh);

  save.addEventListener("click", () => submit(field.value));
  reset.addEventListener("click", () => submit(null));
  field.addEventListener("input", () => {
    setFieldError(field, error, null);
    refresh();
  });
  field.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (numeric || !e.shiftKey) && !save.disabled) {
      e.preventDefault();
      submit(field.value);
    }
  });
  refresh();
  return node;
}

async function unloadModule() {
  const m = state.current;
  const question = m && t(m.core ? "module.unload_confirm_core" : "module.unload_confirm", { name: m.name });
  if (!m || !(await confirmAction(question))) return;

  await api("/api/modules/unload", { method: "POST", body: { name: m.class } });
  toast(t("module.unloaded", { name: m.name }));
  state.modules = state.modules.filter((x) => x !== m);
  renderModules();
  modulesChanged(); // the tab fetches the real list
  selectTab(state.tab);
}

/* ---------------------------------------------------------------- logs */

// Every request gets a number: only the response of the latest one is shown,
// so a late answer for the previous level doesn't replace the new one
let logsSeq = 0;
const LOGS_LIMIT = 500;
// `newer`: only lines after the last shown one are requested and added to
// the shown ones, so a refresh doesn't download the whole log again
function fetchLogs({ newer = false } = {}) {
  const seq = ++logsSeq;
  const level = state.logLevel;
  const had = state.logLines;
  const shown = newer && had && had.level === level && had.lines.length ? had.lines : null;
  const since = shown ? `&since=${shown[shown.length - 1].time}` : "";
  return api(`/api/logs?level=${level}&limit=${LOGS_LIMIT}${since}`).then((data) => ({
    lines: shown ? shown.concat(data.lines).slice(-LOGS_LIMIT) : data.lines,
    level,
    seq,
  }));
}
const isCurrentLogs = (data) => data.seq === logsSeq && state.tab === "logs";
const sameLine = (a, b) => a.time === b.time && a.level === b.level && a.text === b.text;

const logTime = (line) => new Date(line.time * 1000).toLocaleTimeString([], { hour12: false });
const logText = (line) => `${logTime(line)} ${line.text}`;
// Rendered line → its entry, for copying it on tap
const logLineData = new WeakMap();

function scrollLogsDown(smooth) {
  window.scrollTo({ top: document.body.scrollHeight, behavior: smooth && !reducedMotion ? "smooth" : "auto" });
}

// `initial`: just opened or level changed, nothing to highlight.
// Returns how many lines are new since the previous refresh
function renderLogs(data, { initial = false, keepNew = false } = {}) {
  const previous = state.logLines;
  state.logLines = data;
  const box = $("#logs");

  if (!data.lines.length) {
    box.replaceChildren(el("p", { class: "empty", text: t("logs.empty") }));
    return 0;
  }

  const seen = initial || keepNew ? Infinity : state.lastLogTime;
  let fresh = 0;
  const lineNode = (line) => {
    const node = el("p", { class: `log-line ${line.level}` }, el("time", { text: logTime(line) }), line.text);
    logLineData.set(node, line);
    if (seen && line.time > seen) {
      node.classList.add("new");
      node.style.setProperty("--i", fresh++);
      // One-shot: the line stays still when the box is re-rendered
      node.addEventListener("animationend", () => node.classList.remove("new"), { once: true });
    }
    return node;
  };

  // A refresh appends only new lines, if the shown ones are still there
  // (the buffer is in order); the oldest are dropped to keep the limit
  const last = previous && previous.lines.length && previous.lines[previous.lines.length - 1];
  let at = -1;
  if (!initial && !keepNew && last && $$(".log-line", box).length === previous.lines.length) {
    for (let i = data.lines.length - 1; i >= 0 && at < 0; i--) if (sameLine(data.lines[i], last)) at = i;
  }

  if (at >= 0) {
    box.append(...data.lines.slice(at + 1).map(lineNode));
    const extra = previous.lines.length - (at + 1);
    for (let i = 0; i < extra; i++) box.firstElementChild.remove();
  } else {
    box.replaceChildren(...data.lines.map(lineNode));
  }
  state.lastLogTime = Math.max(state.lastLogTime, data.lines[data.lines.length - 1].time);
  return fresh;
}

// The log box isn't a live region (every line would be read out): a short
// summary goes to the #logs-status region instead. Cleared first, so the
// same text ("0 entries" twice) is announced again
function announceLogs(text) {
  const node = $("#logs-status");
  node.textContent = "";
  requestAnimationFrame(() => (node.textContent = text));
}

async function refreshLogs() {
  const data = await spinWhile($("#logs-refresh"), fetchLogs({ newer: true }));
  if (!isCurrentLogs(data)) return;
  const fresh = renderLogs(data);
  scrollLogsDown(true);
  if (fresh) announceLogs(t("logs.new", { n: fresh }));
  else toast(t("logs.no_new")); // the toast is a status region itself
}

async function changeLevel(button) {
  if (state.logLevel === button.dataset.level) return;
  haptic.select();
  state.logLevel = button.dataset.level;
  $$(".levels button").forEach((x) => {
    x.setAttribute("aria-checked", String(x === button));
    x.tabIndex = x === button ? 0 : -1;
  });
  placePill($(".levels"), button);
  const data = await fetchLogs();
  if (!isCurrentLogs(data)) return;
  renderLogs(data, { initial: true });
  announceLogs(t("logs.shown", { n: data.lines.length }));
  fadeIn($("#logs"));
  scrollLogsDown(false);
}

// navigator.clipboard needs a focused secure page; some WebViews refuse it,
// then the old execCommand path is tried
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = el("textarea", { readonly: true, "aria-hidden": "true", class: "copy-buffer" });
    area.value = text;
    document.body.append(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    area.remove();
    return ok;
  }
}

// A tap copies one line. A text selection made by dragging is left alone
async function copyLogLine(e) {
  const node = e.target.closest(".log-line");
  const line = node && logLineData.get(node);
  if (!line || String(window.getSelection())) return;
  if (!(await copyText(logText(line)))) return toast(t("logs.copy_failed"), true);
  replay(node, "flash");
  toast(t("logs.copied"));
}

function toggleLogsMenu(open) {
  const button = $("#logs-more");
  const menu = $("#logs-menu");
  if (open === (button.getAttribute("aria-expanded") === "true")) return;
  button.setAttribute("aria-expanded", String(open));
  menu.hidden = !open;
  if (open) {
    haptic.select();
    replay(menu, "menu-in");
    $("[role=menuitem]", menu).focus();
  } else if (menu.contains(document.activeElement)) {
    button.focus();
  }
}

async function copyAllLogs() {
  toggleLogsMenu(false);
  const lines = (state.logLines && state.logLines.lines) || [];
  if (!lines.length) return toast(t("logs.nothing"));
  if (!(await copyText(lines.map(logText).join("\n")))) return toast(t("logs.copy_failed"), true);
  toast(t("logs.copied_all", { n: lines.length }));
}

async function clearLogs() {
  toggleLogsMenu(false);
  if (!(await confirmAction(t("logs.clear_confirm")))) return;
  haptic.impact("medium");
  await api("/api/logs/clear", { method: "POST" });
  const data = await fetchLogs();
  if (!isCurrentLogs(data)) return;
  renderLogs(data, { initial: true });
  fadeIn($("#logs"));
  toast(t("logs.cleared"));
}

/* ---------------------------------------------------------------- boot */

// The first data of every tab is loaded behind the start screen, so the
// first switch to a tab slides in at once instead of waiting for its data.
// A request slower than BOOT_MAX doesn't hold the panel: its tab loads it
// the usual way then
const BOOT_MAX = 8000;
// Preloaded logs older than this are shown and then refreshed in place
const LOGS_FRESH = 5000;
const booted = {}; // tab → its preloaded data, taken once

function takeBoot(tab) {
  const data = booted[tab] || null;
  delete booted[tab];
  return data;
}

function endBoot() {
  $("#boot").hidden = true;
  document.body.classList.remove("booting");
}

async function boot() {
  let failed = null;
  const status = api("/api/status").then(
    // Too late: its tab has already requested a fresh one
    (s) => document.body.classList.contains("booting") && (booted.status = s),
    (e) => (failed = e || new Error("Failed"))
  );
  const modules = fetchModules().then(applyModules);
  const level = state.logLevel;
  const logs = api(`/api/logs?level=${level}&limit=${LOGS_LIMIT}`).then(
    (data) => (booted.logs = { data, level, at: Date.now() })
  );
  // A failed status (e.g. no access) is shown at once. Failed modules or
  // logs only leave their tab to load them again. A status still pending
  // after BOOT_MAX is requested again by its tab, with skeletons
  await Promise.race([Promise.allSettled([status, modules, logs]), sleep(BOOT_MAX)]);
  endBoot();
  if (failed) return handleError(failed);
  selectTab("status", { initial: true });
}

/* ---------------------------------------------------------------- init */

function init() {
  applyLanguage(detectLanguage());

  if (tg) {
    applyColorScheme();
    tgCall("onEvent", "themeChanged", applyColorScheme);
    tg.ready();
    tg.expand();
    // Header and background follow the panel instead of a plain white bar
    tgCall("setHeaderColor", "secondary_bg_color");
    tgCall("setBackgroundColor", "secondary_bg_color");
    tgCall("setBottomBarColor", "secondary_bg_color");
    // Scrolling the logs up must not close the app
    tgCall("disableVerticalSwipes");
    tg.BackButton.onClick(() => selectTab(state.tab));
  }

  if (!tg || !tg.initData) return showBlocked();

  $$(".tabs button").forEach((b) => b.addEventListener("click", () => selectTab(b.dataset.tab)));

  $("#btn-check").addEventListener("click", (e) => withBusy(e.currentTarget, checkUpdates).catch(handleError));
  $("#btn-update").addEventListener("click", () => runRestart("update").catch(handleError));
  $("#btn-restart").addEventListener("click", () => runRestart("restart").catch(handleError));
  $("#install-form").addEventListener("submit", (e) => installModule(e).catch(handleError));
  $("#install-source").addEventListener("input", (e) => setFieldError(e.target, $("#install-error"), null));
  $("#module-search").addEventListener("input", () => renderModules());
  $("#md-unload").addEventListener("click", () => unloadModule().catch(handleError));
  // The two modes of a module with a page link to each other
  $("#md-open-menu").append(chevron());
  $("#md-open-module").append(chevron());
  $("#md-open-menu").addEventListener("click", () => state.current && openModule(state.current, "menu"));
  // Settings and commands belong to the Modules tab: from a menu it becomes
  // the active tab (Back returns there) and the view slides like a tab switch
  $("#md-open-module").addEventListener("click", () => {
    if (!state.current) return;
    const animation = TABS.indexOf("modules") > TABS.indexOf(state.tab) ? "right" : "push";
    if (state.tab !== "modules") markTab("modules");
    openModule(state.current, "module", animation);
  });
  $("#logs-refresh").addEventListener("click", () => refreshLogs().catch(handleError));
  $("#logs").addEventListener("click", (e) => copyLogLine(e).catch(handleError));
  $("#logs-more").addEventListener("click", () =>
    toggleLogsMenu($("#logs-more").getAttribute("aria-expanded") !== "true"),
  );
  $("#logs-copy").addEventListener("click", () => copyAllLogs().catch(handleError));
  $("#logs-clear").addEventListener("click", () => clearLogs().catch(handleError));
  // The menu closes on a tap outside it, Escape and Tab out; ↑/↓ move in it
  document.addEventListener("pointerdown", (e) => {
    if (!e.target.closest("#logs-menu, #logs-more")) toggleLogsMenu(false);
  });
  $("#logs-menu").addEventListener("keydown", (e) => {
    const items = $$("[role=menuitem]", e.currentTarget);
    const at = items.indexOf(document.activeElement);
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (e.key === "Escape") toggleLogsMenu(false);
    else if (e.key === "Tab") toggleLogsMenu(false);
    else if (step) items[(at + step + items.length) % items.length].focus();
    else if (e.key === "Home") items[0].focus();
    else if (e.key === "End") items[items.length - 1].focus();
    else return;
    if (e.key !== "Tab") e.preventDefault();
  });
  $("#toast").addEventListener("click", expandToast);
  $("#language").addEventListener("change", (e) => setLanguage(e.target.value).catch(handleError));
  $$(".levels button").forEach((b) => b.addEventListener("click", () => changeLevel(b).catch(handleError)));
  rovingKeys($(".tabs"), (b) => selectTab(b.dataset.tab, { keyboard: true }));
  rovingKeys($(".levels"), (b) => changeLevel(b).catch(handleError));

  // Buttons change size not only with the window: e.g. when the page gets
  // a scrollbar after the logs are loaded, so pills follow their containers.
  // Only the pill of a resized container jumps: the log bar appearing must
  // not cut the slide of the tab pill
  if ("ResizeObserver" in window) {
    const observer = new ResizeObserver((entries) => {
      for (const { target } of entries) placePill(target, activeButton(target), true);
    });
    observer.observe($(".tabs"));
    observer.observe($(".levels"));
  } else {
    window.addEventListener("resize", () => placeAllPills(true));
  }

  setInterval(tickUptime, 1000);
  boot();
}

init();
