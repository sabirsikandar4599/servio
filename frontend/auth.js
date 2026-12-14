// OWNER: Member 5 (Frontend). Saare pages yeh file use karte hain.
//
// Do "areas" hain:
//   customer -> login browser mein yaad rehta hai (localStorage)
//   staff    -> login sirf us tab mein rehta hai (sessionStorage). Is liye demo mein
//               ek tab mein kitchen, doosre mein manager, teesre mein admin login reh sakta hai.

// ---------- Har dukaan ka apna link (Phase 2) ----------
// /s/ali_biryani/chat -> SHOP = "ali_biryani", BASE = "/s/ali_biryani". Seedha localhost:8000 -> default dukaan.
const SHOP = (location.pathname.match(/^\/s\/([a-z0-9_]+)/) || [])[1] || "";
const BASE = SHOP ? `/s/${SHOP}` : "";
const go = path => BASE + path;                 // "/chat" -> "/s/ali_biryani/chat"

// Har /api request ke saath dukaan ka naam (X-Shop header) bhejo
const _fetch = window.fetch.bind(window);
window.fetch = (url, opts = {}) => {
  if (SHOP && typeof url === "string" && url.startsWith("/api/")) {
    opts = { ...opts, headers: { ...(opts.headers || {}), "X-Shop": SHOP } };
  }
  return _fetch(url, opts);
};
// Page ke saare links ("/signin", "/kitchen" ...) dukaan ke link ke andar rahein
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest("a[href^='/']");
  if (!a || !BASE || a.hasAttribute("data-platform")) return;
  const href = a.getAttribute("href");
  if (href.startsWith("/s/") || href.startsWith("/static/") || href.startsWith("/setup")) return;
  a.setAttribute("href", BASE + href);
}, true);

const LOGIN_PAGE = { customer: go("/signin"), staff: go("/staff") };
// Dukaan ke link pe: kitchen/report. Servio ke apne page pe (bina dukaan): admin ke liye "All shops".
const STAFF_HOME = SHOP ? { kitchen: go("/kitchen"), rider: go("/rider"), manager: go("/report"), admin: go("/report") }
                        : { kitchen: "/", rider: "/", manager: "/", admin: "/business" };

// Staff pages ke tabs, aur kaun kaunsa tab dekh sakta hai
const STAFF_TABS = [
  { href: "/kitchen", label: "Kitchen", roles: ["kitchen", "manager", "admin"] },
  { href: "/menu", label: "Menu & prices", roles: ["kitchen", "manager", "admin"] },
  { href: "/rider", label: "Deliveries", roles: ["rider", "manager", "admin"] },
  { href: "/report", label: "Report", roles: ["manager", "admin"] },
  { href: "/customers", label: "Customers", roles: ["manager", "admin"] },
  { href: "/orders", label: "Orders", roles: ["manager", "admin"] },
  { href: "/accounts", label: "Accounts", roles: ["manager", "admin"] },
  { href: "/settings", label: "Settings", roles: ["manager", "admin"] },
  { href: "/business", label: "All shops", roles: ["admin"] },
];

// ---------- Business (GENERIC) ----------
// Chalta business: naam aur labels ("Kitchen" ya "Packing", "Cooking" ya "Cutting & packing" ...)
let BUSINESS = null;
async function loadBusiness() {
  if (!BUSINESS) {
    try { BUSINESS = await (await fetch("/api/business")).json(); }
    catch (e) { BUSINESS = { name: "Servio", labels: { staff_screen: "Kitchen", preparing: "Cooking", sales: "Sales", catalog: "menu" }, eta_options: [10, 15, 20, 30] }; }
  }
  return BUSINESS;
}

// Quantity unit ke saath: "2×", "1.5 kg", "2 dozen", "3 L"
const UNIT_SHORT = { pack: " pack", dozen: " dozen", litre: " L", kg: " kg" };
function qtyText(q, unit) {
  const n = String(Number(q));
  return !unit || unit === "piece" ? `${n}×` : `${n}${UNIT_SHORT[unit] || " " + unit}`;
}

// Page ke upar business ka naam
async function showBusinessName() {
  const b = await loadBusiness();
  document.querySelectorAll(".biz-name").forEach(el => { el.textContent = b.name; });
  return b;
}

