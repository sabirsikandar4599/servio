// OWNER: Member 6 (Frontend: staff screens)
// Delivery boy (rider): ready orders "Pick up" karta hai, phir ghar pohanch kar "Delivered".
// Har order pe customer ka phone (tap karo -> call) aur Google Maps ka button.
// Owner / manager bhi yeh page dekh sakte hain (sab riders ke orders).

const AREA = "staff";
setupStaffPage(["rider", "manager", "admin"]);
showBusinessName();

const $ = id => document.getElementById(id);
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
const rs = n => "Rs " + Math.round(Number(n)).toLocaleString();
const time = iso => iso ? new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";

let ME = null;
let seenReady = new Set();
let first = true;
const ding = () => { try { const a = new AudioContext(), o = a.createOscillator(); o.connect(a.destination); o.frequency.value = 880; o.start(); o.stop(a.currentTime + 0.25); } catch (e) {} };

function card(o, kind) {
  const items = o.items.map(i => `${qtyText(i.quantity, i.unit)} ${escapeHtml(i.name)}`).join(", ");
  const phone = o.customer_phone
    ? `<a class="rider-btn call" href="tel:${escapeHtml(o.customer_phone)}">📞 ${escapeHtml(o.customer_phone)}</a>` : "";
  const map = o.map_link
    ? `<a class="rider-btn map" href="${escapeHtml(o.map_link)}" target="_blank" rel="noopener">📍 Google Maps</a>` : "";
  let action = "";
  if (kind === "ready") action = `<button class="rider-btn primary" data-pick="${o.id}">Pick up</button>`;
  if (kind === "mine") action = `<button class="rider-btn primary" data-done="${o.id}">✅ Delivered</button>`;
  const who = o.rider_name && kind !== "ready" ? `<div class="muted">Rider: ${escapeHtml(o.rider_name)}${o.picked_at ? ` · picked ${time(o.picked_at)}` : ""}</div>` : "";
  const when = kind === "done" ? `<div class="muted">Delivered ${time(o.delivered_at)}</div>` : "";
  return `<article class="rider-card ${kind}">
    <header><strong>#${o.no}</strong> <span>${escapeHtml(o.customer_name || "")}</span><b>${o.payment_status === "paid" ? `${rs(o.total)} paid ✓` : o.payment_method === "wallet" ? `${rs(o.total)} online (check)` : `collect ${rs(o.total)} cash`}</b></header>
    <div class="addr">${escapeHtml(o.address || "")}</div>
    <div class="muted">${items}</div>
    ${who}${when}
    ${kind === "done" ? "" : `<div class="rider-actions">${phone}${map}${action}</div>`}
  </article>`;
}

function fill(id, list, kind, empty) {
  $(id).innerHTML = list.length ? list.map(o => card(o, kind)).join("") : `<p class="muted">${empty}</p>`;
  $("c-" + id).textContent = list.length;
}

async function load() {
  try {
    const r = await api(AREA, "/api/rider/orders");
    const data = await r.json();
    if (!r.ok) { $("err").textContent = data.detail || "Could not load orders."; return; }
    $("err").textContent = "";
    ME = data.me;
    const role = getRole(AREA);
    const ready = data.orders.filter(o => o.status === "ready" && !o.rider_id);
    const mine = data.orders.filter(o => o.rider_id && (role !== "rider" || o.rider_id === ME));
    const cooking = data.orders.filter(o => o.status === "confirmed");
    if (!first && ready.some(o => !seenReady.has(o.id))) ding();       // naya ready order -> awaaz
    seenReady = new Set(ready.map(o => o.id));
    first = false;
    fill("mine", mine, "mine", "No order picked up.");
    fill("ready", ready, "ready", "Nothing ready right now.");
    fill("cooking", cooking, "cooking", "Nothing being prepared.");
    fill("done", data.delivered, "done", "No deliveries yet today.");
  } catch (e) {
    $("err").textContent = "Cannot reach the server.";
  }
}

document.addEventListener("click", async e => {
  const pick = e.target.closest("[data-pick]"), done = e.target.closest("[data-done]");
  if (!pick && !done) return;
  const id = (pick || done).dataset.pick || (pick || done).dataset.done;
  const url = pick ? `/api/rider/orders/${id}/pickup` : `/api/rider/orders/${id}/delivered`;
  (pick || done).disabled = true;
  const r = await api(AREA, url, { method: "POST" });
  if (!r.ok) $("err").textContent = (await r.json()).detail || "Something went wrong.";
  load();
});

load();
setInterval(load, 5000);
