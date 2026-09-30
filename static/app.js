const state = {
  watches: new Map(), // id -> watch
  editingId: null,
};

// ---- helpers ----

async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${resp.status})`);
  }
  return resp.status === 204 ? null : resp.json();
}

function timeAgo(unixSeconds) {
  if (!unixSeconds) return "never";
  const diff = Date.now() / 1000 - unixSeconds;
  if (diff < 5) return "just now";
  if (diff < 60) return `${Math.floor(diff)}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  return `${Math.floor(diff / 3600)}h ago`;
}

function showToast(message, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.style.background = isError ? "#ff5a5f" : "#52c25a";
  toast.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { toast.hidden = true; }, 6000);
}

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const playTone = (delay) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.value = 0.15;
      osc.connect(gain).connect(ctx.destination);
      osc.start(ctx.currentTime + delay);
      osc.stop(ctx.currentTime + delay + 0.25);
    };
    playTone(0);
    playTone(0.35);
    playTone(0.7);
  } catch (e) { /* audio not available, ignore */ }
}

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
function escapeAttr(str) { return escapeHtml(str); }

// ---- attribute-row editor (shared by the add form and the edit modal) ----

function addAttrRow(container, attribute = "", value = "", matchType = "exact") {
  const row = document.createElement("div");
  row.className = "attr-row";
  row.innerHTML = `
    <input type="text" class="attr-name" placeholder="attribute (e.g. id, data-testid)" />
    <select class="attr-match-type">
      <option value="exact">is exactly</option>
      <option value="contains">contains</option>
    </select>
    <input type="text" class="attr-value" placeholder="value (e.g. buy-now-button)" />
    <button type="button" class="small secondary remove-attr" title="Remove">✕</button>
  `;
  row.querySelector(".attr-name").value = attribute;
  row.querySelector(".attr-value").value = value;
  row.querySelector(".attr-match-type").value = matchType;
  row.querySelector(".remove-attr").addEventListener("click", () => {
    if (container.children.length > 1) row.remove();
  });
  container.appendChild(row);
}

function readAttrRows(container) {
  return Array.from(container.querySelectorAll(".attr-row"))
    .map((row) => ({
      attribute: row.querySelector(".attr-name").value.trim(),
      value: row.querySelector(".attr-value").value.trim(),
      match_type: row.querySelector(".attr-match-type").value,
    }))
    .filter((a) => a.attribute && a.value);
}

function resetAttrRows(container, attributes) {
  container.innerHTML = "";
  if (attributes && attributes.length) {
    for (const a of attributes) addAttrRow(container, a.attribute, a.value, a.match_type || "exact");
  } else {
    addAttrRow(container);
  }
}

document.getElementById("f_addAttr").addEventListener("click", () => addAttrRow(document.getElementById("f_attrRows")));
document.getElementById("e_addAttr").addEventListener("click", () => addAttrRow(document.getElementById("e_attrRows")));
resetAttrRows(document.getElementById("f_attrRows"));

// ---- watches ----

function matcherSummary(w) {
  const tag = w.match_tag || "any tag";
  const attrs = (w.match_attributes || [])
    .map((a) => (a.match_type === "contains" ? `${a.attribute}*="${a.value}"` : `${a.attribute}="${a.value}"`))
    .join(" ");
  return `${tag}${attrs ? " " + attrs : ""} - ${w.match_expect}`;
}

function watchCardHtml(w) {
  const on = w.status !== "paused";
  const statusLabel = w.status === "found" ? "FOUND!" : on ? "Watching" : "Off";
  const resultText = w.last_result || "Waiting for first check…";
  const stateClass = w.status === "found" ? "found" : on ? "" : "off";

  // Turning a watch off keeps it (and its settings) but stops checking it;
  // turning it back on starts checking again right away.
  const toggle = `
    <label class="watch-toggle" title="${on ? "Turn off - stop checking without deleting" : "Turn on - start checking again"}">
      <input type="checkbox" data-action="toggle" ${on ? "checked" : ""}>
      <span class="switch" aria-hidden="true"></span>
      <span class="watch-toggle-label">${on ? "On" : "Off"}</span>
    </label>`;

  const resetBtn = w.status === "found"
    ? `<button class="small primary" data-action="reset">Got it - resume watching</button>`
    : "";

  return `
    <div class="watch-card ${stateClass}" data-id="${w.id}">
      <div class="watch-main">
        <div class="watch-title">${escapeHtml(w.name)} <span class="badge ${w.status}">${statusLabel}</span></div>
        <div class="watch-sub">${escapeHtml(w.domain)} · wants ${w.desired_quantity} · every ${w.check_interval_seconds}s · <a href="${escapeAttr(w.url)}" target="_blank" rel="noopener">open page</a></div>
        <div class="watch-sub">Matching: <code>${escapeHtml(matcherSummary(w))}</code></div>
        <div class="watch-result">${escapeHtml(resultText)} <span class="muted">(${timeAgo(w.last_checked)})</span></div>
      </div>
      <div class="watch-actions">
        ${toggle}
        <div class="row">
          <button class="small secondary" data-action="check-now">Check now</button>
          ${resetBtn}
        </div>
        <div class="row">
          <button class="small secondary" data-action="edit">Edit</button>
          <button class="small secondary" data-action="delete">Delete</button>
        </div>
      </div>
    </div>
  `;
}

