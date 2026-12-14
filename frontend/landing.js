// OWNER: Lead + Member 5 (Frontend). Dukaan ka pehla page.
// Sab kuch business ki file se aata hai (naam, menu, labels, photos), is liye har dukaan ke liye chalta hai:
// cafe ko coffee ki photos, biryani wale ko biryani ki, meat shop ko gosht ki (photos.js).

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
const rs = n => "Rs " + Math.round(n).toLocaleString();
const PER = { kg: "/kg", litre: "/L", dozen: "/dozen" };
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const loggedIn = !!getToken("customer");
const ORDER_LINK = loggedIn ? "/chat" : "/signup";

document.getElementById("year").textContent = new Date().getFullYear();

// Login hai to "Sign in" ki jagah seedha chat ka button
if (loggedIn) {
  const name = esc(getName("customer").split(" ")[0]);
  document.getElementById("auth-links").innerHTML =
    `<span class="sp-hi">Hi ${name}</span><a class="sp-btn gold" href="/chat">Open my chat</a>`;
  document.getElementById("hero-cta").innerHTML = `<a class="sp-btn gold big" href="/chat">Continue ordering →</a>`;
  document.getElementById("band-cta").href = "/chat";
}

function listJoin(words) {
  // ["Dine-in", "Takeaway", "Delivery"] -> "Dine-in, takeaway or delivery"
  const w = words.map((x, i) => (i ? x.toLowerCase() : x));
  return w.length < 2 ? w.join("") : w.slice(0, -1).join(", ") + " or " + w[w.length - 1];
}

function priceText(i) {
  const per = PER[i.unit] || "";
  return i.sizes ? "from " + rs(Math.min(...i.sizes.map(s => s.price))) + per : rs(i.price) + per;
}

// Chat ka chhota sa demo: asli menu ke ek item se banta hai (size / extra ho to woh bhi)
function demo(b, items) {
  const ok = items.filter(i => i.stock > 0);
  const item = ok.find(i => i.sizes && (i.extras || []).length) || ok.find(i => (i.extras || []).length)
    || ok.find(i => i.sizes) || ok[0] || items[0];
  if (!item) return;
  const extras = item.extras || [];
  const size = item.sizes ? item.sizes[item.sizes.length - 1] : null;
  const extra = extras.find(e => e.price > 0) || extras[0];
  const unit = item.unit || "piece";
  const qty = unit === "kg" ? 1.5 : 2;
  const qtyLabel = unit === "piece" ? String(qty) : `${qty} ${unit === "litre" ? "L" : unit}`;
  const base = size ? size.price : item.price;
  const total = (base + (extra ? extra.price : 0)) * qty;
  const eta = (b.eta_options || [20])[Math.min(2, (b.eta_options || [20]).length - 1)];
  const team = b.labels.staff_team || b.labels.staff_screen.toLowerCase();
  const label = item.name + (size ? ` (${size.name})` : "");
  const lines = [
    ["bot", `Assalam o alaikum! Welcome to ${b.name}. What would you like to order?`],
    ["you", item.category],
    ["you", item.name],
    ...(size ? [["bot", `${item.name}: which size?`], ["you", `${size.name} · ${rs(size.price)}${PER[unit] || ""}`]] : []),
    ...(extra ? [["bot", `Any ${b.labels.extras || "extras"}?`], ["you", extra.name + (extra.price ? ` +${extra.price}` : "")]] : []),
    ["you", qtyLabel],
    ["bot", `${unit === "piece" ? qty + " x" : qtyLabel} ${label}${extra ? " (" + extra.name + ")" : ""}\nTotal: ${rs(total)}`],
    ["bot", `The ${team} says about ${eta} minutes. Shall we confirm it?`],
    ["you", "Confirm order"],
  ];
  const box = document.getElementById("demo");
  box.innerHTML = lines.map(([who, text]) => `<div class="lp-msg ${who}">${esc(text)}</div>`).join("");
  if (reduceMotion) return;
  const msgs = [...box.children];
  msgs.forEach(m => m.classList.add("wait"));
  msgs.forEach((m, i) => setTimeout(() => {
    m.classList.remove("wait");
    box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
  }, 450 + i * 750));
}

