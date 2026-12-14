// OWNER: Lead + Member 8. Owner ki dukaan ka setup: menu likho -> loading -> preview -> account -> live.
const $ = id => document.getElementById(id);
const UNITS = ["piece", "pack", "dozen", "litre", "kg"];
let shopType = "other";
let items = [];

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function show(id) {
  ["step-shop", "step-load", "step-preview", "step-account", "step-done"].forEach(s => { $(s).hidden = s !== id; });
  window.scrollTo(0, 0);
}
const wait = ms => new Promise(r => setTimeout(r, ms));

// ---------- Step 1 -> loading -> preview ----------
$("read").onclick = async () => {
  $("error1").textContent = "";
  const body = { shop_name: $("shop").value.trim(), business_type: $("type").value, menu_text: $("menu").value };
  if (body.shop_name.length < 2) { $("error1").textContent = "Please enter your shop name."; return; }
  if (body.menu_text.trim().length < 3) { $("error1").textContent = "Please write your menu or products."; return; }

  show("step-load");
  const steps = [...$("load-steps").children];
  steps.forEach(li => li.className = "");
  const request = fetch("/api/setup/read", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  for (const li of steps) {                // har step thori der "chalta" nazar aaye
    li.className = "doing";
    await wait(650);
    li.className = "done";
  }
  let res;
  try { res = await request; } catch (e) { res = null; }
  const data = res ? await res.json() : { detail: "Could not reach the server." };
  if (!res || !res.ok) { show("step-shop"); $("error1").textContent = data.detail || "Something went wrong."; return; }

  shopType = data.type;
  items = data.items;
  $("preview-note").textContent = `We found ${items.length} items for your ${data.title.toLowerCase()}` +
    (data.used_ai ? " using AI." : ".") + " Fix anything that is wrong, then continue.";
  drawRows();
  show("step-preview");
};

// ---------- Step 2: preview table (editable) ----------
function drawRows() {
  $("rows").innerHTML = items.map((it, i) => `
    <tr data-i="${i}">
      <td><input data-f="name" value="${esc(it.name)}" aria-label="Item name"></td>
      <td><input data-f="category" value="${esc(it.category)}" aria-label="Category"></td>
      <td><select data-f="unit" aria-label="Unit">${UNITS.map(u => `<option${u === it.unit ? " selected" : ""}>${u}</option>`).join("")}</select></td>
      <td class="num">${it.sizes && it.sizes.length
        ? `<small class="sizes">${it.sizes.map(s => `${esc(s.name)} ${s.price}`).join(" · ")}</small>`
        : `<input data-f="price" type="number" min="1" value="${it.price}" aria-label="Price">`}</td>
      <td><button type="button" class="row-del" data-del="${i}" aria-label="Remove item">✕</button></td>
    </tr>`).join("");
}

$("rows").addEventListener("input", e => {
  const tr = e.target.closest("tr"); const f = e.target.dataset.f;
  if (!tr || !f) return;
  const it = items[+tr.dataset.i];
  it[f] = f === "price" ? Math.round(+e.target.value || 0) : e.target.value;
});
$("rows").addEventListener("click", e => {
  const b = e.target.closest("[data-del]");
  if (!b) return;
  items.splice(+b.dataset.del, 1);
  drawRows();
});
$("add-row").onclick = () => {
  items.push({ name: "", category: items.length ? items[items.length - 1].category : "Menu", unit: "piece", price: 0 });
  drawRows();
  $("rows").lastElementChild.querySelector("input").focus();
};
$("back1").onclick = () => show("step-shop");
$("to-account").onclick = () => {
  items = items.filter(it => it.name.trim() && (it.price > 0 || (it.sizes && it.sizes.length)));
  if (!items.length) { drawRows(); return; }
  show("step-account");
};
$("back2").onclick = () => { drawRows(); show("step-preview"); };

// ---------- Step 3: account -> launch ----------
$("launch").onclick = async () => {
  $("error3").textContent = "";
  const btn = $("launch");
  btn.disabled = true; btn.textContent = "Launching…";
  const body = { owner_name: $("owner").value.trim(), email: $("email").value.trim(), password: $("password").value,
                 shop_name: $("shop").value.trim(), business_type: shopType, items };
  const res = await fetch("/api/setup/launch", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  btn.disabled = false; btn.textContent = "Launch my chatbot";
  if (!res.ok) { $("error3").textContent = data.detail || "Could not launch."; return; }

  saveLogin("staff", data, data.link.split("/")[2]);   // owner ab apni dukaan ki staff screens khol sakta hai
  $("done-title").textContent = `${body.shop_name} is live!`;
  $("done-text").textContent = `${data.items} items are ready. Customers can now order from your chatbot, and new orders will appear on your staff screen.`;
  $("link").value = location.origin + data.link;
  $("go-staff").href = data.link + "kitchen";
  $("go-shop").href = data.link;
  $("go-report").href = data.link + "report";
  show("step-done");
};
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText($("link").value); $("copy").textContent = "Copied"; }
  catch (e) { $("link").select(); }
};
