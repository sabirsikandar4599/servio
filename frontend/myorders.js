// OWNER: Member 5 (Frontend: customer pages)
// "My orders": customer apne is dukaan ke purane orders dekhe. Dobara mangwana ho to chat mein "Reorder last order".

const ROLE = "customer";
requireLogin(ROLE);
setupUserBar(ROLE);
showBusinessName();

const rs = n => "Rs " + Math.round(Number(n)).toLocaleString();
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
const STATUS = { new: "Waiting for a time", quoted: "Waiting for you to confirm", confirmed: "Being prepared",
                 ready: "Done", cancelled: "Cancelled" };

async function load() {
  const list = await (await api(ROLE, "/api/my/orders")).json();
  document.getElementById("list").innerHTML = list.length ? list.map(o => {
    const when = new Date(o.created_at).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    const items = o.items.map(i => `${qtyText(i.quantity, i.unit)} ${escapeHtml(i.name)}`).join(", ");
    return `<article class="past-order s-${o.status}">
      <header><strong>Order #${o.no || o.id}</strong><span class="pill">${STATUS[o.status] || o.status}</span></header>
      <p>${items}</p>
      <footer><span>${when}${o.order_type ? " · " + escapeHtml(o.order_type) : ""}${o.table_no ? " · Table " + o.table_no : ""}</span>
        <strong>${rs(o.total)}</strong></footer>
    </article>`;
  }).join("") : `<p class="muted">No orders yet. <a href="${go("/chat")}">Order now</a></p>`;
}
load();
setInterval(load, 15000);
