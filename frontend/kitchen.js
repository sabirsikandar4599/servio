// OWNER: Member 6 (Frontend: kitchen screen)
// Har 3 second naye orders lao. Chef time ka button dabaye to server customer ko bata deta hai.
// Kitchen, manager aur admin teeno yeh page dekh sakte hain.

const AREA = "staff";
setupStaffPage(["kitchen", "manager", "admin"]);

// ---------- Sound alert for new orders (ADDED) ----------
let soundOn = false;
let audioCtx = null;
let seenNewIds = null; // null = pehli baar load, tab beep nahi

function beep() {
  if (!soundOn || !audioCtx) return;
  [0, 0.25].forEach(delay => {
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.frequency.value = 880;
    gain.gain.value = 0.3;
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start(audioCtx.currentTime + delay);
    osc.stop(audioCtx.currentTime + delay + 0.18);
  });
}

// Sound on/off button (JS se ban jata hai, HTML nahi badalni)
const soundBtn = document.createElement("button");
soundBtn.textContent = "🔕 Enable sound";
soundBtn.style.cssText = "position:fixed;bottom:16px;right:16px;z-index:999;padding:10px 14px;cursor:pointer;";
document.body.appendChild(soundBtn);
soundBtn.addEventListener("click", () => {
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  soundOn = !soundOn;
  soundBtn.textContent = soundOn ? "🔔 Sound ON" : "🔕 Enable sound";
  if (soundOn) beep(); // test beep
});

function checkForNewOrders(orders) {
  const ids = new Set(orders.filter(o => o.status === "new").map(o => o.id));
  if (seenNewIds !== null && [...ids].some(id => !seenNewIds.has(id))) beep();
  seenNewIds = ids;
}
// ---------- End of added sound code ----------

// ---------- Print-friendly ticket (ADDED) ----------
let lastOrders = [];

// Sirf print ke waqt dikhne wala area; screen par chhupa rehta hai
const printStyle = document.createElement("style");
printStyle.textContent = `
  #printArea { display: none; }
  @media print {
    body > *:not(#printArea) { display: none !important; }
    #printArea { display: block !important; font-family: monospace; font-size: 14px; width: 280px; padding: 8px; color: #000; background: #fff; }
    #printArea h2 { margin: 0 0 4px; font-size: 20px; }
    #printArea ul { list-style: none; padding: 0; margin: 8px 0; }
    #printArea li { margin-bottom: 6px; }
    #printArea small { display: block; margin-left: 20px; }
    #printArea hr { border: 0; border-top: 1px dashed #000; margin: 8px 0; }
  }`;
document.head.appendChild(printStyle);
const printArea = document.createElement("div");
printArea.id = "printArea";
document.body.appendChild(printArea);

function printTicket(id) {
  const o = lastOrders.find(x => x.id === id);
  if (!o) return;
  const items = o.items.map(i => {
    const extras = i.extras.length ? `<small>+ ${i.extras.map(e => escapeHtml(e.name)).join(", ")}</small>` : "";
    return `<li><strong>${qtyText(i.quantity, i.unit)}</strong> ${escapeHtml(i.name)}${extras}</li>`;
  }).join("");
  const details = [
    o.order_type ? escapeHtml(o.order_type) : "",
    o.order_type === "dine-in" && o.people ? `${o.people} people` : "",
    o.address ? escapeHtml(o.address) : "",
    o.address && o.customer_phone ? `Phone: ${escapeHtml(o.customer_phone)}` : "",
    o.eta_minutes ? `${o.eta_minutes} min` : "",
  ].filter(Boolean).join(" · ");
  printArea.innerHTML = `
    <h2>Order #${o.no || o.id}</h2>
    <div>${new Date(o.created_at).toLocaleString()}</div>
    ${o.customer_name ? `<div>${escapeHtml(customerLabel(o))}</div>` : ""}
    <hr>
    <ul>${items}</ul>
    <hr>
    ${details ? `<div>${details}</div>` : ""}
    <div><strong>Total: Rs ${o.total}</strong></div>`;
  window.print();
}
// ---------- End of print code ----------

const EMPTY = {
  new: "No new orders.",
  quoted: "No orders waiting for the customer.",
  confirmed: "Nothing to prepare right now.",
};
let ETA = [10, 15, 20, 30];
loadBusiness().then(b => {
  ETA = b.eta_options || ETA;
  document.getElementById("t-preparing").textContent = b.labels.preparing;
  document.title = `${b.labels.staff_screen} | Servio`;
  load();
});

