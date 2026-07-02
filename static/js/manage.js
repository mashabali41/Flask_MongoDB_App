let residentsCache = [];

function requireAdmin() {
  if (!getToken() || getAuthType() !== "admin") {
    location.href = "/static/manage/login.html";
    return false;
  }
  return true;
}

document.addEventListener("DOMContentLoaded", () => {
  if (!requireAdmin()) return;
  const user = getUser();
  document.getElementById("admin-name").textContent = user?.name || "";
  document.getElementById("logout-btn").onclick = () => {
    clearAuth();
    location.href = "/static/manage/login.html";
  };

  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.querySelectorAll(".modal-close").forEach((btn) => {
    btn.addEventListener("click", () => btn.closest(".modal-overlay").classList.add("hidden"));
  });

  document.getElementById("btn-add-resident").onclick = () => openResidentModal();
  document.getElementById("form-resident").onsubmit = saveResident;
  document.getElementById("resident-filter").oninput = renderResidents;

  document.getElementById("btn-generate-bill").onclick = () => openBillModal();
  loadResidents();
  document.getElementById("form-bill").onsubmit = generateBill;
  document.getElementById("btn-bulk-bill").onclick = () => document.getElementById("modal-bulk").classList.remove("hidden");
  document.getElementById("form-bulk").onsubmit = bulkBills;
  document.getElementById("btn-refresh-bills").onclick = loadBills;
  document.getElementById("bill-filter-status").onchange = loadBills;
  document.getElementById("bill-filter-house").onchange = loadBills;

  document.getElementById("btn-search-house").onclick = searchHouse;
  document.getElementById("search-house").addEventListener("keydown", (e) => {
    if (e.key === "Enter") searchHouse();
  });

  document.getElementById("btn-add-notice").onclick = () => document.getElementById("modal-notice").classList.remove("hidden");
  document.getElementById("form-notice").onsubmit = postNotice;
  document.getElementById("form-status").onsubmit = updateBillStatus;

  switchTab("overview");
});

function switchTab(tab) {
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
  document.getElementById(`tab-${tab}`).classList.remove("hidden");
  const titles = {
    overview: "Overview",
    residents: "Residents",
    bills: "Bills",
    search: "Search by House",
    announcements: "Notices",
    complaints: "Complaints",
  };
  document.getElementById("page-title").textContent = titles[tab] || tab;

  if (tab === "overview") loadStats();
  if (tab === "residents") loadResidents();
  if (tab === "bills") {
    loadResidents();
    loadBills();
  }
  if (tab === "announcements") loadAnnouncements();
  if (tab === "complaints") loadComplaints();
}

async function loadStats() {
  const el = document.getElementById("stats-cards");
  el.innerHTML = '<p class="loading">Loading…</p>';
  try {
    const s = await api("/api/admin/stats");
    el.innerHTML = `
      <div class="card"><p class="stat-label">Residents</p><p class="stat-value">${s.totalResidents}</p></div>
      <div class="card"><p class="stat-label">Collected</p><p class="stat-value">${formatCurrency(s.totalCollected)}</p></div>
      <div class="card"><p class="stat-label">Outstanding</p><p class="stat-value stat-warning">${formatCurrency(s.totalOutstanding)}</p></div>
      <div class="card"><p class="stat-label">Overdue Bills</p><p class="stat-value stat-danger">${s.overdueBills}</p></div>
      <div class="card"><p class="stat-label">Total Bills</p><p class="stat-value">${s.totalBills}</p></div>
      <div class="card"><p class="stat-label">Paid Bills</p><p class="stat-value">${s.paidBills}</p></div>`;
  } catch (err) {
    el.innerHTML = `<p class="loading">${escapeHtml(err.message)}</p>`;
    if (err.status === 401) clearAuth(), (location.href = "/static/manage/login.html");
  }
}

async function loadResidents() {
  try {
    const { residents } = await api("/api/admin/residents");
    residentsCache = residents || [];
    renderResidents();
    populateHouseSelects();
    return residentsCache;
  } catch (err) {
    const body = document.getElementById("residents-body");
    if (body) {
      body.innerHTML = `<tr><td colspan="7">${escapeHtml(err.message)}</td></tr>`;
    }
    if (err.status === 401) {
      clearAuth();
      location.href = "/static/manage/login.html";
    }
    return [];
  }
}

