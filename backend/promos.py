"""
OWNER: Member 3 (Backend: order logic)

Deals / promo codes. Owner Settings page se banata hai, dukaan ki file mein "promos" mein save hote hain:
  {"code": "FIRST10", "percent": 10, "min_order": 0, "first_order": true, "day": ""}
  - percent:     kitna % off (sirf items pe, delivery charge pe nahi)
  - min_order:   kam az kam itne ka order ho (Rs)
  - first_order: sirf naye customer ka pehla order
  - day:         "" = har din, warna "mon" ... "sun" (jaise Friday deal)
Customer chat mein code likhta hai (jaise "FIRST10" ya "promo FIRST10"), order pe discount lag jata hai.
"""
import re
from datetime import datetime

from . import database as db

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_NAMES = {"mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday", "fri": "Friday",
             "sat": "Saturday", "sun": "Sunday"}


def all_promos():
    return db.MENU.get("promos") or []


def find(code):
    code = (code or "").strip().upper()
    return next((p for p in all_promos() if p["code"] == code), None)


def match(text):
    """Customer ne promo code likha? 'FIRST10', 'promo first10', 'code FIRST10' -> 'FIRST10'."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    if words and words[0] in ("promo", "code", "coupon", "voucher"):
        words = words[1:]
    if len(words) == 1 and find(words[0]):
        return words[0].upper()
    return None


def problem(p, user_id, subtotal, now=None):
    """Promo is order pe nahi lagti to wajah, warna None."""
    now = now or datetime.now()
    if p.get("day") and DAYS[now.weekday()] != p["day"]:
        return f"{p['code']} only works on {DAY_NAMES[p['day']]}."
    if p.get("first_order") and user_id and db.customer_orders(user_id, 1, ("confirmed", "ready")):
        return f"{p['code']} is only for your first order."
    if subtotal and subtotal < (p.get("min_order") or 0):
        return f"{p['code']} needs an order of at least Rs {p['min_order']:,}."
    return None


def discount(p, subtotal):
    return round(subtotal * p["percent"] / 100)


def today_deals(user_id=None):
    """Greeting mein dikhane ke liye: aaj chalne wali deals."""
    out = []
    for p in all_promos():
        if problem(p, user_id, 0) is None:
            extra = " on your first order" if p.get("first_order") else ""
            mn = f" (orders over Rs {p['min_order']:,})" if p.get("min_order") else ""
            out.append(f"🎁 Use code *{p['code']}* for {p['percent']}% off{extra}{mn}")
    return out[:2]