// Time, delivery, zabaan, payment
function facts(b) {
  const eta = (b.eta_options || [20])[Math.min(1, (b.eta_options || [20]).length - 1)];
  const d = b.delivery;
  const list = [
    ["⏱", `Ready in about ${eta} min`, "The shop tells you the exact time"],
    d ? ["🛵", `Free delivery within ${d.free_km} km`, `Then ${rs(d.base_charge)} + ${rs(d.per_km)}/km`]
      : ["🛍️", listJoin(b.order_types.map(t => t.label)), "Choose what suits you"],
    ["💬", "English & Roman Urdu", "Type, tap or speak your order"],
    ["💵", "Cash on delivery", "Pay when you get your order"],
  ];
  document.getElementById("facts").innerHTML = list.map(([i, t, s]) =>
    `<div class="sp-fact"><span class="sp-fact-ic" aria-hidden="true">${i}</span><div><b>${esc(t)}</b><small>${esc(s)}</small></div></div>`).join("");
}

// Popular: photo wale cards (pehle 6 items jo stock mein hain, har category se ek ek pehle)
function cards(b, items) {
  // 6 items: pehle woh jin ki photo alag alag ho (owner ki apni photo wale sab se pehle), phir baaqi
  const ok = items.filter(i => i.stock > 0);
  const ordered = [...ok.filter(i => i.photo), ...ok.filter(i => !i.photo)];
  const pick = [], seen = new Set();
  for (const it of ordered) {
    const k = it.photo || photoFor(it, b.type);
    if (!seen.has(k) && pick.length < 6) { pick.push(it); seen.add(k); }
  }
  for (const it of ordered) if (pick.length < 6 && !pick.includes(it)) pick.push(it);
  document.getElementById("cards").innerHTML = pick.map((i, n) => `
    <a class="sp-card" href="${ORDER_LINK}" style="--img:url('${itemPhoto(i, b.type, 700)}'); --d:${n * 70}ms">
      <span class="sp-card-img"></span>
      <span class="sp-card-body">
        <small>${esc(i.category)}</small>
        <b>${esc(i.name)}</b>
        <span class="sp-card-row"><span class="sp-price">${priceText(i)}</span><span class="sp-add">Order</span></span>
      </span>
    </a>`).join("") || `<p class="lp-loading">Items will appear here soon.</p>`;
}

// Poora menu: upar category tabs, neeche saaf list
function menu(b, items) {
  const isMenu = b.labels.catalog === "menu";
  document.getElementById("menu-title").textContent = isMenu ? "Everything on the menu" : "All our products";
  document.getElementById("menu-eyebrow").textContent = isMenu ? "Our menu" : "Our products";
  document.getElementById("nav-menu").textContent = isMenu ? "Menu" : "Products";
  const cats = [...new Set(items.map(i => i.category))];
  const tabs = document.getElementById("tabs");
  tabs.innerHTML = ["All", ...cats].map((c, n) =>
    `<button type="button" role="tab" aria-selected="${n === 0}" data-cat="${n ? esc(c) : ""}">${esc(c)}</button>`).join("");
  const draw = cat => {
    const show = cat ? [cat] : cats;
    document.getElementById("menu").innerHTML = show.map(c => `
      <div class="sp-cat">
        <h3>${esc(c)}</h3>
        <ul>${items.filter(i => i.category === c).map(i => {
          const details = [];
          if (i.sizes) details.push(i.sizes.map(s => `${esc(s.name)} ${s.price.toLocaleString()}`).join(" · "));
          if (i.choice) details.push(i.choice.options.map(esc).join(", "));
          if ((i.extras || []).length) details.push(i.extras.map(e => esc(e.name) + (e.price ? ` +${e.price}` : "")).join(", "));
          if (i.note) details.push(esc(i.note));
          return `<li class="${i.stock > 0 ? "" : "out"}">
            <span class="sp-thumb" style="--img:url('${itemPhoto(i, b.type, 160)}')"></span>
            <span class="sp-item"><span class="nm">${esc(i.name)}</span>${details.length ? `<small>${details.join(". ")}</small>` : ""}</span>
            <span class="pr">${i.stock > 0 ? priceText(i) : "Sold out"}</span>
          </li>`;
        }).join("")}</ul>
      </div>`).join("");
  };
  tabs.onclick = e => {
    const t = e.target.closest("button");
    if (!t) return;
    tabs.querySelectorAll("button").forEach(x => x.setAttribute("aria-selected", x === t));
    draw(t.dataset.cat);
  };
  draw("");
}

