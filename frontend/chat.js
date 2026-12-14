// OWNER: Member 5 (Frontend: customer chat)
// Chat page ka saara JavaScript. Server se baat /api/chat, /api/messages aur /api/my/orders ke zariye (API.md dekho).
// Sirf login customer yeh page use kar sakta hai.
//
// Naya design: dukaan ka header, order status bar (Sent -> Time given -> Preparing -> Ready),
// item buttons "menu cards" ki shakal mein, typing dots, time, quick buttons aur voice language (اردو / EN).

const ROLE = "customer";
requireLogin(ROLE);
setupUserBar(ROLE);

let lastId = 0;
const log = document.getElementById("log");
const input = document.getElementById("input");

// Yeh buttons "main" kaam hain: bhare hue rang mein. Cancel / clear: laal border.
const PRIMARY = new Set(["confirm", "place", "type", "new", "people", "area", "pay"]);
const DANGER = new Set(["cancel", "clear"]);

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function format(t) { return escapeHtml(t).replace(/\*(.+?)\*/g, "<b>$1</b>"); }
function scrollDown() { log.scrollTo({ top: log.scrollHeight, behavior: "smooth" }); }
function clock() { return new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); }

// ---------- dukaan ka naam aur avatar ----------
showBusinessName().then(b => {
  const letter = (b.name || "S").trim().charAt(0).toUpperCase();
  document.getElementById("shop-avatar").textContent = letter;
  document.getElementById("welcome-avatar").textContent = letter;
  const catalog = (b.labels && b.labels.catalog) || "menu";
  document.getElementById("q-menu").textContent = catalog.charAt(0).toUpperCase() + catalog.slice(1);
  if (b.phone) {                                   // owner ne Settings mein phone diya -> header mein 📞 Call
    const call = document.getElementById("call-shop");
    call.href = `tel:${b.phone}`;
    call.hidden = false;
    call.onclick = e => { e.preventDefault(); callShop(b.phone, b.whatsapp, b.name); };
  }
  if (b.whatsapp) {                                // mobile number -> 💬 WhatsApp (laptop pe WhatsApp Desktop / Web)
    const wa = document.getElementById("wa-shop");
    wa.href = whatsappLink(b.whatsapp, `Assalam o alaikum ${b.name}, `);
    wa.hidden = false;
  }
});

// Welcome card ki misaal isi dukaan ke items se: "2 chai aur 1 brownie"
api(ROLE, "/api/menu").then(r => r.json()).then(items => {
  const ok = items.filter(i => i.stock > 0);
  if (ok.length < 2) return;
  const a = ok[0], b = ok.find(i => i.category !== a.category) || ok[1];
  const short = i => i.name.toLowerCase().split(" ").slice(0, 2).join(" ");
  document.getElementById("tip-example").textContent = `2 ${short(a)} aur 1 ${short(b)}`;
}).catch(() => {});

// ---------- messages ----------
function bubble(cls, html, time) {
  const row = document.createElement("div");
  row.className = `cx-row ${cls}`;
  row.innerHTML = (cls === "bot" ? `<div class="cx-mini" aria-hidden="true">${escapeHtml(document.getElementById("shop-avatar").textContent)}</div>` : "")
    + `<div class="cx-msg">${html}${time ? `<time>${time}</time>` : ""}</div>`;
  log.appendChild(row);
  return row;
}

function showUser(text) {
  bubble("user", escapeHtml(text), clock());
  scrollDown();
}

// "Zinger Burger · Rs 650" -> naam aur price alag (menu card ke liye)
function splitLabel(label) {
  const i = label.lastIndexOf(" · ");
  return i > 0 ? [label.slice(0, i), label.slice(i + 3)] : [label, ""];
}

// Button dabaya: "📍 Share my location" ho to GPS, order bhejte waqt notifications ki ijazat
function clickButton(b) {
  if (b.action === "call") {                                     // phone pe dial, laptop pe options
    return callShop(b.value, BUSINESS && BUSINESS.whatsapp, BUSINESS && BUSINESS.name);
  }
  if (b.action === "whatsapp") { if (b.value) window.open(whatsappLink(b.value), "_blank", "noopener"); return; }
  if (b.action === "place") return placeOrder(b.label);  // pehle "People also buy", phir order
  if (b.action === "location") return shareLocation(b.label);
  send({ action: b.action, value: b.value, label: b.label });
}

