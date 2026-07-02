document.addEventListener("DOMContentLoaded", async () => {
  try {
    const societyRes = await api("/api/public/society");
    const annRes = await api("/api/public/announcements");
    const society = societyRes.society || {};
    const announcements = annRes.announcements || [];
      document.title = `${society.name} — Utilities`;
      document.querySelectorAll("[data-society-name]").forEach((el) => {
        el.textContent = society.name;
      });
    if (society.about) {
      const about = document.getElementById("society-about");
      if (about) about.textContent = society.about;
    }
    if (society.address) {
      const addr = document.getElementById("society-address");
      if (addr) addr.textContent = society.address;
    }
    if (society.contact_email) {
      const em = document.getElementById("society-email");
      if (em) {
        em.href = `mailto:${society.contact_email}`;
        em.textContent = society.contact_email;
      }
    }
    if (society.contact_phone) {
      const ph = document.getElementById("society-phone");
      if (ph) ph.textContent = society.contact_phone;
    }

    const list = document.getElementById("announcements-list");
    if (!list) return;
    const items = announcements || [];
    if (!items.length) {
      list.innerHTML = '<p class="muted">No announcements at this time.</p>';
      return;
    }
    list.innerHTML = items
      .map(
        (a) => `
      <article class="announcement-card">
        <h3>${escapeHtml(a.title)}</h3>
        <p>${escapeHtml(a.body)}</p>
        <time class="muted">${formatDate(a.createdAt)}</time>
      </article>`
      )
      .join("");
  } catch {
    const list = document.getElementById("announcements-list");
    if (list) list.innerHTML = '<p class="muted">Unable to load announcements.</p>';
  }
});
