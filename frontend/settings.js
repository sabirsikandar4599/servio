// OWNER: Member 7 (Frontend: manager pages)
// Owner / manager dukaan ki settings khud badlein: naam, ready-time buttons, delivery areas + charges, tables.

const AREA = "staff";
setupStaffPage(["manager", "admin"]);
showBusinessName();

const $ = id => document.getElementById(id);
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

function areaRow(a = { name: "", km: "" }) {
  const div = document.createElement("div");
  div.className = "size-row";
  div.innerHTML = `<input placeholder="Area (e.g. Gulberg)" aria-label="Area name" maxlength="40" value="${escapeHtml(a.name)}">
    <input type="number" min="0" step="0.5" placeholder="km" aria-label="Distance in km" value="${a.km}">
    <button type="button" class="row-del" aria-label="Remove area">✕</button>`;
  div.querySelector("button").onclick = () => div.remove();
  $("areas").appendChild(div);
}

const DAYS = [["", "Every day"], ["mon", "Monday"], ["tue", "Tuesday"], ["wed", "Wednesday"], ["thu", "Thursday"],
              ["fri", "Friday"], ["sat", "Saturday"], ["sun", "Sunday"]];
function promoRow(p = { code: "", percent: 10, min_order: 0, day: "", first_order: false }) {
  const div = document.createElement("div");
  div.className = "promo-row";
  div.innerHTML = `<input placeholder="FIRST10" aria-label="Promo code" maxlength="15" value="${escapeHtml(p.code)}">
    <input type="number" min="1" max="90" aria-label="Percent off" value="${p.percent}">
    <input type="number" min="0" step="50" aria-label="Minimum order" value="${p.min_order}">
    <select aria-label="Day">${DAYS.map(([v, n]) => `<option value="${v}"${v === p.day ? " selected" : ""}>${n}</option>`).join("")}</select>
    <label class="check-row"><input type="checkbox"${p.first_order ? " checked" : ""}> first order</label>
    <button type="button" class="row-del" aria-label="Remove promo">✕</button>`;
  div.querySelector(".row-del").onclick = () => div.remove();
  $("promos").appendChild(div);
}

function tableChip(seats = 4) {
  const span = document.createElement("span");
  span.className = "table-chip";
  span.innerHTML = `<b></b><input type="number" min="1" max="50" value="${seats}" aria-label="Seats">
    <button type="button" class="row-del" aria-label="Remove table">✕</button>`;
  span.querySelector("button").onclick = () => { span.remove(); numberTables(); };
  $("tables").appendChild(span);
  numberTables();
}
function numberTables() {
  [...$("tables").children].forEach((c, i) => { c.querySelector("b").textContent = `T${i + 1}`; });
}

async function load() {
  const res = await api(AREA, "/api/settings");
  const s = await res.json();
  if (!res.ok) { $("err").textContent = s.detail || "Could not load settings."; return; }
  $("s-name").value = s.name;
  $("s-phone").value = s.phone || "";
  $("s-wallet").value = s.wallet_number || "";
  $("s-wallet-name").value = s.wallet_name || "";
  $("s-eta").value = s.eta_options.join(", ");
  $("s-always").checked = s.always_open;
  (s.promos || []).forEach(promoRow);
  $("s-open").value = s.open_time; $("s-close").value = s.close_time;
  toggleHours();
  if (s.has_delivery) {
    $("delivery-box").hidden = false;
    $("s-free").value = s.free_km; $("s-max").value = s.max_km;
    $("s-base").value = s.base_charge; $("s-per").value = s.per_km;
    s.areas.forEach(areaRow);
  }
  if (s.has_dinein) {
    $("tables-box").hidden = false;
    s.tables.forEach(tableChip);
  }
}

function toggleHours() { $("hours-box").hidden = $("hours-note").hidden = $("s-always").checked; }
$("s-always").onchange = toggleHours;
$("add-area").onclick = () => areaRow();
$("add-promo").onclick = () => promoRow();
$("add-table").onclick = () => tableChip();

$("form").onsubmit = async e => {
  e.preventDefault();
  $("err").textContent = ""; $("ok").textContent = "";
  const body = {
    name: $("s-name").value,
    phone: $("s-phone").value.trim(),
    wallet_number: $("s-wallet").value.trim(),
    wallet_name: $("s-wallet-name").value.trim(),
    eta_options: $("s-eta").value.split(/[,\s]+/).filter(Boolean).map(Number).filter(n => n > 0),
    always_open: $("s-always").checked, open_time: $("s-open").value, close_time: $("s-close").value,
    promos: [...$("promos").children].map(r => {
      const [code, pct, min] = r.querySelectorAll("input");
      return { code: code.value.trim(), percent: Math.round(Number(pct.value || 0)), min_order: Math.round(Number(min.value || 0)),
               day: r.querySelector("select").value, first_order: r.querySelector("input[type=checkbox]").checked };
    }).filter(p => p.code),
    free_km: Number($("s-free").value || 0), max_km: Number($("s-max").value || 0),
    base_charge: Math.round(Number($("s-base").value || 0)), per_km: Math.round(Number($("s-per").value || 0)),
    areas: [...$("areas").children].map(r => {
      const [n, k] = r.querySelectorAll("input");
      return { name: n.value, km: Number(k.value || 0) };
    }).filter(a => a.name.trim()),
    tables: [...$("tables").children].map(c => Math.round(Number(c.querySelector("input").value || 0))),
  };
  $("save").disabled = true;
  try {
    const res = await api(AREA, "/api/settings", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const out = await res.json();
    if (!res.ok) { $("err").textContent = typeof out.detail === "string" ? out.detail : "Please check the values."; return; }
    $("ok").textContent = "Saved ✓";
    BUSINESS = null;
    showBusinessName();
  } catch (err) {
    $("err").textContent = "Could not save. Is the server running?";
  } finally {
    $("save").disabled = false;
  }
};

load();