// "📍 Share my location": phone / laptop ki location (GPS) le kar bhejo, rider ko Google Maps ka link milta hai.
// Browser sirf https ya localhost pe location deta hai.
function shareLocation(label) {
  if (!navigator.geolocation) {
    showBot({ text: "Your browser cannot share location. Please paste a Google Maps link or type your address." }, clock());
    return;
  }
  showBot({ text: "Getting your location… (please tap Allow)" }, clock());
  navigator.geolocation.getCurrentPosition(
    pos => send({ action: "location", value: `${pos.coords.latitude.toFixed(6)},${pos.coords.longitude.toFixed(6)}`, label }),
    () => showBot({ text: "Location permission was not given. Please paste a Google Maps link or type your address." }, clock()),
    { enableHighAccuracy: true, timeout: 15000 });
}

function makeButtons(buttons) {
  const items = buttons.filter(b => b.action === "item" || b.action === "soldout");
  const wrap = document.createElement("div");
  wrap.className = "cx-actions";

  if (items.length >= 2) {                             // menu items: cards ki grid
    const grid = document.createElement("div");
    grid.className = "cx-cards";
    items.forEach(b => {
      const [name, price] = splitLabel(b.label.replace(" (sold out)", ""));
      const el = document.createElement("button");
      el.type = "button";
      el.className = "cx-card" + (b.action === "soldout" ? " sold" : "");
      el.innerHTML = `<span class="cx-card-name">${escapeHtml(name)}</span>`
        + `<span class="cx-card-price">${b.action === "soldout" ? "Sold out" : escapeHtml(price)}</span>`;
      el.onclick = () => send({ action: b.action, value: b.value, label: name });
      grid.appendChild(el);
    });
    wrap.appendChild(grid);
  }

  const rest = items.length >= 2 ? buttons.filter(b => !items.includes(b)) : buttons;
  if (rest.length) {
    const chips = document.createElement("div");
    chips.className = "cx-chips";
    rest.forEach(b => {
      const el = document.createElement("button");
      el.type = "button";
      el.textContent = b.label;
      if (PRIMARY.has(b.action)) el.classList.add("primary");
      if (DANGER.has(b.action)) el.classList.add("danger");
      if (b.action === "soldout") el.classList.add("muted");
      el.onclick = () => clickButton(b);
      chips.appendChild(el);
    });
    wrap.appendChild(chips);
  }
  return wrap;
}

function showBot(m, time) {
  if (m.id && m.id <= lastId) return;          // pehle dikha chuke hain
  if (m.id) lastId = m.id;
  log.querySelectorAll(".cx-actions").forEach(b => b.remove());   // purane buttons hatao
  bubble("bot", format(m.text), time);
  if (m.buttons && m.buttons.length) log.appendChild(makeButtons(m.buttons));
  scrollDown();
}

// "..." jab tak bot jawab soch raha hai
function typing(on) {
  let t = document.getElementById("typing");
  if (on && !t) {
    t = bubble("bot typing", '<span class="cx-dots"><i></i><i></i><i></i></span>');
    t.id = "typing";
    scrollDown();
  } else if (!on && t) t.remove();
}

let busy = false;
async function send(body) {
  if (busy) return;
  busy = true;
  const shown = body.label || body.text;
  if (shown) showUser(shown);
  typing(true);
  const wait = new Promise(r => setTimeout(r, 450));   // thora sa ruk kar: asli chat jaisa lagta hai
  try {
    const r = await api(ROLE, "/api/chat", { method: "POST", body: JSON.stringify(body) });
    const data = await r.json();
    await wait;
    typing(false);
    data.messages.forEach(m => showBot(m, clock()));
    loadCart();
  } catch (e) {
    typing(false);
    showBot({ text: "Cannot reach the shop right now. Please check your internet and try again." }, clock());
  }
  busy = false;
  loadStatus();
}

