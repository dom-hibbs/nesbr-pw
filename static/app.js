const state = {
  watches: new Map(), // id -> watch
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
  toast.style.background = isError ? "#dc2626" : "#16a34a";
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

// ---- watches ----

function watchCardHtml(w) {
  const statusLabel = w.status === "found" ? "FOUND!" : w.status === "paused" ? "Paused" : "Watching";
  const resultText = w.last_result || "Waiting for first check…";
  const foundClass = w.status === "found" ? "found" : "";

  const pauseResumeBtn = w.status === "paused"
    ? `<button class="small secondary" data-action="resume">Resume</button>`
    : w.status === "active"
      ? `<button class="small secondary" data-action="pause">Pause</button>`
      : "";

  const resetBtn = w.status === "found"
    ? `<button class="small primary" data-action="reset">Got it - resume watching</button>`
    : "";

  return `
    <div class="watch-card ${foundClass}" data-id="${w.id}">
      <div class="watch-main">
        <div class="watch-title">${escapeHtml(w.name)} <span class="badge ${w.status}">${statusLabel}</span></div>
        <div class="watch-sub">${escapeHtml(w.domain)} · wants ${w.desired_quantity} · every ${w.check_interval_seconds}s · <a href="${escapeAttr(w.url)}" target="_blank" rel="noopener">open page</a></div>
        <div class="watch-result">${escapeHtml(resultText)} <span class="muted">(${timeAgo(w.last_checked)})</span></div>
      </div>
      <div class="watch-actions">
        <div class="row">
          <button class="small secondary" data-action="check-now">Check now</button>
          ${pauseResumeBtn}
          ${resetBtn}
        </div>
        <div class="row">
          <button class="small secondary" data-action="delete">Delete</button>
        </div>
      </div>
    </div>
  `;
}

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}
function escapeAttr(str) { return escapeHtml(str); }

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
    if (action === "pause") await api(`/api/watches/${id}`, { method: "PUT", body: JSON.stringify({ status: "paused" }) });
    if (action === "resume") await api(`/api/watches/${id}`, { method: "PUT", body: JSON.stringify({ status: "active" }) });
    if (action === "reset") await api(`/api/watches/${id}/reset`, { method: "POST" });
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

// ---- add watch form ----

const advancedCheckbox = document.getElementById("f_advanced");
advancedCheckbox.addEventListener("change", () => {
  document.getElementById("advancedFields").hidden = !advancedCheckbox.checked;
});

function readForm() {
  const advanced = advancedCheckbox.checked;
  return {
    name: document.getElementById("f_name").value.trim(),
    url: document.getElementById("f_url").value.trim(),
    desired_quantity: Number(document.getElementById("f_qty").value) || 1,
    check_interval_seconds: Number(document.getElementById("f_interval").value),
    monitor_mode: document.getElementById("f_mode").value,
    detection_mode: advanced ? "selector" : "auto",
    selector: advanced ? document.getElementById("f_selector").value.trim() : null,
    selector_expect: advanced ? document.getElementById("f_expect").value : null,
  };
}

document.getElementById("watchForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const payload = readForm();
    await api("/api/watches", { method: "POST", body: JSON.stringify(payload) });
    e.target.reset();
    document.getElementById("advancedFields").hidden = true;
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
    resultEl.textContent = "Checking…";
    const result = await api("/api/test-check", {
      method: "POST",
      body: JSON.stringify({
        url: form.url,
        monitor_mode: form.monitor_mode,
        detection_mode: form.detection_mode,
        selector: form.selector,
        selector_expect: form.selector_expect,
      }),
    });
    resultEl.textContent = `${result.in_stock ? "✅ Looks IN STOCK" : "⬜ Looks out of stock"} - ${result.message}`;
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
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
