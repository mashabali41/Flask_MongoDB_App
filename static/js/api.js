const API_BASE = window.location.origin;

function getToken() {
  return localStorage.getItem("auth_token");
}

function getAuthType() {
  return localStorage.getItem("auth_type");
}

function setAuth(token, user, type) {
  if (token) {
    localStorage.setItem("auth_token", token);
    localStorage.setItem("auth_user", JSON.stringify(user));
    localStorage.setItem("auth_type", type);
  } else {
    localStorage.removeItem("auth_token");
    localStorage.removeItem("auth_user");
    localStorage.removeItem("auth_type");
  }
}

function getUser() {
  const raw = localStorage.getItem("auth_user");
  return raw ? JSON.parse(raw) : null;
}

function clearAuth() {
  setAuth(null, null, null);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  let data = {};
  try {
    data = await res.json();
  } catch {
    /* empty */
  }
  if (!res.ok) {
    const err = new Error(data.error || res.statusText || "Request failed");
    err.status = res.status;
    throw err;
  }
  return data;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

function formatCurrency(amount) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(amount ?? 0);
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

function utilityClass(type) {
  return `utility-${type || "electricity"}`;
}

function statusBadge(status) {
  const map = {
    paid: "badge-paid",
    pending: "badge-pending",
    overdue: "badge-overdue",
    partial: "badge-partial",
  };
  return `<span class="badge ${map[status] || "badge-pending"}">${status}</span>`;
}

function showAlert(container, message, type = "error") {
  if (!container) return;
  const safeType = ["error", "success", "info"].includes(type) ? type : "error";
  container.innerHTML = `<div class="alert alert-${safeType}">${escapeHtml(message)}</div>`;
  container.classList.remove("hidden");
}

function clearAlert(container) {
  if (!container) return;
  container.innerHTML = "";
  container.classList.add("hidden");
}

function showToast(message, type = "success") {
  const el = document.createElement("div");
  el.className = `toast toast-${type}`;
  el.textContent = message;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}