function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function minutesAgo(iso) {
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  return m < 1 ? "just now" : `${m} min ago`;
}

// ADDED: naam + phone ke last 4 digits, e.g. "Ali (…4567)". Phone na ho to sirf naam.
function customerLabel(o) {
  const last4 = String(o.customer_phone ?? "").replace(/\D/g, "").slice(-4);
  return last4 ? `${o.customer_name} (…${last4})` : o.customer_name;
}

// Customer ki history: naya hai ya purana, aur pichli dafa kitne star diye (khayal rakhna)
function ordinal(n) { return n + (["th", "st", "nd", "rd"][(n % 100 - 20) % 10] || ["th", "st", "nd", "rd"][n % 100] || "th"); }
function historyBadge(o) {
  const h = o.history;
  if (!h) return "";
  let out = h.past_orders ? `<span class="pill hist">🔁 ${ordinal(h.past_orders + 1)} order</span>`
                          : `<span class="pill hist new-c">🆕 New customer</span>`;
  if (h.last_rating) out += ` <span class="pill hist${h.last_rating <= 2 ? " bad" : ""}">last time ${"⭐".repeat(h.last_rating)}</span>`;
  return out;
}

// Payment: 💵 cash / 📱 JazzCash-Easypaisa + TID, aur paid hua ya nahi
function payBadge(o) {
  if (!o.payment_method) return "";
  const what = o.payment_method === "wallet"
    ? `📱 JazzCash/Easypaisa${o.payment_ref ? ` · TID <b>${escapeHtml(o.payment_ref)}</b>` : ""}`
    : (o.order_type === "delivery" ? "💵 Cash on delivery" : "💵 Cash at counter");
  const st = o.payment_status === "paid" ? `<span class="pill ok">paid</span>`
    : o.payment_method === "wallet" ? `<span class="pill warn">check payment</span>` : `<span class="pill">collect Rs ${o.total}</span>`;
  return `<br>${what} ${st}`;
}

function ticket(o) {
  const items = o.items.map(i => {
    const extras = i.extras.length ? `<small>${i.extras.map(e => escapeHtml(e.name)).join(", ")}</small>` : "";
    return `<li><span>${qtyText(i.quantity, i.unit)}</span>${escapeHtml(i.name)}${extras}</li>`;
  }).join("");

  let meta = "", actions = "";
  if (o.status === "new") {
    actions = ETA.map(m => `<button data-eta="${m}" data-id="${o.id}">${m} min</button>`).join("");
  } else if (o.status === "quoted") {
    meta = `Time given: ${o.eta_minutes} min. Waiting for the customer to confirm.`;
  } else {
    const label = ((BUSINESS && BUSINESS.order_types) || []).find(t => t.id === o.order_type)?.label;
    const type = o.order_type ? escapeHtml(label || o.order_type) : "type not chosen yet"; // "Pickup from shop" etc.
    const extra = o.order_type === "dine-in" && o.people
      ? ` · ${o.people} people${o.table_no ? ` · <b>Table ${o.table_no}</b>` : ""}`
      : o.address ? ` · ${escapeHtml(o.address)}${o.customer_phone ? ` · 📞 <a href="tel:${escapeHtml(o.customer_phone)}">${escapeHtml(o.customer_phone)}</a>` : ""}${o.map_link ? ` · <a href="${escapeHtml(o.map_link)}" target="_blank" rel="noopener">📍 Map</a>` : ""}` : "";
    meta = `${type}${extra} · ${o.eta_minutes} min${payBadge(o)}`;
    actions = `<button class="primary" data-ready="${o.id}">Ready</button>`
      + `<button data-delay="${o.id}">Delay +10 min</button>`; // ADDED: sirf cooking orders par
    if (o.payment_method && o.payment_status !== "paid") actions += `<button data-paid="${o.id}">💰 Mark paid</button>`;
  }
  const flag = urgency(o);
  return `<article class="ticket ${flag.cls}">
    <header><strong>#${o.no || o.id}</strong>${flag.badge}<time>${minutesAgo(o.created_at)}</time></header>
    ${o.customer_name ? `<div class="customer">${escapeHtml(customerLabel(o))} ${historyBadge(o)}</div>` : ""}
    <ul>${items}</ul>
    ${meta ? `<div class="meta">${meta}</div>` : ""}
    <div class="actions">${actions}<button data-print="${o.id}">🖨 Print</button></div>
  </article>`;
}