function renderResidents() {
  const filterEl = document.getElementById("resident-filter");
  const q = filterEl ? filterEl.value.toLowerCase() : "";
  let list = residentsCache;
  if (q) {
    list = list.filter(
      (r) =>
        (r.houseNumber || "").toLowerCase().includes(q) ||
        (r.name || "").toLowerCase().includes(q) ||
        (r.email || "").toLowerCase().includes(q)
    );
  }
  const body = document.getElementById("residents-body");
  if (!list.length) {
    body.innerHTML = '<tr><td colspan="7" class="loading">No residents. Add one to get started.</td></tr>';
    return;
  }
  body.innerHTML = list
    .map(
      (r) => `
    <tr>
      <td><strong>${escapeHtml(r.houseNumber)}</strong></td>
      <td>${escapeHtml(r.name)}</td>
      <td>${escapeHtml(r.email)}</td>
      <td>${escapeHtml(r.phone || "—")}</td>
      <td>${escapeHtml(r.block || "—")}</td>
      <td>${r.accountActive ? '<span class="badge badge-paid">Active</span>' : '<span class="badge badge-pending">Pending</span>'}</td>
      <td>
        <button type="button" class="btn btn-outline btn-sm" data-edit="${r.id}">Edit</button>
        <button type="button" class="btn btn-danger btn-sm" data-del="${r.id}">Delete</button>
      </td>
    </tr>`
    )
    .join("");

  body.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.onclick = () => {
      const r = residentsCache.find((x) => x.id === btn.dataset.edit);
      if (r) openResidentModal(r);
    };
  });
  body.querySelectorAll("[data-del]").forEach((btn) => {
    btn.onclick = () => {
      const r = residentsCache.find((x) => x.id === btn.dataset.del);
      deleteResident(btn.dataset.del, r?.houseNumber || "this house");
    };
  });
}

function openResidentModal(resident = null) {
  document.getElementById("modal-resident-title").textContent = resident ? "Edit Resident" : "Add Resident";
  document.getElementById("resident-id").value = resident?.id || "";
  document.getElementById("r-house").value = resident?.houseNumber || "";
  document.getElementById("r-house").disabled = !!resident;
  document.getElementById("r-name").value = resident?.name || "";
  document.getElementById("r-email").value = resident?.email || "";
  document.getElementById("r-email").disabled = !!resident;
  document.getElementById("r-phone").value = resident?.phone || "";
  document.getElementById("r-block").value = resident?.block || "";
  clearAlert(document.getElementById("modal-resident-alert"));
  document.getElementById("modal-resident").classList.remove("hidden");
}

async function saveResident(e) {
  e.preventDefault();
  const alert = document.getElementById("modal-resident-alert");
  const id = document.getElementById("resident-id").value;
  try {
    if (id) {
      await api(`/api/admin/residents/${id}`, {
        method: "PUT",
        body: JSON.stringify({
          name: document.getElementById("r-name").value.trim(),
          phone: document.getElementById("r-phone").value.trim(),
          block: document.getElementById("r-block").value.trim(),
        }),
      });
    } else {
      await api("/api/admin/residents", {
        method: "POST",
        body: JSON.stringify({
          houseNumber: document.getElementById("r-house").value.trim(),
          name: document.getElementById("r-name").value.trim(),
          email: document.getElementById("r-email").value.trim(),
          phone: document.getElementById("r-phone").value.trim(),
          block: document.getElementById("r-block").value.trim(),
        }),
      });
    }
    document.getElementById("modal-resident").classList.add("hidden");
    showToast("Resident saved");
    loadResidents();
  } catch (err) {
    showAlert(alert, err.message);
  }
}