document.getElementById("form").onsubmit = e => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  if (/order|place|bas|done|confirm/i.test(text)) askNotify();
  // "place order" / "bas" / "order kar do" likha aur cart mein cheezein hain -> pehle "People also buy"
  if (CART.lines.length && CART.editable && /^(place( order)?|bas|done|checkout|confirm|order (kar|kr) ?do)$/i.test(text)) {
    return placeOrder(text);
  }
  send({ text });
};

document.querySelector(".cx-quick").onclick = e => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.quick === "menu") send({ action: "menu", label: b.textContent.trim() });
  if (b.dataset.quick === "status") send({ action: "status", label: "Where is my order?" });
};

// ---------- order status bar ----------
const STEPS = ["new", "quoted", "confirmed", "ready"];
const STATUS_TEXT = {
  new: "Sent to the shop",
  quoted: "Time given · please confirm",
  confirmed: "Being prepared",
  ready: "Ready! 🎉",
};

async function loadStatus() {
  const bar = document.getElementById("status");
  try {
    const list = await (await api(ROLE, "/api/my/orders")).json();
    const order = list.find(x => ["new", "quoted", "confirmed"].includes(x.status))
      || list.find(x => x.status === "ready" && Date.now() - new Date(x.created_at).getTime() < 3 * 3600 * 1000);
    if (!order) { bar.hidden = true; return; }
    bar.hidden = false;
    bar.dataset.status = order.status;
    let title = `Order #${order.no || order.id} · ${STATUS_TEXT[order.status] || order.status}`;
    if (order.table_no) title += ` · Table ${order.table_no}`;
    document.getElementById("status-title").textContent = title;
    let time = "";
    if (order.status === "confirmed" && order.eta_minutes) {
      const start = new Date(order.confirmed_at || order.created_at).getTime();
      const left = Math.round(order.eta_minutes - (Date.now() - start) / 60000);
      time = left > 0 ? `about ${left} min left` : "any minute now";
    } else if (order.status === "quoted" && order.eta_minutes) time = `about ${order.eta_minutes} min`;
    else if (order.status === "ready" && order.order_type) time = order.order_type;
    document.getElementById("status-time").textContent = time;
    const at = STEPS.indexOf(order.status);
    document.querySelectorAll("#status-steps li").forEach((li, i) => {
      li.classList.toggle("done", i < at || order.status === "ready");
      li.classList.toggle("now", i === at && order.status !== "ready");
    });
  } catch (e) { /* server band ho to chup raho */ }
}

// ---------- Notifications: chat ka tab peeche ho tab bhi "order ready" pata chale ----------
// Browser ka popup (Allow) aur tab ke title mein "(1)". Email wale customers ko server email bhi bhejta hai.
function askNotify() {
  try { if ("Notification" in window && Notification.permission === "default") Notification.requestPermission(); }
  catch (e) { /* purana browser */ }
}
const baseTitle = document.title;
let unread = 0;
function alertNew(msgs) {
  if (!msgs.length || !document.hidden) return;
  unread += msgs.length;
  document.title = `(${unread}) ${baseTitle}`;
  try {
    if ("Notification" in window && Notification.permission === "granted") {
      const n = new Notification(typeof BUSINESS !== "undefined" && BUSINESS ? BUSINESS.name : "Servio",
                                 { body: msgs[msgs.length - 1].text.slice(0, 140) });
      n.onclick = () => { window.focus(); n.close(); };
    }
  } catch (e) { /* phone browsers mein kabhi kabhi nahi chalta */ }
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) { unread = 0; document.title = baseTitle; }
});

// Staff jab time deti hai ya order ready karti hai to message server pe aata hai. Har 3 second check karo.
async function poll() {
  if (busy) return;
  try {
    const r = await api(ROLE, `/api/messages?after=${lastId}`);
    const msgs = (await r.json()).messages.filter(m => !m.id || m.id > lastId);
    msgs.forEach(m => showBot(m, clock()));
    alertNew(msgs);
    if (msgs.length) { loadStatus(); loadCart(); }
  } catch (e) { /* server band ho to chup raho */ }
}