// Low-stock alert (Role 4): jo items khatam hone wale hain, upar laal patti mein
async function loadLowStock() {
  const bar = document.getElementById("low-stock");
  if (!bar) return;
  try {
    const low = await (await api(AREA, "/api/stock/low")).json();
    bar.hidden = !low.length;
    bar.innerHTML = low.length ? "<strong>Low stock:</strong> " + low.map(i =>
      `<span class="pill warn">${escapeHtml(i.name)}: ${i.quantity > 0 ? qtyText(i.quantity, i.unit).replace("×", "") + " left" : "sold out"}</span>`).join("") : "";
  } catch (e) { /* ignore */ }
}

// ---------- Rush time (reminders.py ke saath) ----------
// Naya order 3 min se zyada ruka -> laal, 10 min -> upar laal patti + har minute awaaz.
// Ban raha order apne ready time se aage nikal gaya -> "Late".
const BUSY_MIN = 3, WAIT_MIN = 10;
const mins = iso => (Date.now() - new Date(iso)) / 60000;
function urgency(o) {
  if (o.status === "new" && mins(o.created_at) >= BUSY_MIN)
    return { cls: "overdue", badge: `<span class="pill late">⏰ waiting ${Math.floor(mins(o.created_at))} min</span>` };
  if (o.status === "confirmed" && o.eta_minutes && mins(o.confirmed_at || o.created_at) > o.eta_minutes)
    return { cls: "late-order", badge: `<span class="pill late">Late</span>` };
  return { cls: "", badge: "" };
}
let lastNag = 0;
function rushBar(orders) {
  let bar = document.getElementById("rush-bar");
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "rush-bar"; bar.className = "rush-bar"; bar.setAttribute("role", "alert");
    document.querySelector(".kitchen").before(bar);
  }
  const stuck = orders.filter(o => o.status === "new" && mins(o.created_at) >= WAIT_MIN);
  bar.hidden = !stuck.length;
  bar.textContent = stuck.length
    ? `⚠ ${stuck.length} order${stuck.length > 1 ? "s have" : " has"} been waiting ${WAIT_MIN}+ minutes for a reply: `
      + stuck.map(o => "#" + (o.no || o.id)).join(", ") : "";
  if (orders.some(o => o.status === "new" && mins(o.created_at) >= BUSY_MIN) && Date.now() - lastNag > 60000) {
    lastNag = Date.now();
    beep();                                       // ruke hue order ki yaad: har minute ek awaaz
  }
}

async function load() {
  loadLowStock();
  const orders = await (await api(AREA, "/api/kitchen/orders")).json();
  lastOrders = orders; // ADDED: print ke liye
  checkForNewOrders(orders); // ADDED: naye order par beep
  rushBar(orders);
  ["new", "quoted", "confirmed"].forEach(status => {
    const list = orders.filter(o => o.status === status);
    document.getElementById("c-" + status).textContent = list.length;
    document.getElementById(status).innerHTML = list.length
      ? list.map(ticket).join("")
      : `<div class="empty">${EMPTY[status]}</div>`;
  });
}

// ADDED: Delay +10 min. API Role 2 banayega: POST /api/kitchen/orders/{id}/delay  body: { minutes: 10 }
// Agar API ka naam alag ho to sirf yeh URL badlein.
async function delayOrder(id) {
  const o = lastOrders.find(x => x.id === id);
  if (!confirm(`Order #${o ? o.no || o.id : id}: tell the customer it will be 10 minutes late?`)) return;
  try {
    const r = await api(AREA, `/api/kitchen/orders/${id}/delay`, { method: "POST", body: JSON.stringify({ minutes: 10 }) });
    if (r && r.ok === false) alert("Delay nahi ho saka (API abhi ready nahi ya error aaya).");
  } catch (err) {
    alert("Delay nahi ho saka (API abhi ready nahi ya error aaya).");
  }
  load();
}

async function post(url, body) {
  await api(AREA, url, { method: "POST", body: body ? JSON.stringify(body) : null });
  load();
}

document.querySelector(".kitchen").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.eta) post(`/api/kitchen/orders/${b.dataset.id}/eta`, { minutes: Number(b.dataset.eta) });
  if (b.dataset.print) printTicket(Number(b.dataset.print)); // ADDED
  if (b.dataset.delay) delayOrder(Number(b.dataset.delay)); // ADDED
  if (b.dataset.ready) post(`/api/kitchen/orders/${b.dataset.ready}/ready`);
  if (b.dataset.paid) post(`/api/orders/${b.dataset.paid}/paid`);
});

load();
setInterval(load, 3000);
