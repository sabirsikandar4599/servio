// OWNER: Member 7 (Frontend: manager pages)
// Saare customers: kitne orders kiye, kitna kharch kiya, aakhri order kab tha.

const AREA = "staff";
setupStaffPage(["manager", "admin"]);

const rs = n => "Rs " + Number(n).toLocaleString();
function escapeHtml(s) { return String(s ?? "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }
function when(iso) { return iso ? iso.replace("T", " ").slice(0, 16) : "–"; }

let customers = [];

function render() {
  const q = document.getElementById("search").value.trim().toLowerCase();
  const list = customers.filter(c => !q || c.name.toLowerCase().includes(q) || c.phone.includes(q) || c.email.includes(q));
  document.getElementById("rows").innerHTML = list.length
    ? list.map(c => `<tr><td>${escapeHtml(c.name)}${c.google ? ' <span class="tag">Google</span>' : ""}</td>
        <td>${escapeHtml(c.phone || "–")}</td><td>${escapeHtml(c.email || "–")}</td>
        <td class="num">${c.orders}</td><td class="num">${rs(c.spent)}</td>
        <td>${when(c.last_order)}</td><td>${when(c.created_at).slice(0, 10)}</td></tr>`).join("")
    : `<tr><td colspan="7">${customers.length ? "No customer matches your search." : "No customers have signed up yet."}</td></tr>`;
}

async function load() {
  customers = await (await api(AREA, "/api/customers")).json();
  document.getElementById("f-count").textContent = customers.length;
  document.getElementById("f-active").textContent = customers.filter(c => c.orders > 0).length;
  document.getElementById("f-spent").textContent = rs(customers.reduce((sum, c) => sum + c.spent, 0));
  render();
}

document.getElementById("search").oninput = render;
load();
setInterval(load, 15000);