async function start() {
  const r = await api(ROLE, "/api/messages?after=0");
  const old = (await r.json()).messages;
  if (old.length) old.slice(-5).forEach(m => showBot(m));
  else send({ text: "hi" });
  loadStatus();
  loadCart();
  setInterval(poll, 3000);
  setInterval(loadStatus, 15000);
}

// Voice (Member 9): voice.js mein setupVoice() hai. Jo bola gaya woh text ban ke yahan aata hai.
setupVoice(document.getElementById("mic"), document.getElementById("lang"),
  text => send({ text }), msg => showBot({ text: msg }, clock()));

start();

// ---------- Professional photos: isi dukaan ki cheezon ki (Role 5) ----------
// Laptop: chat ke dono taraf bari photo. Mobile: header ke peeche photo.
// Photos photos.js se aati hain (item ke naam se chuni jati hain).
function showPhotos(b, items) {
  const [one, two] = pickPhotos(b.type, items);
  const art = document.createElement("div");
  art.id = "cx-art";
  art.setAttribute("aria-hidden", "true");
  const popular = items.filter(i => i.stock > 0).slice(0, 3)
    .map(i => `<li><span>${escapeHtml(i.name)}</span><b>Rs ${i.price}</b></li>`).join("");
  art.innerHTML =
    `<div class="cx-photo left" style="--img:url('${photoUrl(one, 1100)}')">
       <div class="cx-photo-text"><small>${escapeHtml(b.title || "Order online")}</small>
         <strong>${escapeHtml(b.name)}</strong><p>Fresh, fast and made to order.</p></div></div>
     <div class="cx-photo right" style="--img:url('${photoUrl(two, 1100)}')">
       ${popular ? `<div class="cx-photo-text"><small>Popular here</small><ul>${popular}</ul></div>` : ""}</div>`;
  document.body.prepend(art);
  document.querySelector(".cx-head").style.setProperty("--head-img", `url('${photoUrl(one, 800)}')`);
}

Promise.all([loadBusiness(), api(ROLE, "/api/menu").then(r => r.json()).catch(() => [])])
  .then(([b, items]) => showPhotos(b, items || []));


// ================= Cart: laptop pe chat ke saath, mobile pe 🛒 button =================
// Cart server pe hai (/api/cart). Har jawab ke baad dobara parhte hain.
let CART = { lines: [], subtotal: 0, editable: true };
const rs = n => `Rs ${Math.round(n).toLocaleString("en-PK")}`;

async function loadCart() {
  try { CART = await (await api(ROLE, "/api/cart")).json(); } catch (e) { return; }
  const lines = document.getElementById("cart-lines");
  lines.innerHTML = CART.lines.map(l => `
    <li>
      <span class="q">${escapeHtml(qtyText(l.quantity, l.unit))}</span>
      <span class="n">${escapeHtml(l.name)}${l.extras.length ? `<small>${escapeHtml(l.extras.join(", "))}</small>` : ""}</span>
      <b>${rs(l.line_total)}</b>
      ${CART.editable ? `<button type="button" class="x" data-remove="${l.index}" aria-label="Remove ${escapeHtml(l.name)}">✕</button>` : ""}
    </li>`).join("");
  const has = CART.lines.length > 0;
  document.getElementById("cart-empty").hidden = has;
  document.getElementById("cart-empty").innerHTML = CART.editable
    ? `<p><b>Your cart is empty.</b></p><p>Type your order in the chat, e.g. <em>${escapeHtml(document.getElementById("tip-example").textContent)}</em>, or open the menu.</p>`
    : `<p><b>Your order has been sent ✓</b></p><p>See its progress at the top of the chat. After this order you can start a new one here.</p>`;
  document.getElementById("cart-foot").hidden = !has;
  document.getElementById("cart-total").textContent = rs(CART.subtotal);
  document.getElementById("cart-place").disabled = !CART.editable;
  document.querySelector(".cx-cart-more").hidden = !CART.editable;
  const note = document.getElementById("cart-note");
  note.hidden = CART.editable || !has;
  note.textContent = "Please finish the questions in the chat to continue.";
  const count = CART.lines.reduce((n, l) => n + (l.unit === "piece" || l.unit === "pack" ? l.quantity : 1), 0);
  document.getElementById("cart-fab").hidden = !has;
  document.getElementById("cart-fab-text").textContent = `${count} · ${rs(CART.subtotal)}`;
}

