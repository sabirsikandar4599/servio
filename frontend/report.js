// OWNER: Member 7 (Frontend: manager report)
// /api/report se hisaab lao: daily (ek din), weekly (pichle 7 din), monthly (pichle 30 din).
// Weekly/monthly mein har din ki sales ka chart, aur sab kuch CSV (Excel) mein download.

const AREA = "staff";
setupStaffPage(["manager", "admin"]);
loadBusiness().then(b => { document.getElementById("t-sales").textContent = b.labels.sales; });

const rs = n => "Rs " + Math.round(Number(n)).toLocaleString();
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

const day = document.getElementById("day");
const today = new Date();
day.value = new Date(today - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);

let period = "daily";
let last = null;            // aakhri report (CSV ke liye)
let timer = null;

function niceDate(iso, withYear) {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(withYear ? { year: "numeric" } : {}) });
}

// ---------- chart: har din ki sales (SVG, internet ki zaroorat nahi) ----------
function drawChart(days) {
  const W = 760, H = 220, padL = 8, padB = 26, padT = 18;
  const max = Math.max(1, ...days.map(d => d.total));
  const slot = (W - padL) / days.length;
  const bw = Math.max(4, Math.min(38, slot - 6));
  const every = days.length > 10 ? 5 : 1;                       // 30 din mein har 5wan din likho
  const bars = days.map((d, i) => {
    const h = d.total ? Math.max(3, (H - padB - padT) * d.total / max) : 0;
    const x = padL + i * slot + (slot - bw) / 2, y = H - padB - h;
    const label = (i % every === 0 || i === days.length - 1)
      ? `<text x="${x + bw / 2}" y="${H - 8}" text-anchor="middle" class="ax">${niceDate(d.date)}</text>` : "";
    const val = d.total && days.length <= 10 ? `<text x="${x + bw / 2}" y="${y - 5}" text-anchor="middle" class="val">${Math.round(d.total).toLocaleString()}</text>` : "";
    return `<g><title>${niceDate(d.date, true)}: ${rs(d.total)} (${d.orders} orders)</title>
      <rect x="${x}" y="${y}" width="${bw}" height="${h}" rx="4" class="bar-fill"></rect>${val}${label}
      <rect x="${padL + i * slot}" y="0" width="${slot}" height="${H}" fill="transparent"></rect></g>`;
  }).join("");
  document.getElementById("chart").innerHTML =
    `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Sales per day">
       <line x1="${padL}" x2="${W}" y1="${H - padB}" y2="${H - padB}" class="base"></line>${bars}</svg>`;
}

async function load() {
  const r = await (await api(AREA, `/api/report?day=${day.value}&period=${period}`)).json();
  last = r;
  document.getElementById("range").textContent = period === "daily"
    ? "" : `${niceDate(r.start, true)} to ${niceDate(r.end, true)}`;
  document.getElementById("f-orders").textContent = r.orders;
  document.getElementById("f-items").textContent = rs(r.items_revenue);
  document.getElementById("f-delivery").textContent = rs(r.delivery);
  document.getElementById("f-total").textContent = rs(r.grand_total);

  const card = document.getElementById("chart-card");
  card.hidden = period === "daily";
  if (period !== "daily") {
    document.getElementById("chart-title").textContent = period === "weekly" ? "Sales per day (last 7 days)" : "Sales per day (last 30 days)";
    drawChart(r.days);
  }

  const max = Math.max(1, ...r.items.map(i => i.revenue));
  const none = period === "daily" ? "No confirmed orders on this day yet." : "No confirmed orders in these days.";
  document.getElementById("rows").innerHTML = r.items.length
    ? r.items.map(i => `<tr><td>${escapeHtml(i.name)}</td><td class="num">${qtyText(i.qty, i.unit)}</td><td class="num">${rs(i.revenue)}</td>
        <td><div class="bar" style="width:${Math.round(i.revenue / max * 100)}%"></div></td></tr>`).join("")
    : `<tr><td colspan="4">${none}</td></tr>`;

  drawBusy(r);
  const rt = r.rating || {};
  document.getElementById("rating").innerHTML = rt.count
    ? `<span class="pill">⭐ ${rt.avg} / 5</span> <span class="muted">from ${rt.count} rating${rt.count > 1 ? "s" : ""}</span>`
    : `<span class="pill">No ratings yet</span>`;
  const types = Object.entries(r.by_type);
  document.getElementById("types").innerHTML = (types.length
    ? types.map(([t, n]) => `<span class="pill">${escapeHtml(t)}: ${n}</span>`).join("")
    : `<span class="pill">No orders yet</span>`) + `<span class="pill">cancelled: ${r.cancelled}</span>`;

  document.getElementById("low").innerHTML = r.low_stock.length
    ? r.low_stock.map(i => `<span class="pill warn">${escapeHtml(i.name)}: ${qtyText(i.quantity, i.unit)} left</span>`).join("")
    : `<span class="pill">All items have enough stock</span>`;
}

