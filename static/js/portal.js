document.addEventListener("DOMContentLoaded", () => {
  if (!getToken() || getAuthType() !== "resident") {
    location.href = "/static/portal/login.html";
    return;
  }
  const user = getUser();
  document.getElementById("user-name").textContent = user.name;
  document.getElementById("house-label").textContent = `House ${user.houseNumber}`;
  document.getElementById("logout-btn").onclick = () => {
    clearAuth();
    location.href = "/static/portal/login.html";
  };

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("panel-bills").classList.toggle("hidden", btn.dataset.tab !== "bills");
      document.getElementById("panel-complaints").classList.toggle("hidden", btn.dataset.tab !== "complaints");
      if (btn.dataset.tab === "complaints") loadComplaints();
    };
  });

  document.getElementById("btn-new-complaint").onclick = () =>
    document.getElementById("modal-complaint").classList.remove("hidden");
  document.getElementById("close-complaint").onclick = () =>
    document.getElementById("modal-complaint").classList.add("hidden");
  document.getElementById("form-complaint").onsubmit = submitComplaint;

  loadBills();
});

async function loadBills() {
  const pendingEl = document.getElementById("pending-bills");
  const historyBody = document.getElementById("history-body");
  try {
    const { bills } = await api("/api/portal/bills");
    const pending = bills.filter((b) => ["pending", "overdue", "partial"].includes(b.status));
    const paid = bills.filter((b) => b.status === "paid");

    document.getElementById("stat-pending").textContent = formatCurrency(
      pending.reduce((s, b) => s + b.amount, 0)
    );
    document.getElementById("stat-paid").textContent = formatCurrency(
      paid.reduce((s, b) => s + b.amount, 0)
    );

    pendingEl.innerHTML = pending.length
      ? pending
          .map(
            (b) => `
        <div class="bill-card pending">
          <div>
            <strong class="${utilityClass(b.utilityType)}">${escapeHtml(b.utilityType)}</strong>
            · ${escapeHtml(b.billingPeriod)}
            <p class="muted" style="margin:0.25rem 0 0">Due ${formatDate(b.dueDate)} · House ${escapeHtml(b.houseNumber)}</p>
          </div>
          <div style="display:flex;align-items:center;gap:1rem">
            ${statusBadge(b.status)}
            <span class="bill-amount">${formatCurrency(b.amount)}</span>
            <button type="button" class="btn btn-primary btn-sm pay-btn" data-id="${b.id}">Pay Online</button>
          </div>
        </div>`
          )
          .join("")
      : '<p class="muted">No pending bills for your house.</p>';

    pendingEl.querySelectorAll(".pay-btn").forEach((btn) => {
      btn.onclick = () => payBill(btn.dataset.id);
    });

    historyBody.innerHTML = bills.length
      ? bills
          .map(
            (b) => `
        <tr>
          <td class="${utilityClass(b.utilityType)}">${escapeHtml(b.utilityType)}</td>
          <td>${escapeHtml(b.billingPeriod)}</td>
          <td>${formatCurrency(b.amount)}</td>
          <td>${statusBadge(b.status)}</td>
          <td>${formatDate(b.paidAt)}</td>
        </tr>`
          )
          .join("")
      : '<tr><td colspan="5" class="muted">No bills yet.</td></tr>';
  } catch (err) {
    if (err.status === 401) clearAuth(), (location.href = "/static/portal/login.html");
  }
}

async function payBill(id) {
  if (!confirm("Pay this bill online?")) return;
  try {
    await api(`/api/portal/bills/${id}/pay`, { method: "POST" });
    showToast("Payment recorded");
    loadBills();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

async function loadComplaints() {
  const el = document.getElementById("complaints-list");
  try {
    const { complaints } = await api("/api/portal/complaints");
    el.innerHTML = complaints.length
      ? complaints
          .map(
            (c) => `
        <div class="card card-stack">
          <strong>${escapeHtml(c.title)}</strong> · ${escapeHtml(c.category)}
          <p class="muted">${escapeHtml(c.description)}</p>
          ${statusBadge(c.status)} <time class="muted">${formatDate(c.createdAt)}</time>
        </div>`
          )
          .join("")
      : "<p class='muted'>No complaints submitted.</p>";
  } catch (err) {
    el.innerHTML = escapeHtml(err.message);
  }
}

async function submitComplaint(e) {
  e.preventDefault();
  try {
    await api("/api/portal/complaints", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("c-title").value.trim(),
        category: document.getElementById("c-category").value,
        description: document.getElementById("c-desc").value.trim(),
      }),
    });
    document.getElementById("modal-complaint").classList.add("hidden");
    document.getElementById("form-complaint").reset();
    showToast("Complaint submitted");
    loadComplaints();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}
