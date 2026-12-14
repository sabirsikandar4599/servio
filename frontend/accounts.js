// OWNER: Member 5 (Frontend: login + accounts)
// Manager: kitchen staff dekhe aur banaye.
// Admin: saara staff dekhe, kitchen staff aur managers banaye, kisi ka account band/chalu kare.

const AREA = "staff";
setupStaffPage(["manager", "admin"]);

const isAdmin = getRole(AREA) === "admin";
function escapeHtml(s) { return String(s ?? "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

// Kaun kaunse role bana sakta hai
// "kitchen" role ka naam dukaan ke hisaab se: restaurant mein "Kitchen staff", flower shop mein "Order desk staff"
let staffName = "Kitchen";
const roleName = r => r === "kitchen" ? `${staffName} staff` : r === "rider" ? "Delivery boy (rider)" : r === "manager" ? "Manager" : r === "admin" ? "Owner / admin" : r;
const roleSelect = document.getElementById("role");
function drawRoles() {
  roleSelect.innerHTML = (isAdmin ? ["kitchen", "rider", "manager"] : ["kitchen", "rider"])
    .map(r => `<option value="${r}">${roleName(r)}</option>`).join("");
}
drawRoles();
if (SHOP) loadBusiness().then(b => { staffName = b.labels.staff_screen; drawRoles(); load(); });

async function load() {
  const users = await (await api(AREA, "/api/accounts")).json();
  document.getElementById("rows").innerHTML = users.map(u => {
    const action = isAdmin && u.role !== "admin"
      ? `<button type="button" class="small-btn" data-id="${u.id}" data-active="${u.active ? 0 : 1}">${u.active ? "Turn off" : "Turn on"}</button>`
      : "";
    return `<tr class="${u.active ? "" : "off"}"><td>${escapeHtml(u.name)}</td><td>${escapeHtml(u.username)}</td>
      <td>${escapeHtml(roleName(u.role))}</td><td>${u.active ? "Active" : "Turned off"}</td>
      <td>${escapeHtml(u.created_at.slice(0, 10))}</td><td>${action}</td></tr>`;
  }).join("") || `<tr><td colspan="6">No accounts yet.</td></tr>`;
}

document.getElementById("rows").addEventListener("click", async e => {
  const b = e.target.closest("button[data-id]");
  if (!b) return;
  const res = await api(AREA, `/api/accounts/${b.dataset.id}/active`, {
    method: "POST", body: JSON.stringify({ active: b.dataset.active === "1" }),
  });
  if (!res.ok) document.getElementById("error").textContent = (await res.json()).detail;
  load();
});

document.getElementById("form").onsubmit = async e => {
  e.preventDefault();
  const error = document.getElementById("error");
  error.textContent = "";
  const res = await api(AREA, "/api/accounts", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("name").value,
      username: document.getElementById("username").value,
      password: document.getElementById("password").value,
      role: roleSelect.value,
    }),
  });
  if (!res.ok) { error.textContent = (await res.json()).detail || "Could not add the account."; return; }
  e.target.reset();
  load();
};

load();
