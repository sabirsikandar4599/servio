// OWNER: Member 7 (Frontend: menu & prices)
// Owner / manager yahan se items add, edit aur delete karte hain. Prices dukaan ki file mein save hoti hain,
// is liye chatbot aur bill foran nayi price use karte hain. Stock database mein hai.

const AREA = "staff";
setupStaffPage(["kitchen", "manager", "admin"]);
const STAFF_ONLY = getRole(AREA) === "kitchen";      // staff: sirf dekhe aur stock badle (sold out); price nahi
showBusinessName();

const $ = id => document.getElementById(id);
const rs = n => "Rs " + Math.round(Number(n)).toLocaleString();
function escapeHtml(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
const PER = { kg: "/kg", litre: "/L", dozen: "/dozen" };

let items = [];
let BIZ_TYPE = "general";
loadBusiness().then(b => { BIZ_TYPE = b.type || "general"; draw(); });
let editing = null;          // jis item ko badal rahe hain (naye ke liye null)

async function load() {
  items = await (await api(AREA, "/api/menu")).json();
  $("cats").innerHTML = [...new Set(items.map(i => i.category))].map(c => `<option value="${escapeHtml(c)}">`).join("");
  draw();
}

function priceText(i) {
  if (i.sizes && i.sizes.length) return i.sizes.map(s => `${escapeHtml(s.name)} ${rs(s.price)}`).join("<br>");
  return rs(i.price) + (PER[i.unit] || "");
}

function draw() {
  const q = $("search").value.trim().toLowerCase();
  const list = items.filter(i => !q || i.name.toLowerCase().includes(q) || i.category.toLowerCase().includes(q));
  $("rows").innerHTML = list.length ? list.map(i => `
    <tr>
      <td><span class="ph-thumb" style="background-image:url('${itemPhoto(i, BIZ_TYPE, 120)}')"></span><strong>${escapeHtml(i.name)}</strong>${i.photo ? ' <span class="pill">own photo</span>' : ""}</td>
      <td>${escapeHtml(i.category)}</td>
      <td>${escapeHtml(i.unit || "piece")}</td>
      <td class="num">${priceText(i)}</td>
      <td class="num">${i.stock > 0 ? qtyText(i.stock, i.unit).replace("×", "") : '<span class="pill warn">sold out</span>'}</td>
      <td class="num"><button type="button" class="link-btn" data-edit="${escapeHtml(i.id)}">${STAFF_ONLY ? "Stock" : "Edit"}</button>
        ${STAFF_ONLY ? "" : `<button type="button" class="link-btn danger" data-del="${escapeHtml(i.id)}">Delete</button>`}</td>
    </tr>`).join("") : `<tr><td colspan="6">${q ? "No items match your search." : "No items yet."}</td></tr>`;
}

// ---------- add / edit dialog ----------
function sizeRow(s = { name: "", price: "" }) {
  const div = document.createElement("div");
  div.className = "size-row";
  div.innerHTML = `<input placeholder="Size (e.g. Small)" aria-label="Size name" value="${escapeHtml(s.name)}">
    <input type="number" min="1" step="1" placeholder="Price" aria-label="Size price" value="${s.price}">
    <button type="button" class="row-del" aria-label="Remove size">✕</button>`;
  div.querySelector("button").onclick = () => { div.remove(); toggleOnePrice(); };
  $("sizes").appendChild(div);
  toggleOnePrice();
}
function toggleOnePrice() { $("one-price").hidden = $("sizes").children.length > 0; }

function openDialog(item) {
  editing = item;
  $("dlg-title").textContent = item ? `Edit ${item.name}` : "Add item";
  $("f-name").value = item ? item.name : "";
  $("f-category").value = item ? item.category : (items[0] ? items[0].category : "Menu");
  $("f-unit").value = item ? (item.unit || "piece") : "piece";
  $("f-stock").value = item ? item.stock : 50;
  $("f-price").value = item && !(item.sizes && item.sizes.length) ? item.price : "";
  $("sizes").innerHTML = "";
  (item && item.sizes || []).forEach(sizeRow);
  toggleOnePrice();
  showPhoto(item);
  $("dlg-error").textContent = "";
  // Staff: sirf stock. Baaqi sab band.
  ["f-name", "f-category", "f-unit", "f-price"].forEach(id => { $(id).disabled = STAFF_ONLY; });
  $("sizes-box").hidden = STAFF_ONLY || false;
  $("dlg").showModal();
  (STAFF_ONLY ? $("f-stock") : $("f-name")).focus();
}

// ---------- item ki photo (owner apni photo laga sakta hai) ----------
function showPhoto(item) {
  $("ph-prev").style.backgroundImage = item ? `url('${itemPhoto(item, BIZ_TYPE, 300)}')` : "none";
  $("ph-pick").hidden = !item || STAFF_ONLY;          // staff photo nahi badal sakta (sirf owner / manager)
  $("ph-del").hidden = !(item && item.photo) || STAFF_ONLY;
  $("ph-note").textContent = !item ? "Save the item first, then you can add its photo."
    : STAFF_ONLY ? "Only the owner or manager can change the photo."
    : item.photo ? "This is your own photo. Customers see it on your page and in the menu."
    : "This is a sample photo. Upload your own real photo so customers see exactly what they get.";
}

// Photo ko browser mein hi chhota karo (900px, JPG) taake upload jaldi ho
function shrink(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const k = Math.min(1, 900 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(img.src);
      resolve(c.toDataURL("image/jpeg", 0.82));
    };
    img.onerror = () => reject(new Error("This file is not a photo."));
    img.src = URL.createObjectURL(file);
  });
}