function renderWatches() {
  const list = Array.from(state.watches.values()).sort((a, b) => b.created_at - a.created_at);
  document.getElementById("watchCount").textContent = list.length ? `(${list.length})` : "";
  document.getElementById("emptyState").hidden = list.length > 0;
  document.getElementById("watchList").innerHTML = list.map(watchCardHtml).join("");
}

async function loadWatches() {
  const list = await api("/api/watches");
  state.watches.clear();
  for (const w of list) state.watches.set(w.id, w);
  renderWatches();
}

document.getElementById("watchList").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const card = e.target.closest(".watch-card");
  const id = Number(card.dataset.id);
  const action = btn.dataset.action;
  try {
    if (action === "reset") await api(`/api/watches/${id}/reset`, { method: "POST" });
    if (action === "edit") { openEditModal(state.watches.get(id)); return; }
    if (action === "delete") {
      if (!confirm("Stop and delete this watch?")) return;
      await api(`/api/watches/${id}`, { method: "DELETE" });
      state.watches.delete(id);
      renderWatches();
      return;
    }
    if (action === "check-now") {
      btn.disabled = true;
      btn.textContent = "Checking…";
      await api(`/api/watches/${id}/check-now`, { method: "POST" });
    }
    await loadWatches();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("watchList").addEventListener("change", async (e) => {
  const input = e.target.closest("input[data-action='toggle']");
  if (!input) return;
  const id = Number(input.closest(".watch-card").dataset.id);
  input.disabled = true;
  try {
    await api(`/api/watches/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status: input.checked ? "active" : "paused" }),
    });
  } catch (err) {
    showToast(err.message, true);
  }
  await loadWatches();
});

// ---- add watch form ----

function readForm() {
  return {
    name: document.getElementById("f_name").value.trim(),
    url: document.getElementById("f_url").value.trim(),
    desired_quantity: Number(document.getElementById("f_qty").value) || 1,
    check_interval_seconds: Number(document.getElementById("f_interval").value),
    match_tag: document.getElementById("f_tag").value.trim() || null,
    match_attributes: readAttrRows(document.getElementById("f_attrRows")),
    match_expect: document.getElementById("f_expect").value,
  };
}

document.getElementById("watchForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const payload = readForm();
    if (!payload.match_attributes.length) { showToast("Add at least one attribute to match on.", true); return; }
    await api("/api/watches", { method: "POST", body: JSON.stringify(payload) });
    e.target.reset();
    resetAttrRows(document.getElementById("f_attrRows"));
    document.getElementById("testResult").textContent = "";
    await loadWatches();
    showToast("Now watching that page.");
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("testBtn").addEventListener("click", async () => {
  const resultEl = document.getElementById("testResult");
  try {
    const form = readForm();
    if (!form.url) { showToast("Enter a URL first.", true); return; }
    if (!form.match_attributes.length) { showToast("Add at least one attribute to match on.", true); return; }
    resultEl.textContent = "Checking…";
    const result = await api("/api/test-check", {
      method: "POST",
      body: JSON.stringify({
        url: form.url,
        match_tag: form.match_tag,
        match_attributes: form.match_attributes,
        match_expect: form.match_expect,
      }),
    });
    resultEl.textContent = `${result.in_stock ? "✅ Looks IN STOCK" : "⬜ Looks out of stock"} - ${result.message}`;
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
  }
});

// ---- edit modal ----

function openEditModal(w) {
  state.editingId = w.id;
  document.getElementById("e_name").value = w.name;
  document.getElementById("e_url").value = w.url;
  document.getElementById("e_qty").value = w.desired_quantity;
  document.getElementById("e_interval").value = String(w.check_interval_seconds);
  document.getElementById("e_tag").value = w.match_tag || "";
  document.getElementById("e_expect").value = w.match_expect;
  resetAttrRows(document.getElementById("e_attrRows"), w.match_attributes);
  document.getElementById("editTestResult").textContent = "";
  document.getElementById("editModal").hidden = false;
}

function closeEditModal() {
  state.editingId = null;
  document.getElementById("editModal").hidden = true;
}

function readEditForm() {
  return {
    name: document.getElementById("e_name").value.trim(),
    url: document.getElementById("e_url").value.trim(),
    desired_quantity: Number(document.getElementById("e_qty").value) || 1,
    check_interval_seconds: Number(document.getElementById("e_interval").value),
    match_tag: document.getElementById("e_tag").value.trim() || null,
    match_attributes: readAttrRows(document.getElementById("e_attrRows")),
    match_expect: document.getElementById("e_expect").value,
  };
}

document.getElementById("editCancelBtn").addEventListener("click", closeEditModal);

document.getElementById("editTestBtn").addEventListener("click", async () => {
  const resultEl = document.getElementById("editTestResult");
  try {
    const form = readEditForm();
    if (!form.match_attributes.length) { showToast("Add at least one attribute to match on.", true); return; }
    resultEl.textContent = "Checking…";
    const result = await api("/api/test-check", {
      method: "POST",
      body: JSON.stringify({
        url: form.url,
        match_tag: form.match_tag,
        match_attributes: form.match_attributes,
        match_expect: form.match_expect,
      }),
    });
    resultEl.textContent = `${result.in_stock ? "✅ Looks IN STOCK" : "⬜ Looks out of stock"} - ${result.message}`;
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
  }
});

document.getElementById("editForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (state.editingId == null) return;
  try {
    const payload = readEditForm();
    if (!payload.match_attributes.length) { showToast("Add at least one attribute to match on.", true); return; }
    await api(`/api/watches/${state.editingId}`, { method: "PUT", body: JSON.stringify(payload) });
    closeEditModal();
    await loadWatches();
    showToast("Watch updated.");
  } catch (err) {
    showToast(err.message, true);
  }
});

// ---- vendors ----

function vendorRowHtml(v) {
  const loggedIn = v.logged_in ? "Logged in" : "Not logged in";
  const windowOpen = v.headed_active;
  return `
    <div class="vendor-row" data-domain="${escapeAttr(v.domain)}">
      <span>${escapeHtml(v.domain)} - ${loggedIn}${windowOpen ? " (window open)" : ""}</span>
      <span class="row" style="margin:0">
        <button class="small secondary" data-action="login">${v.logged_in ? "Log in again" : "Log in"}</button>
        ${windowOpen ? `<button class="small primary" data-action="done">I'm done - close window</button>` : ""}
      </span>
    </div>
  `;
}

async function loadVendors() {
  const list = await api("/api/vendors");
  const el = document.getElementById("vendorList");
  el.innerHTML = list.length
    ? list.map(vendorRowHtml).join("")
    : `<p class="muted">Add a watch first, then its site will show up here.</p>`;
}

document.getElementById("vendorList").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-action]");
  if (!btn) return;
  const domain = e.target.closest(".vendor-row").dataset.domain;
  try {
    if (btn.dataset.action === "login") await api(`/api/vendors/${domain}/login`, { method: "POST" });
    if (btn.dataset.action === "done") await api(`/api/vendors/${domain}/login/done`, { method: "POST" });
    await loadVendors();
  } catch (err) {
    showToast(err.message, true);
  }
});

// ---- settings ----

async function loadSettings() {
  const settings = await api("/api/settings");
  document.getElementById("s_discord").value = settings.discord_webhook_url || "";
}

document.getElementById("saveSettingsBtn").addEventListener("click", async () => {
  try {
    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify({ discord_webhook_url: document.getElementById("s_discord").value.trim() }),
    });
    document.getElementById("settingsResult").textContent = "Saved.";
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("testNotifyBtn").addEventListener("click", async () => {
  try {
    const result = await api("/api/settings/test-notification", { method: "POST" });
    document.getElementById("settingsResult").textContent = result.errors.length
      ? `Some channels failed: ${result.errors.join("; ")}`
      : "Sent - check your desktop / Discord.";
  } catch (err) {
    showToast(err.message, true);
  }
});

// ---- websocket ----

function connectWs() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  const dot = document.getElementById("connDot");
  const label = document.getElementById("connLabel");

  ws.onopen = () => { dot.className = "dot ok"; label.textContent = "connected"; };
  ws.onclose = () => {
    dot.className = "dot down";
    label.textContent = "reconnecting…";
    setTimeout(connectWs, 2000);
  };
  ws.onerror = () => ws.close();

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    if (msg.type === "watch_update") {
      const prev = state.watches.get(msg.watch.id);
      state.watches.set(msg.watch.id, msg.watch);
      renderWatches();
      if (msg.watch.status === "found" && (!prev || prev.status !== "found")) {
        beep();
        showToast(`${msg.watch.name} is in stock! A browser window is opening.`);
        loadVendors();
      }
    }
    if (msg.type === "notification_errors") {
      showToast(`Notification issue: ${msg.errors.join("; ")}`, true);
    }
  };
}

// ---- init ----

loadWatches();
loadVendors();
loadSettings();
connectWs();
setInterval(() => { renderWatches(); }, 15000); // keep "time ago" labels fresh