async function deleteResident(id, house) {
  if (!confirm(`Remove resident at house ${house}? Unpaid bills will block deletion.`)) return;
  try {
    await api(`/api/admin/residents/${id}`, { method: "DELETE" });
    showToast("Resident removed");
    loadResidents();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

function getActiveResidents() {
  return residentsCache.filter((r) => r.status !== "removed" && r.houseNumber);
}

function populateHouseSelects() {
  const list = document.getElementById("house-list");
  const hint = document.getElementById("house-hint");
  const active = getActiveResidents();
  if (list) {
    list.innerHTML = active
      .map(
        (r) =>
          `<option value="${escapeHtml(r.houseNumber)}">${escapeHtml(r.name)}</option>`
      )
      .join("");
  }
  if (hint) {
    hint.textContent = active.length
      ? `${active.length} registered house(s) — pick from list or type house number.`
      : "No residents yet. Add a resident first, then generate a bill.";
  }
  const openBtn = document.getElementById("btn-generate-bill");
  if (openBtn) openBtn.disabled = false;
}

async function openBillModal() {
  clearAlert(document.getElementById("modal-bill-alert"));
  if (!getActiveResidents().length) {
    await loadResidents();
  } else {
    populateHouseSelects();
  }
  const active = getActiveResidents();
  if (!active.length) {
    showAlert(
      document.getElementById("page-alert"),
      "Add at least one resident (with a house number) before generating bills.",
      "info"
    );
    switchTab("residents");
    return;
  }
  populateHouseSelects();
  document.getElementById("modal-bill").classList.remove("hidden");
}

async function generateBill(e) {
  e.preventDefault();
  const alert = document.getElementById("modal-bill-alert");
  try {
    const houseNumber = document.getElementById("b-house").value.trim().toUpperCase();
    if (!houseNumber) {
      showAlert(alert, "Enter a house number.");
      return;
    }
    await api("/api/admin/bills", {
      method: "POST",
      body: JSON.stringify({
        houseNumber,
        utilityType: document.getElementById("b-utility").value,
        amount: parseFloat(document.getElementById("b-amount").value),
        unitsConsumed: parseInt(document.getElementById("b-units").value, 10) || 0,
        billingPeriod: document.getElementById("b-period").value.trim(),
        dueDate: document.getElementById("b-due").value,
        notes: document.getElementById("b-notes").value.trim(),
      }),
    });
    document.getElementById("modal-bill").classList.add("hidden");
    document.getElementById("form-bill").reset();
    showToast("Bill generated for house");
    loadBills();
  } catch (err) {
    showAlert(alert, err.message);
  }
}

async function bulkBills(e) {
  e.preventDefault();
  if (!confirm("Generate this bill for all active residents?")) return;
  try {
    const data = await api("/api/admin/bills/bulk", {
      method: "POST",
      body: JSON.stringify({
        utilityType: document.getElementById("bulk-utility").value,
        amount: parseFloat(document.getElementById("bulk-amount").value),
        billingPeriod: document.getElementById("bulk-period").value.trim(),
        dueDate: document.getElementById("bulk-due").value,
        block: document.getElementById("bulk-block").value.trim(),
      }),
    });
    document.getElementById("modal-bulk").classList.add("hidden");
    showToast(`Created ${data.created} bills`);
    loadBills();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

async function loadBills() {
  const status = document.getElementById("bill-filter-status").value;
  const house = document.getElementById("bill-filter-house").value.trim();
  let url = "/api/admin/bills?";
  if (status) url += `status=${status}&`;
  if (house) url += `house=${encodeURIComponent(house)}`;

  const body = document.getElementById("bills-body");
  body.innerHTML = '<tr><td colspan="8" class="loading">Loading…</td></tr>';
  try {
    const { bills } = await api(url);
    if (!bills.length) {
      body.innerHTML = '<tr><td colspan="8" class="loading">No bills found.</td></tr>';
      return;
    }
    body.innerHTML = bills
      .map(
        (b) => `
      <tr>
        <td><strong>${escapeHtml(b.houseNumber)}</strong></td>
        <td>${escapeHtml(b.residentName)}</td>
        <td class="${utilityClass(b.utilityType)}">${escapeHtml(b.utilityType)}</td>
        <td>${escapeHtml(b.billingPeriod)}</td>
        <td>${formatCurrency(b.amount)}</td>
        <td>${formatDate(b.dueDate)}</td>
        <td>${statusBadge(b.status)}</td>
        <td>
          <button type="button" class="btn btn-outline btn-sm" data-status="${b.id}">Status</button>
          <button type="button" class="btn btn-danger btn-sm" data-delbill="${b.id}">Del</button>
        </td>
      </tr>`
      )
      .join("");

    body.querySelectorAll("[data-status]").forEach((btn) => {
      btn.onclick = () => {
        document.getElementById("status-bill-id").value = btn.dataset.status;
        document.getElementById("modal-status").classList.remove("hidden");
      };
    });
    body.querySelectorAll("[data-delbill]").forEach((btn) => {
      btn.onclick = async () => {
        if (!confirm("Delete this bill?")) return;
        await api(`/api/admin/bills/${btn.dataset.delbill}`, { method: "DELETE" });
        showToast("Bill deleted");
        loadBills();
      };
    });
  } catch (err) {
    body.innerHTML = `<tr><td colspan="8">${escapeHtml(err.message)}</td></tr>`;
  }
}

async function updateBillStatus(e) {
  e.preventDefault();
  const id = document.getElementById("status-bill-id").value;
  try {
    await api(`/api/admin/bills/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({
        status: document.getElementById("status-select").value,
        paymentMethod: document.getElementById("status-method").value || undefined,
      }),
    });
    document.getElementById("modal-status").classList.add("hidden");
    showToast("Payment status updated");
    loadBills();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

async function searchHouse() {
  const house = document.getElementById("search-house").value.trim();
  const result = document.getElementById("search-result");
  if (!house) return;
  try {
    const data = await api(`/api/admin/residents/search?house=${encodeURIComponent(house)}`);
    const r = data.resident;
    document.getElementById("search-resident-card").innerHTML = `
      <h3>House ${escapeHtml(r.houseNumber)}</h3>
      <p><strong>${escapeHtml(r.name)}</strong> · ${escapeHtml(r.email)}</p>
      <p class="muted">Phone: ${escapeHtml(r.phone || "—")} · Block: ${escapeHtml(r.block || "—")}</p>
      <p>Portal: ${r.accountActive ? "Activated" : "Not activated yet"}</p>`;
    const bills = data.recentBills || [];
    document.getElementById("search-bills-body").innerHTML = bills.length
      ? bills.map((b) => `<tr><td class="${utilityClass(b.utilityType)}">${escapeHtml(b.utilityType)}</td><td>${escapeHtml(b.billingPeriod)}</td><td>${formatCurrency(b.amount)}</td><td>${statusBadge(b.status)}</td><td>${formatDate(b.dueDate)}</td></tr>`).join("")
      : '<tr><td colspan="5">No bills for this house.</td></tr>';
    result.classList.remove("hidden");
  } catch (err) {
    result.classList.add("hidden");
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

async function loadAnnouncements() {
  const el = document.getElementById("announcements-admin-list");
  try {
    const { announcements } = await api("/api/admin/announcements");
    el.innerHTML = announcements.length
      ? announcements.map((a) => `<div class="card card-stack"><h3>${escapeHtml(a.title)}</h3><p>${escapeHtml(a.body)}</p><time class="muted">${formatDate(a.createdAt)}</time></div>`).join("")
      : "<p class='muted'>No notices yet.</p>";
  } catch (err) {
    el.innerHTML = escapeHtml(err.message);
  }
}

async function postNotice(e) {
  e.preventDefault();
  try {
    await api("/api/admin/announcements", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("n-title").value.trim(),
        body: document.getElementById("n-body").value.trim(),
      }),
    });
    document.getElementById("modal-notice").classList.add("hidden");
    document.getElementById("form-notice").reset();
    showToast("Notice published");
    loadAnnouncements();
  } catch (err) {
    showAlert(document.getElementById("page-alert"), err.message);
  }
}

async function loadComplaints() {
  const body = document.getElementById("complaints-body");
  try {
    const { complaints } = await api("/api/admin/complaints");
    if (!complaints.length) {
      body.innerHTML = '<tr><td colspan="6" class="loading">No complaints.</td></tr>';
      return;
    }
    body.innerHTML = complaints
      .map(
        (c) => `
      <tr>
        <td>${escapeHtml(c.houseNumber)}</td>
        <td>${escapeHtml(c.title)}</td>
        <td>${escapeHtml(c.category)}</td>
        <td>${statusBadge(c.status)}</td>
        <td>${formatDate(c.createdAt)}</td>
        <td><select data-complaint="${c.id}" class="status-select">
          <option value="open" ${c.status==="open"?"selected":""}>Open</option>
          <option value="in-progress" ${c.status==="in-progress"?"selected":""}>In Progress</option>
          <option value="resolved" ${c.status==="resolved"?"selected":""}>Resolved</option>
          <option value="closed" ${c.status==="closed"?"selected":""}>Closed</option>
        </select></td>
      </tr>`
      )
      .join("");
    body.querySelectorAll("[data-complaint]").forEach((sel) => {
      sel.onchange = async () => {
        await api(`/api/admin/complaints/${sel.dataset.complaint}`, {
          method: "PATCH",
          body: JSON.stringify({ status: sel.value }),
        });
        showToast("Complaint updated");
      };
    });
  } catch (err) {
    body.innerHTML = `<tr><td colspan="6">${escapeHtml(err.message)}</td></tr>`;
  }
}