$("f-photo").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file || !editing) return;
  $("ph-note").textContent = "Uploading…";
  try {
    const res = await api(AREA, `/api/menu/items/${encodeURIComponent(editing.id)}/photo`,
      { method: "POST", body: JSON.stringify({ data: await shrink(file) }) });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Could not upload.");
    editing.photo = data.photo;
    showPhoto(editing);
    draw();
  } catch (err) { $("ph-note").textContent = err.message; }
};

$("ph-del").onclick = async () => {
  if (!editing) return;
  const res = await api(AREA, `/api/menu/items/${encodeURIComponent(editing.id)}/photo`, { method: "DELETE" });
  if (res.ok) { delete editing.photo; showPhoto(editing); draw(); }
};

$("add").onclick = () => openDialog(null);
$("add-size").onclick = () => { if (!$("sizes").children.length) { sizeRow(); } sizeRow(); };
$("cancel").onclick = () => $("dlg").close();
$("search").oninput = draw;

$("rows").onclick = async e => {
  const ed = e.target.closest("[data-edit]"), del = e.target.closest("[data-del]");
  if (ed) openDialog(items.find(i => i.id === ed.dataset.edit));
  if (del) {
    const item = items.find(i => i.id === del.dataset.del);
    if (!confirm(`Delete ${item.name}? Customers will not see it any more.`)) return;
    const res = await api(AREA, `/api/menu/items/${encodeURIComponent(item.id)}`, { method: "DELETE" });
    const data = await res.json();
    $("page-error").textContent = res.ok ? "" : (data.detail || "Could not delete.");
    load();
  }
};

$("form").onsubmit = async e => {
  e.preventDefault();
  const sizes = [...$("sizes").children].map(r => {
    const [n, p] = r.querySelectorAll("input");
    return { name: n.value.trim(), price: Number(p.value) };
  }).filter(s => s.name || s.price);
  const body = { name: $("f-name").value.trim(), category: $("f-category").value.trim(), unit: $("f-unit").value,
                 price: Number($("f-price").value) || 0, stock: Number($("f-stock").value) || 0, sizes };
  if (STAFF_ONLY) {                                   // staff: sirf stock save
    $("save").disabled = true;
    const r = await api(AREA, `/api/menu/items/${encodeURIComponent(editing.id)}/stock`,
                        { method: "POST", body: JSON.stringify({ stock: body.stock }) });
    $("save").disabled = false;
    if (!r.ok) { $("dlg-error").textContent = (await r.json()).detail || "Could not save."; return; }
    $("dlg").close();
    load();
    return;
  }
  if (!body.name) { $("dlg-error").textContent = "Please write the item name."; return; }
  if (sizes.some(s => !s.name || !(s.price > 0))) { $("dlg-error").textContent = "Every size needs a name and a price."; return; }
  $("save").disabled = true;
  const url = editing ? `/api/menu/items/${encodeURIComponent(editing.id)}` : "/api/menu/items";
  const res = await api(AREA, url, { method: editing ? "PUT" : "POST", body: JSON.stringify(body) });
  const data = await res.json();
  $("save").disabled = false;
  if (!res.ok) { $("dlg-error").textContent = data.detail || "Could not save."; return; }
  $("dlg").close();
  load();
};

// Staff: "Add item" aur Delete nahi, sirf stock
if (STAFF_ONLY) {
  $("add").style.display = "none";
  document.querySelector(".menu-admin > p.muted").textContent =
    "You can see prices and change stock (set 0 when an item is finished). Only the owner or manager can change prices.";
}
load();