function steps(b, items = []) {
  const team = b.labels.staff_team || b.labels.staff_screen.toLowerCase();
  const types = listJoin(b.order_types.map(t => t.label));
  const names = items.filter(i => i.stock > 0).map(i => i.name.toLowerCase());
  const ex = names.length >= 2 ? `2 ${names[0]} aur 1 ${names[names.length > 3 ? 3 : 1]}` : "";
  const list = [
    [`Open the chat`, `Sign up once with your phone number or email, then order by chat.`],
    [`Choose from the ${b.labels.catalog}`, ex ? `Tap the buttons or just type, like "${ex}".` : "Tap the buttons or just type what you want."],
    [`The ${team} gives you a time`, "See the full bill and the ready time, then confirm or cancel."],
    [types, "Track your order live. We tell you the moment it is ready."],
  ];
  document.getElementById("steps").innerHTML = list.map(([t, d]) =>
    `<li><h3>${esc(t)}</h3><p>${esc(d)}</p></li>`).join("");
}

function band(b) {
  const d = b.delivery;
  const types = b.order_types.map(t => t.label);
  document.getElementById("band-text").textContent = d
    ? `${listJoin(types)}. Free delivery within ${d.free_km} km, then ${rs(d.base_charge)} + ${rs(d.per_km)} per km.`
    : `${listJoin(types)}.`;
  const food = ["restaurant", "cafe", "bakery"].includes(b.type);
  document.getElementById("band-title").textContent = food ? "Hungry? We're ready when you are." : "Ready when you are.";
}

(async function start() {
  const b = await showBusinessName();
  // Har business ka apna rang (restaurant navy, meat shop wine, grocery green)
  if (b.theme) document.body.className = `lp sp ${b.theme}`;
  document.title = `${b.name} | ${b.labels.tagline || "Order by chat"}`;
  const letter = (b.name || "S").trim().charAt(0).toUpperCase();
  ["mark", "mark2", "mark3"].forEach(id => { document.getElementById(id).textContent = letter; });
  document.getElementById("kicker").textContent = `${b.title || "Open now"} · Order online`;
  document.getElementById("headline").textContent = b.labels.tagline || "Order by chat";
  const team = b.labels.staff_team || b.labels.staff_screen.toLowerCase();
  document.getElementById("lead").textContent =
    `Pick from the ${b.labels.catalog}, see your bill before you confirm, and the ${team} tells you exactly when it will be ready.`;
  facts(b);
  steps(b);
  band(b);
  if (b.phone) {                                    // owner ne Settings mein phone diya: "📞 Call" button + footer
    const call = document.createElement("a");
    call.className = "sp-btn glass big";
    call.href = `tel:${b.phone}`;
    call.textContent = `📞 Call ${b.phone}`;
    call.onclick = e => { e.preventDefault(); callShop(b.phone, b.whatsapp, b.name); };
    document.getElementById("hero-cta").appendChild(call);
    if (b.whatsapp) {                               // mobile number: WhatsApp bhi (laptop pe WhatsApp Desktop / Web)
      const wa = document.createElement("a");
      wa.className = "sp-btn glass big";
      wa.href = whatsappLink(b.whatsapp, `Assalam o alaikum ${b.name}, `);
      wa.target = "_blank";
      wa.rel = "noopener";
      wa.textContent = "💬 WhatsApp";
      document.getElementById("hero-cta").appendChild(wa);
    }
    document.getElementById("foot-call").innerHTML = `<a href="tel:${esc(b.phone)}">📞 ${esc(b.phone)}</a> · `;
  }
  try {
    const items = await (await fetch("/api/menu")).json();
    const [one, two] = pickPhotos(b.type, items);
    document.getElementById("hero").style.setProperty("--img", `url('${photoUrl(one, 1800)}')`);
    document.getElementById("band").style.setProperty("--img", `url('${photoUrl(two, 1800)}')`);
    steps(b, items);
    cards(b, items);
    menu(b, items);
    demo(b, items);
  } catch (e) {
    document.getElementById("menu").innerHTML = `<p class="lp-loading">The ${esc(b.labels.catalog)} could not load. Refresh the page to try again.</p>`;
  }
})();
