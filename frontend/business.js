// OWNER: Member 7 (Frontend: manager pages)
// Servio admin: saari dukaanein aur un ke links. Har dukaan ki file: data/businesses/shop_<naam>.json
// Nayi dukaan owner /setup page se khud banata hai.

const AREA = "staff";
setupStaffPage(["admin"]);

function escapeHtml(s) { return String(s ?? "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

async function load() {
  const data = await (await api(AREA, "/api/businesses")).json();
  if (!data.businesses.length) {
    document.getElementById("grid").innerHTML = '<p class="muted">No shops yet. Owners create shops from the <a href="/setup">setup page</a>.</p>';
    return;
  }
  document.getElementById("grid").innerHTML = data.businesses.map(b => {
    const active = false;
    return `<article class="biz-card${active ? " active" : ""}">
      <header><strong>${escapeHtml(b.title)}</strong>${active ? '<span class="tag">In use</span>' : ""}</header>
      <div class="biz-shop">${escapeHtml(b.name)}</div>
      <p>${escapeHtml(b.description)}</p>
      <dl>
        <div><dt>Items</dt><dd>${b.items}</dd></div>
        <div><dt>Units</dt><dd>${b.units.map(escapeHtml).join(", ")}</dd></div>
        <div><dt>Staff screen</dt><dd>${escapeHtml(b.staff_screen)}</dd></div>
        <div><dt>Order types</dt><dd>${b.order_types.map(escapeHtml).join(", ")}</dd></div>
      </dl>
      <a class="link-btn" href="${escapeHtml(b.link)}" target="_blank">Open this shop ↗</a>
    </article>`;
  }).join("");
}

load();