function storeFor(area) {
  try { return area === "staff" ? sessionStorage : localStorage; } catch (e) { return null; }
}
// Staff ka login har dukaan ka alag (Flowers ka manager, Servio admin ke page pe khud login na ho jaye)
function storeKey(area, key, shop = SHOP) {
  return area === "staff" ? `servio_staff_${shop || "platform"}_${key}` : `servio_${area}_${key}`;
}
function read(area, key) {
  try { return storeFor(area)?.getItem(storeKey(area, key)) ?? null; } catch (e) { return null; }
}
function write(area, key, value, shop = SHOP) {
  try {
    const s = storeFor(area);
    if (!s) return;
    value === null ? s.removeItem(storeKey(area, key, shop)) : s.setItem(storeKey(area, key, shop), value);
  } catch (e) { /* ignore */ }
}

function getToken(area) { return read(area, "token"); }
function getName(area) { return read(area, "name") || ""; }
function getRole(area) { return read(area, "role") || ""; }

function saveLogin(area, data, shop = SHOP) {
  if (!data) return;
  write(area, "token", data.token, shop);
  write(area, "name", data.name, shop);
  write(area, "role", data.role, shop);
}
function clearLogin(area) {
  ["token", "name", "role"].forEach(k => write(area, k, null));
}

// Sign in ke baad kahan jana hai: dukaan ke link pe us ki chat, Servio ke page pe saari dukaanon ki list (ya ?next=)
function nextUrl() {
  const n = new URLSearchParams(location.search).get("next") || "";
  return n.startsWith("/") && !n.startsWith("//") ? n : "";
}
function homeFor(area) {
  if (area === "customer") return SHOP ? go("/chat") : (nextUrl() || "/");
  return STAFF_HOME[getRole("staff")] || go("/staff");
}

// WhatsApp link: number "923001234567" -> chat khulti hai (phone pe app, laptop pe WhatsApp Desktop / Web)
function whatsappLink(wa, text = "") {
  return `https://wa.me/${wa}` + (text ? `?text=${encodeURIComponent(text)}` : "");
}

// 📞 Call: phone pe seedha dialer. Laptop pe (SIM nahi) chhota popup: number copy karo, WhatsApp se call,
// ya Phone Link (Windows, phone jura ho) se call.
function isPhone() {
  try { return matchMedia("(pointer: coarse)").matches || "ontouchstart" in window; } catch (e) { return false; }
}
function callShop(phone, wa, name) {
  if (!phone) return;
  if (isPhone()) { location.href = `tel:${phone}`; return; }
  let dlg = document.getElementById("call-dlg");
  if (!dlg) {
    dlg = document.createElement("dialog");
    dlg.id = "call-dlg";
    dlg.className = "call-dlg";
    document.body.appendChild(dlg);
  }
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  dlg.innerHTML = `
    <h2>📞 Call ${esc(name || "the shop")}</h2>
    <p class="call-num">${esc(phone)}</p>
    <p class="call-note">You are on a laptop, so it cannot call like a phone. Choose one:</p>
    <div class="call-opts">
      ${wa ? `<a class="call-btn wa" href="${whatsappLink(wa)}" target="_blank" rel="noopener">💬 Call on WhatsApp<small>Opens WhatsApp Desktop / Web, then tap the 📞 icon there</small></a>` : ""}
      <button type="button" class="call-btn" data-copy>📋 Copy number<small>Dial it from your mobile</small></button>
      <a class="call-btn" href="tel:${esc(phone)}">🖥 Call with Phone Link<small>Works if your phone is linked to Windows (Phone Link)</small></a>
    </div>
    <button type="button" class="call-close" data-close>Close</button>`;
  dlg.querySelector("[data-close]").onclick = () => dlg.close();
  dlg.querySelector("[data-copy]").onclick = async e => {
    const b = e.currentTarget;
    try { await navigator.clipboard.writeText(phone); b.firstChild.textContent = "✅ Number copied "; }
    catch (err) { b.firstChild.textContent = `📋 ${phone} `; }
  };
  dlg.onclick = e => { if (e.target === dlg) dlg.close(); };   // bahar click = band
  dlg.showModal();
}

// Login nahi to login page pe bhej do
function requireLogin(area) {
  if (!getToken(area)) location.replace(LOGIN_PAGE[area]);
}

