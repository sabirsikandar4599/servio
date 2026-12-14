"""
OWNER: Member 4 (Backend: tables + stock + delivery)

Ho gaya:
  - tables (2, 4, 6, 8 seat wali): sab se chhoti khaali table book karna (dine-in)
  - sold-out item ka alternative (usi category ka, milti julti price wala, jo stock mein ho)
  - low-stock alert (staff screen aur report pe)

Delivery radius (ho gaya): business ki file ke "delivery" hisse se.
  free_km tak free, us ke baad base_charge + per_km har extra km, max_km se door delivery nahi.
"""
import math

from . import database as db

def delivery():
    """Chalte business ki delivery settings (har business ki apni)."""
    return db.MENU["delivery"]


def areas():
    return {a["name"]: a["km"] for a in delivery()["areas"]}


def delivery_charge(km):
    """Distance (km) se delivery charge. None = itni door delivery nahi hoti."""
    d = delivery()
    if km > d["max_km"]:
        return None
    if km <= d["free_km"]:
        return 0
    extra_km = math.ceil(km - d["free_km"])
    return d["base_charge"] + d["per_km"] * extra_km


def find_area(text):
    """Customer ne area type kiya ho (jaise 'dha' ya 'model town') to sahi naam do."""
    t = " ".join(text.lower().split())
    for name in areas():
        if t == name.lower() or t.replace(" ", "") == name.lower().replace(" ", ""):
            return name
    return None


def is_available(item_id, quantity=1):
    return db.get_stock().get(item_id, 0) >= quantity


def reduce_stock(order):
    """Order confirm hone pe stock kam karo."""
    for line in order["items"]:
        db.change_stock(line["item_id"], -line["quantity"])


# Har table kitne log bitha sakti hai. Table number = list mein jagah (1, 2, 3 ...).
# Dukaan ki file mein "tables": [2, 2, 4, 4, 6, 8] likh kar badla ja sakta hai.
DEFAULT_TABLES = [2, 2, 4, 4, 6, 8]
LOW_STOCK = 5          # itna ya kam reh jaye to alert


def tables():
    return db.MENU.get("tables") or DEFAULT_TABLES


def book_table(people, order_id=None):
    """Sab se chhoti khaali table jis pe itne log baith sakein. Mil jaye to order pe likh do.
    Returns {"number": 3, "seats": 4} ya None (sab tables bhari hain / itni bari table nahi)."""
    busy = db.busy_tables()
    free = [(seats, n) for n, seats in enumerate(tables(), start=1) if n not in busy and seats >= people]
    if not free:
        return None
    seats, number = min(free)
    if order_id:
        db.update_order(order_id, table_no=number)
    return {"number": number, "seats": seats}


def suggest_alternative(item_id):
    """Sold-out item ki jagah: usi category ka item jo stock mein ho aur price sab se qareeb ho."""
    item = db.MENU_BY_ID.get(item_id)
    if not item:
        return None
    stock = db.get_stock()
    same = [m for m in db.MENU["items"]
            if m["id"] != item_id and m["category"] == item["category"] and stock.get(m["id"], 0) > 0]
    if not same:
        return None
    return min(same, key=lambda m: abs(m["price"] - item["price"]))["id"]


def low_stock():
    """Staff ke liye alert: jo items khatam hone wale ya khatam ho chuke hain."""
    stock = db.get_stock()
    out = []
    for m in db.MENU["items"]:
        q = stock.get(m["id"], 0)
        if q <= LOW_STOCK:
            out.append({"id": m["id"], "name": m["name"], "quantity": q, "unit": m.get("unit", "piece")})
    return sorted(out, key=lambda x: x["quantity"])
