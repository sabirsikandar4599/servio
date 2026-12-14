// OWNER: Member 7 (Frontend: manager pages)
// Saare orders ki history (sirf admin). Date chuno, ya "Show all days".

const AREA = "staff";
setupStaffPage(["manager", "admin"]);

const rs = n => "Rs " + Number(n).toLocaleString();
function escapeHtml(s) { return String(s ?? "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

const STATUS = {
  new: "Waiting for staff", quoted: "Waiting for customer", confirmed: "Preparing",
  ready: "Ready", cancelled: "Cancelled",
};

const day = document.getElementById("day");
const today = new Date();
day.value = new Date(today - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);

let shown = []; // ADDED: CSV ke liye jo orders abhi table mein hain

async function load() {
  const url = day.value ? `/api/orders?day=${day.value}` : "/api/orders";
  const orders = await (await api(AREA, url)).json();
  shown = orders;
  document.getElementById("rows").innerHTML = orders.length
    ? orders.map(o => {
        const items = o.items.map(i => `${qtyText(i.quantity, i.unit)} ${escapeHtml(i.name)}`
          + (i.extras.length ? ` (${i.extras.map(e => escapeHtml(e.name)).join(", ")})` : "")).join("<br>");
        return `<tr><td>${o.no || o.id}</td><td>${escapeHtml(o.created_at.replace("T", " ").slice(0, 16))}</td>
          <td>${escapeHtml(o.customer_name || "–")}</td><td>${escapeHtml((o.business || "restaurant").replace("_", " "))}</td><td>${items}</td><td>${escapeHtml(o.order_type || "–")}</td>
          <td><span class="status ${o.status}">${STATUS[o.status] || o.status}</span></td>
          <td class="num">${rs(o.total)}</td></tr>`;
      }).join("")
    : `<tr><td colspan="8">No orders${day.value ? " on this day" : " yet"}.</td></tr>`;
}

// ---------- Download CSV (ADDED) ----------
// Jo orders table mein dikh rahe hain (ek din ya saare din) woh Excel mein khulne wali CSV file ban jate hain.
function csvCell(v) {
  const t = String(v ?? "");
  return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
}

function downloadCsv() {
  if (!shown.length) { alert("No orders to download."); return; }
  const head = ["Order", "Date", "Time", "Customer", "Items", "Type", "Status", "Total (Rs)"];
  const lines = shown.map(o => {
    const [date, time] = o.created_at.split("T");
    const items = o.items.map(i => `${qtyText(i.quantity, i.unit)} ${i.name}`
      + (i.extras.length ? ` (${i.extras.map(e => e.name).join(", ")})` : "")).join("; ");
    return [o.no || o.id, date, time.slice(0, 5), o.customer_name || "", items, o.order_type || "",
            STATUS[o.status] || o.status, o.total].map(csvCell).join(",");
  });
  const total = shown.reduce((sum, o) => sum + (o.status === "cancelled" ? 0 : Number(o.total)), 0);
  lines.push(["", "", "", "", "", "", "Total (not cancelled)", total].join(","));
  // \uFEFF = Excel ko batata hai ke file UTF-8 hai (× aur Urdu naam theek dikhein)
  const blob = new Blob(["\uFEFF" + [head.join(","), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `servio-orders-${day.value || "all-days"}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}
document.getElementById("csv").onclick = downloadCsv;
// ---------- End of CSV code ----------

day.onchange = load;
document.getElementById("all-days").onclick = () => { day.value = ""; load(); };
load();
setInterval(load, 10000);
