"""
OWNER: Member 3 (Backend: order logic)

Cart, extras aur bill ka hisaab. Price hamesha business ki file / database se aata hai,
kabhi AI se nahi. Is liye bill kabhi ghalat nahi hota.

GENERIC: har item ki "unit" hoti hai: piece, pack, dozen, litre ya kg.
kg wale items ka price "per kg" hai, aur quantity 0.5, 1, 1.5 ... ho sakti hai.
"""
from . import database as db

# Har unit ke liye quantity ke buttons (item mein "qty_options" ho to wo use hote hain)
QTY_OPTIONS = {
    "piece": [1, 2, 3, 4],
    "pack": [1, 2, 3, 4],
    "dozen": [1, 2, 3],
    "litre": [1, 2, 3, 5],
    "kg": [0.5, 1, 1.5, 2, 3],
}
UNIT_SHORT = {"piece": "", "pack": "pack", "dozen": "dozen", "litre": "L", "kg": "kg"}


def rs(n):
    return f"Rs {round(n):,}"


def unit_of(item):
    return item.get("unit", "piece")


def num(q):
    """1.0 -> '1', 1.5 -> '1.5'"""
    q = float(q)
    return str(int(q)) if q.is_integer() else f"{q:g}"


def qty_text(quantity, unit):
    """Quantity ko saaf likho: '2 x', '1.5 kg', '2 dozen', '1 L'."""
    short = UNIT_SHORT.get(unit, unit)
    return f"{num(quantity)} x" if not short else f"{num(quantity)} {short}"


def price_text(item):
    """Menu ke button pe price: 'Rs 650' ya 'Rs 780/kg'."""
    unit = unit_of(item)
    per = {"kg": "/kg", "litre": "/L", "dozen": "/dozen"}.get(unit, "")
    return rs(item["price"]) + per


def qty_options(item):
    return item.get("qty_options") or QTY_OPTIONS.get(unit_of(item), [1, 2, 3, 4])


def find_size(item, size_id):
    return next((s for s in item.get("sizes", []) if s["id"] == size_id), None)


def price_label(item):
    """Menu ke button pe: 'Rs 650', 'Rs 780/kg', ya size wale item ke liye 'from Rs 800'."""
    if item.get("sizes"):
        per = {"kg": "/kg", "litre": "/L", "dozen": "/dozen"}.get(unit_of(item), "")
        return "from " + rs(min(s["price"] for s in item["sizes"])) + per
    return price_text(item)


def make_line(item_id, extra_ids, quantity, size_id=None, choice=None):
    """Ek cart line banao: item + size + flavour/cut + chuni hui extras + quantity."""
    item = db.MENU_BY_ID[item_id]
    size = find_size(item, size_id)
    base = size["price"] if size else item["price"]
    extras = [e for e in item.get("extras", []) if e["id"] in extra_ids]
    unit_price = base + sum(e["price"] for e in extras)
    details = [x for x in (size["name"] if size else None, choice) if x]
    name = item["name"] + (f" ({', '.join(details)})" if details else "")
    return {
        "item_id": item_id,
        "name": name,
        "quantity": quantity,
        "unit": unit_of(item),
        "unit_price": base,
        "extras": [{"name": e["name"], "price": e["price"]} for e in extras],
        "line_total": round(unit_price * quantity),
    }


def details_from_name(item, line_name):
    """Purane order ki line "Pizza (Large, Fajita)" se size id aur flavour wapas nikalo (reorder ke liye)."""
    inside = line_name[len(item["name"]):].strip()
    parts = [p.strip() for p in inside.strip("()").split(",") if p.strip()] if inside.startswith("(") else []
    size = next((s["id"] for s in item.get("sizes", []) if s["name"] in parts), None)
    options = item.get("choice", {}).get("options", [])
    choice = next((p for p in parts if p in options), None)
    return size, choice


def subtotal(lines):
    return sum(l["line_total"] for l in lines)


def extra_text(e):
    return f"{e['name']} +{e['price']}" if e["price"] else e["name"]


def line_text(l):
    t = f"{qty_text(l['quantity'], l.get('unit', 'piece'))} {l['name']}"
    if l["extras"]:
        t += " (" + ", ".join(extra_text(e) for e in l["extras"]) + ")"
    return f"{t}  =  {rs(l['line_total'])}"


def cart_text(lines):
    if not lines:
        return "Your cart is empty."
    return "\n".join(line_text(l) for l in lines) + f"\nSubtotal: {rs(subtotal(lines))}"


def bill_text(order):
    """Final bill. 'order' database.get_order() se aata hai."""
    out = [f"*Bill #{order.get('no', order['id'])}*"]
    out += [line_text(i) for i in order["items"]]
    out.append(f"Subtotal: {rs(order['subtotal'])}")
    if order.get("discount"):
        out.append(f"Discount ({order.get('promo_code') or 'promo'}): -{rs(order['discount'])}")
    if order["order_type"] == "delivery":
        out.append(f"Delivery: {rs(order['delivery_charge']) if order['delivery_charge'] else 'free'}")
    out.append(f"*Total: {rs(order['total'])}*")
    if order.get("payment_method"):
        out.append("Payment: " + payment_text(order))
    return "\n".join(out)


def payment_text(order):
    """'💵 Cash on delivery', '📱 JazzCash / Easypaisa · TID 123 (shop will check)', '... ✓ paid'"""
    if order.get("payment_method") == "wallet":
        t = "📱 JazzCash / Easypaisa" + (f" · TID {order['payment_ref']}" if order.get("payment_ref") else "")
    else:
        t = "💵 Cash on delivery" if order.get("order_type") == "delivery" else "💵 Pay at the counter"
    if order.get("payment_status") == "paid":
        return t + " ✓ paid"
    return t + (" (the shop will check it)" if order.get("payment_method") == "wallet" else "")


def categories():
    seen = []
    for m in db.MENU["items"]:
        if m["category"] not in seen:
            seen.append(m["category"])
    return seen
