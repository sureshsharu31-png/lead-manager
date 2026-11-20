import { api, ApiError } from "./api.js";
import { validateLead, validateCredentials } from "./validate.js";

const $ = (id) => document.getElementById(id);

// ---------- state ----------
const state = {
  meta: { statuses: [], sources: [] },
  query: { q: "", status: "", sort: "created_at", order: "desc", page: 1 },
  data: { items: [], total: 0, page: 1, pages: 1 },
  stats: null,
  editingId: null,
  deleting: null,
  authMode: "login",
};
let listRequestId = 0; // ignore out-of-order responses

const COLUMNS = [
  { key: "name", label: "Name", sortable: true },
  { key: "contact", label: "Contact" },
  { key: "company", label: "Company", sortable: true },
  { key: "source", label: "Source", sortable: true },
  { key: "status", label: "Status", sortable: true },
  { key: "created_at", label: "Added", sortable: true },
  { key: "actions", label: "" },
];

// ---------- tiny DOM helper (builds nodes with textContent, so user data is never parsed as HTML) ----------
function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) el.append(c instanceof Node ? c : document.createTextNode(c ?? ""));
  return el;
}

function formatDate(sqliteUtc) {
  const d = new Date(sqliteUtc.replace(" ", "T") + "Z");
  return isNaN(d) ? "" : d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

// ---------- messages ----------
function showBanner(message) {
  $("banner").textContent = message;
  $("banner").hidden = !message;
}

function showFieldErrors(form, errors) {
  for (const el of form.querySelectorAll("[data-error-for]")) {
    const msg = errors[el.dataset.errorFor] || "";
    el.textContent = msg;
    const input = form.elements[el.dataset.errorFor];
    if (input) input.setAttribute("aria-invalid", msg ? "true" : "false");
  }
}

function focusFirstError(form, errors) {
  const first = Object.keys(errors).find((k) => form.elements[k]);
  if (first) form.elements[first].focus();
}

/** Run an API call; on 401 drop back to the login screen. Returns undefined on failure. */
async function guarded(fn, onError, redirectOn401 = true) {
  try {
    const result = await fn();
    showBanner("");
    return result;
  } catch (err) {
    if (!(err instanceof ApiError)) throw err;
    // Not for the login form itself, where 401 just means "wrong password".
    if (err.status === 401 && redirectOn401) { showAuth(); return; }
    if (onError) onError(err); else showBanner(err.message);
  }
}

// ---------- views ----------
function showAuth() {
  $("app-view").hidden = true;
  $("auth-view").hidden = false;
  setAuthMode("login");
  $("auth-form").reset();
}

function showApp(user) {
  $("auth-view").hidden = true;
  $("app-view").hidden = false;
  $("user-email").textContent = user.email;
  refresh();
}

// ---------- auth ----------
function setAuthMode(mode) {
  state.authMode = mode;
  const signup = mode === "signup";
  $("auth-subtitle").textContent = signup ? "Create an account to start tracking leads." : "Log in to manage your leads.";
  $("auth-submit").textContent = signup ? "Sign up" : "Log in";
  $("auth-switch-text").textContent = signup ? "Already have an account?" : "No account yet?";
  $("auth-switch").textContent = signup ? "Log in" : "Sign up";
  $("auth-form").elements.password.autocomplete = signup ? "new-password" : "current-password";
  $("auth-error").textContent = "";
  showFieldErrors($("auth-form"), {});
}

async function onAuthSubmit(e) {
  e.preventDefault();
  const form = $("auth-form");
  const values = { email: form.elements.email.value, password: form.elements.password.value };
  $("auth-error").textContent = "";

  // Strict password-length rules only matter when creating an account.
  const errors = state.authMode === "signup" ? validateCredentials(values) : {};
  if (state.authMode === "login") {
    if (!values.email.trim()) errors.email = "This field is required.";
    if (!values.password) errors.password = "This field is required.";
  }
  showFieldErrors(form, errors);
  if (Object.keys(errors).length) return focusFirstError(form, errors);

  $("auth-submit").disabled = true;
  const res = await guarded(
    () => api(`/api/auth/${state.authMode}`, { method: "POST", body: values }),
    (err) => {
      showFieldErrors(form, err.fields);
      $("auth-error").textContent = Object.keys(err.fields).length ? "" : err.message;
    },
    false,
  );
  $("auth-submit").disabled = false;
  if (res) { form.reset(); showApp(res.user); }
}

async function onLogout() {
  await guarded(() => api("/api/auth/logout", { method: "POST" }));
  showAuth();
}

// ---------- list / stats ----------
async function refresh() {
  await Promise.all([loadLeads(), loadStats()]);
}

async function loadStats() {
  const stats = await guarded(() => api("/api/leads/stats"));
  if (stats) { state.stats = stats; renderStats(); }
}

async function loadLeads() {
  const id = ++listRequestId;
  const { q, status, sort, order, page } = state.query;
  const params = new URLSearchParams({ sort, order, page, per_page: 10 });
  if (q) params.set("q", q);
  if (status) params.set("status", status);

  $("leads-body").classList.add("loading");
  const data = await guarded(() => api(`/api/leads?${params}`));
  if (id !== listRequestId) return; // a newer request superseded this one
  $("leads-body").classList.remove("loading");
  if (!data) return;
  state.data = data;
  state.query.page = data.page; // server clamps out-of-range pages (e.g. after deleting the last row)
  renderTable();
}

function renderStats() {
  const { total, by_status } = state.stats;
  const tiles = [{ label: "All leads", value: "", n: total },
    ...state.meta.statuses.map((s) => ({ label: s, value: s, n: by_status[s] ?? 0 }))];
  $("stats").replaceChildren(...tiles.map((t) =>
    h("button", {
      class: "card stat", type: "button", "aria-pressed": String(state.query.status === t.value),
      onclick: () => setStatusFilter(t.value),
    }, h("span", { class: "n" }, String(t.n)), h("span", { class: "label" }, t.label))));
}

function renderHead() {
  $("table-head").replaceChildren(...COLUMNS.map((c) => {
    if (!c.sortable) return h("th", { scope: "col" }, c.label);
    const active = state.query.sort === c.key;
    const arrow = active ? (state.query.order === "asc" ? "▲" : "▼") : "";
    return h("th", { scope: "col", "aria-sort": active ? (state.query.order === "asc" ? "ascending" : "descending") : "none" },
      h("button", { type: "button", onclick: () => setSort(c.key) }, c.label, arrow && h("span", { "aria-hidden": "true" }, arrow)));
  }));
}

function renderTable() {
  const { items, total, page, pages } = state.data;
  $("leads-body").replaceChildren(...items.map(renderRow));

  const filtering = state.query.q || state.query.status;
  $("empty").hidden = items.length > 0;
  $("empty").textContent = filtering ? "No leads match your search." : "No leads yet. Click “Add lead” to create your first one.";

  $("page-info").textContent = total ? `Page ${page} of ${pages} · ${total} lead${total === 1 ? "" : "s"}` : "";
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= pages;
  document.querySelector(".pager").hidden = total === 0;
}

function renderRow(lead) {
  return h("tr", {},
    h("td", {}, lead.name),
    h("td", {}, lead.email, lead.phone && h("span", { class: "sub" }, lead.phone)),
    h("td", {}, lead.company || "—"),
    h("td", {}, lead.source),
    h("td", {}, h("span", { class: `badge ${lead.status}` }, lead.status)),
    h("td", {}, formatDate(lead.created_at)),
    h("td", { class: "actions" },
      h("button", { class: "btn small", type: "button", onclick: () => openLeadDialog(lead) }, "Edit"),
      h("button", { class: "btn small", type: "button", onclick: () => openConfirm(lead) }, "Delete")));
}

// ---------- list controls ----------
function setStatusFilter(status) {
  state.query.status = status;
  state.query.page = 1;
  $("status-filter").value = status;
  renderStats();
  loadLeads();
}

function setSort(key) {
  const q = state.query;
  q.order = q.sort === key && q.order === "asc" ? "desc" : "asc";
  q.sort = key;
  q.page = 1;
  renderHead();
  loadLeads();
}

function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// ---------- add / edit dialog ----------
function fillSelect(select, options, placeholder) {
  select.replaceChildren(
    ...(placeholder ? [h("option", { value: "" }, placeholder)] : []),
    ...options.map((o) => h("option", { value: o }, o)));
}

function openLeadDialog(lead = null) {
  const form = $("lead-form");
  state.editingId = lead ? lead.id : null;
  $("lead-dialog-title").textContent = lead ? "Edit lead" : "Add lead";
  form.reset();
  for (const name of ["name", "email", "phone", "company", "source", "status"]) {
    form.elements[name].value = lead ? lead[name] : name === "status" ? "New" : "";
  }
  showFieldErrors(form, {});
  $("lead-error").textContent = "";
  $("lead-dialog").showModal();
  form.elements.name.focus();
}

async function onLeadSubmit(e) {
  e.preventDefault();
  const form = $("lead-form");
  const values = Object.fromEntries(["name", "email", "phone", "company", "source", "status"]
    .map((k) => [k, form.elements[k].value]));
  $("lead-error").textContent = "";

  const errors = validateLead(values, state.meta);
  showFieldErrors(form, errors);
  if (Object.keys(errors).length) return focusFirstError(form, errors);

  const editing = state.editingId !== null;
  $("lead-save").disabled = true;
  const saved = await guarded(
    () => api(editing ? `/api/leads/${state.editingId}` : "/api/leads",
      { method: editing ? "PUT" : "POST", body: values }),
    (err) => {
      showFieldErrors(form, err.fields);
      $("lead-error").textContent = err.message;
      focusFirstError(form, err.fields);
    },
  );
  $("lead-save").disabled = false;
  if (!saved) return;

  $("lead-dialog").close();
  if (!editing) state.query.page = 1; // new leads sort to the top by default
  refresh();
}

// ---------- delete confirmation ----------
function openConfirm(lead) {
  state.deleting = lead;
  $("confirm-text").textContent = `“${lead.name}” will be permanently removed. This can't be undone.`;
  $("confirm-error").textContent = "";
  $("confirm-dialog").showModal();
  $("confirm-cancel").focus();
}

async function onConfirmDelete(e) {
  e.preventDefault();
  $("confirm-delete").disabled = true;
  const ok = await guarded(
    async () => { await api(`/api/leads/${state.deleting.id}`, { method: "DELETE" }); return true; },
    (err) => {
      if (err.status === 404) { $("confirm-dialog").close(); refresh(); } // already gone
      else $("confirm-error").textContent = err.message;
    },
  );
  $("confirm-delete").disabled = false;
  if (ok) { $("confirm-dialog").close(); refresh(); }
}

// ---------- boot ----------
async function init() {
  $("auth-form").addEventListener("submit", onAuthSubmit);
  $("auth-switch").addEventListener("click", () => setAuthMode(state.authMode === "login" ? "signup" : "login"));
  $("logout").addEventListener("click", onLogout);
  $("add-lead").addEventListener("click", () => openLeadDialog());
  $("lead-form").addEventListener("submit", onLeadSubmit);
  $("lead-cancel").addEventListener("click", () => $("lead-dialog").close());
  $("confirm-form").addEventListener("submit", onConfirmDelete);
  $("confirm-cancel").addEventListener("click", () => $("confirm-dialog").close());
  $("search").addEventListener("input", debounce((e) => {
    state.query.q = e.target.value.trim();
    state.query.page = 1;
    loadLeads();
  }, 300));
  $("status-filter").addEventListener("change", (e) => setStatusFilter(e.target.value));
  $("prev").addEventListener("click", () => { state.query.page -= 1; loadLeads(); });
  $("next").addEventListener("click", () => { state.query.page += 1; loadLeads(); });

  const meta = await guarded(() => api("/api/meta"));
  if (!meta) {
    // Server unreachable on first load: show the auth screen under the error banner.
    $("auth-view").hidden = false;
    return;
  }
  state.meta = meta;
  fillSelect($("status-filter"), meta.statuses, "All statuses");
  fillSelect($("lead-form").elements.source, meta.sources, "Select source…");
  fillSelect($("lead-form").elements.status, meta.statuses);
  renderHead();

  // A 401 here just means "not logged in": guarded() shows the login screen.
  const me = await guarded(() => api("/api/auth/me"));
  if (me) showApp(me.user);
  else if ($("app-view").hidden) $("auth-view").hidden = false; // server unreachable: banner + login form
}

init();