document.getElementById("cart-lines").onclick = e => {
  const x = e.target.closest("[data-remove]");
  if (!x) return;
  const name = x.closest("li").querySelector(".n").firstChild.textContent;
  send({ action: "remove", value: x.dataset.remove, label: `Remove ${name}` });
};
document.getElementById("cart-place").onclick = () => placeOrder("Place order");
document.getElementById("cart-menu").onclick = () => { closeCart(); send({ action: "menu", label: "Add more" }); };
document.getElementById("cart-clear").onclick = () => send({ action: "clear", label: "Clear cart" });
// Mobile: 🛒 dabao to cart neeche se khulta hai
document.getElementById("cart-fab").onclick = () => document.body.classList.add("cart-open");
document.getElementById("cart-close").onclick = closeCart;
function closeCart() { document.body.classList.remove("cart-open"); }

// ================= Place order se pehle: "People also buy" =================
// Isi dukaan ke purane orders se: jo cheezein log aksar saath lete hain. Ek cart pe sirf ek dafa poochte hain.
const suggestDlg = document.getElementById("suggest");
let askedFor = "";
async function placeOrder(label) {
  askNotify();
  closeCart();
  const key = CART.lines.map(l => l.item_id + "x" + l.quantity).join(",");
  if (CART.lines.length && CART.editable && key !== askedFor) {
    askedFor = key;
    let list = [];
    try { list = await (await api(ROLE, "/api/suggest")).json(); } catch (e) { /* bina suggestion order */ }
    if (list.length && typeof suggestDlg.showModal === "function") return showSuggest(list, label);
  }
  send({ action: "place", label: label || "Place order" });
}

function showSuggest(list, label) {
  const type = (typeof BUSINESS !== "undefined" && BUSINESS && BUSINESS.type) || "general";
  const why = list[0].why;
  document.getElementById("suggest-title").textContent = why === "People also buy this" ? "People also buy" : "Add something?";
  document.getElementById("suggest-sub").textContent = why === "People also buy this"
    ? "Customers who order the same things often add these."
    : why === "Popular here" ? "These are popular at this shop." : "These go well with your order.";
  const box = document.getElementById("suggest-list");
  box.innerHTML = list.map(s => `
    <div class="cx-sug">
      <span class="pic" style="background-image:url('${itemPhoto(s, type, 300)}')"></span>
      <span class="txt"><b>${escapeHtml(s.name)}</b><small>${escapeHtml(s.price)}</small></span>
      <button type="button" data-add="${escapeHtml(s.id)}" data-choice="${s.needs_choice ? 1 : 0}" data-name="${escapeHtml(s.name)}">+ Add</button>
    </div>`).join("");
  box.onclick = async e => {
    const b = e.target.closest("[data-add]");
    if (!b || b.disabled) return;
    if (b.dataset.choice === "1") {             // size / flavour chahiye: chat mein poochte hain
      suggestDlg.close();
      return send({ action: "item", value: b.dataset.add, label: b.dataset.name });
    }
    b.disabled = true;
    b.textContent = "Added ✓";
    await send({ action: "quickadd", value: b.dataset.add, label: `Add ${b.dataset.name}` });
    askedFor = CART.lines.map(l => l.item_id + "x" + l.quantity).join(",");   // dobara mat poocho
  };
  document.getElementById("suggest-place").onclick = () => {
    suggestDlg.close();
    send({ action: "place", label: label || "Place order" });
  };
  document.getElementById("suggest-back").onclick = () => suggestDlg.close();
  suggestDlg.showModal();
}