function restart() {
  clearInterval(timer);
  load();
  timer = setInterval(load, period === "daily" ? 10000 : 60000);   // weekly/monthly kam baar
}

document.querySelectorAll("[data-period]").forEach(btn => {
  btn.onclick = () => {
    period = btn.dataset.period;
    document.querySelectorAll("[data-period]").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    document.getElementById("day-label").textContent = period === "daily" ? "Date" : "Up to";
    restart();
  };
});
day.onchange = restart;

// ---------- Download CSV (Excel mein khulti hai) ----------
function cell(v) {
  const t = String(v ?? "");
  return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
}
document.getElementById("csv").onclick = () => {
  if (!last) return;
  const r = last, rows = [];
  rows.push([`${r.business} report (${period})`]);
  rows.push(["From", r.start], ["To", r.end], []);
  rows.push(["Orders", r.orders], ["Sales (Rs)", r.items_revenue], ["Delivery (Rs)", r.delivery],
            ["Total sales (Rs)", r.grand_total], ["Cancelled", r.cancelled], []);
  if (period !== "daily") {
    rows.push(["Date", "Orders", "Total (Rs)"]);
    r.days.forEach(d => rows.push([d.date, d.orders, d.total]));
    rows.push([]);
  }
  rows.push(["Item", "Quantity", "Unit", "Sales (Rs)"]);
  r.items.forEach(i => rows.push([i.name, i.qty, i.unit || "piece", i.revenue]));
  const text = rows.map(row => row.map(cell).join(",")).join("\r\n");
  const blob = new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" });   // ﻿: Excel Urdu/× theek dikhaye
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `servio-report-${period}-${r.end}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
};

restart();


// ---------- Busy hours: kis ghante / kis din sab se zyada orders (owner staff ka plan bana sake) ----------
function hourName(h) { return `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`; }
function drawBusy(r) {
  const hours = r.hours || [], days = r.weekdays || [];
  const maxH = Math.max(0, ...hours.map(h => h.orders));
  const busy = document.getElementById("busy-text");
  if (!maxH) {
    busy.textContent = "No orders in this period yet.";
    document.getElementById("hours").innerHTML = document.getElementById("weekdays").innerHTML = "";
    return;
  }
  const top = hours.reduce((a, b) => (b.orders > a.orders ? b : a));
  const topDay = days.reduce((a, b) => (b.orders > a.orders ? b : a), { orders: 0 });
  busy.innerHTML = `Busiest time: <b>${hourName(top.hour)} – ${hourName((top.hour + 1) % 24)}</b> (${top.orders} orders)`
    + (period !== "daily" && topDay.orders ? ` · Busiest day: <b>${topDay.day}</b>` : "");
  const shown = hours.filter(h => h.hour >= 8 || h.orders);        // raat ke khali ghante chhupao
  document.getElementById("hours").innerHTML = shown.map(h => `
    <div class="hbar" title="${hourName(h.hour)}: ${h.orders} orders">
      <span style="height:${Math.round(h.orders / maxH * 100)}%" class="${h.hour === top.hour ? "top" : ""}"></span>
      <small>${h.hour % 12 || 12}${h.hour < 12 ? "a" : "p"}</small></div>`).join("");
  document.getElementById("weekdays").innerHTML = days.map(d =>
    `<span class="pill${d.day === topDay.day && d.orders ? " top" : ""}">${d.day.slice(0, 3)}: ${d.orders}</span>`).join("");
}