// Server se baat karo, token ke saath.
// 401 = login khatam ho gaya -> login page.  403 = is role ko ijazat nahi -> apne home page.
async function api(area, url, options = {}) {
  const headers = { ...(options.headers || {}), Authorization: `Bearer ${getToken(area)}` };
  if (options.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
  const res = await fetch(url, { ...options, headers });
  if (res.status === 401) {
    clearLogin(area);
    location.replace(LOGIN_PAGE[area]);
    throw new Error("Not signed in");
  }
  return res;
}

function setupUserBar(area) {
  const nameEl = document.getElementById("user-name");
  if (nameEl) {
    // Dukaan mein: "owner", "manager", "staff". Servio ke page pe: "Servio admin".
    const r = getRole("staff");
    const shown = r === "admin" ? (SHOP ? "owner" : "Servio admin") : r === "kitchen" ? "staff" : r === "rider" ? "delivery" : r;
    const role = area === "staff" ? ` (${shown})` : "";
    nameEl.textContent = getName(area) + role;
  }
  const btn = document.getElementById("logout");
  if (btn) {
    btn.onclick = async () => {
      try { await api(area, "/api/logout", { method: "POST" }); } catch (e) { /* ignore */ }
      clearLogin(area);
      location.href = LOGIN_PAGE[area];
    };
  }
}

// Har staff page ke shuru mein: login check, role check, tabs aur user bar.
function setupStaffPage(allowedRoles) {
  requireLogin("staff");
  const role = getRole("staff");
  if (role && !allowedRoles.includes(role)) {
    location.replace(STAFF_HOME[role]);
    return;
  }
  const nav = document.getElementById("staff-nav");
  const drawTabs = staffLabel => {
    if (!nav) return;
    const noDelivery = BUSINESS && !(BUSINESS.order_types || []).some(t => t.id === "delivery");
    nav.innerHTML = STAFF_TABS.filter(t => t.roles.includes(role) && (SHOP ? t.href !== "/business" : t.href === "/business")
                                       && !(t.href === "/rider" && noDelivery && role !== "rider"))
      .map(t => `<a href="${go(t.href)}"${location.pathname === go(t.href) ? ' aria-current="page"' : ""}>${t.href === "/kitchen" ? staffLabel : t.label}</a>`)
      .join("");
    const cur = nav.querySelector("[aria-current]");
    if (cur) nav.scrollLeft = Math.max(0, cur.offsetLeft - nav.clientWidth + cur.offsetWidth + 8);   // chalta tab nazar aaye
  };
  drawTabs("Kitchen");
  showBusinessName().then(b => drawTabs(b.labels.staff_screen));   // staff pages sab navy (HTML mein), rang nahi badalta
  setupUserBar("staff");
}

// ---------- Continue with Google (customer sign in + sign up pages) ----------
// config.json mein google_client_id ho to Google ka button dikhao, warna kuch nahi.
// Google sirf "localhost" address allow karta hai (127.0.0.1 nahi), is liye wahan bhej dete hain.
async function setupGoogleButton(slotId, errorId) {
  const slot = document.getElementById(slotId);
  if (!slot) return;
  let clientId = "";
  try { clientId = (await (await fetch("/api/config")).json()).google_client_id; } catch (e) { return; }
  if (!clientId) {
    if (["localhost", "127.0.0.1"].includes(location.hostname)) {
      slot.innerHTML = '<p class="setup-note">Google sign-in is off. Add <code>google_client_id</code> in <code>config.json</code> (see README).</p>';
    }
    return;
  }
  if (location.hostname === "127.0.0.1") {
    location.replace(location.href.replace("//127.0.0.1", "//localhost"));
    return;
  }
  const script = document.createElement("script");
  script.src = "https://accounts.google.com/gsi/client";
  script.async = true;
  script.onload = () => {
    google.accounts.id.initialize({ client_id: clientId, callback: r => googleDone(r, errorId) });
    slot.innerHTML = '<div class="or"><span>or</span></div><div id="g-btn"></div>';
    google.accounts.id.renderButton(document.getElementById("g-btn"),
      { theme: "outline", size: "large", text: "continue_with", width: 300 });
  };
  document.head.appendChild(script);
}

async function googleDone(response, errorId) {
  const error = document.getElementById(errorId);
  if (error) error.textContent = "";
  const res = await fetch("/api/google", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ credential: response.credential }),
  });
  const data = await res.json();
  if (!res.ok) { if (error) error.textContent = data.detail || "Google sign-in failed."; return; }
  saveLogin("customer", data);
  location.href = homeFor("customer");
}
