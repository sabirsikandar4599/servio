"""
OWNER: Member 3 (Backend: order logic)

Rush time ke automatic messages. Har 30 second server khud check karta hai:
  - Staff ne 3 min tak order pe time nahi diya   -> customer: "dukaan busy hai, aap ka order line mein hai"
  - 10 min tak bhi jawab nahi                    -> customer: "Wait more" ya "Cancel order" ke buttons
  - Order confirm hua, ready time guzar gaya,
    staff ne "Ready" nahi dabaya                 -> customer: "thora late ho gaya, bas tayyar hone wala hai"
Har message ek order pe sirf ek dafa jata hai (orders.reminders mein yaad rehta hai: b, w, l).
Staff screen pe bhi yehi orders laal / "Late" nazar aate hain (kitchen.js).
"""
from datetime import datetime, timedelta

from . import database as db
from . import chat_flow

BUSY_MINUTES = 3        # itni der staff chup -> "busy" message
WAIT_MINUTES = 10       # itni der staff chup -> Wait more / Cancel
LATE_GRACE = 2          # ready time ke itne minute baad "late" message


def _btn(label, action):
    return {"label": label, "action": action, "value": ""}


def _call(order):
    """Dukaan ka phone ho to "📞 Call shop" ka button (late / busy messages ke saath)."""
    try:
        phone = db.read_business(order.get("business")).get("phone", "")
    except (KeyError, TypeError, OSError, ValueError):
        return []
    if not phone:
        return []
    out = [{"label": "📞 Call shop", "action": "call", "value": phone}]
    wa = chat_flow.whatsapp_number(phone)
    if wa:
        out.append({"label": "💬 WhatsApp", "action": "whatsapp", "value": wa})
    return out


def _minutes_since(iso, now):
    try:
        return (now - datetime.fromisoformat(iso)) / timedelta(minutes=1)
    except (TypeError, ValueError):
        return 0


def check(now=None):
    """Ek dafa saare orders dekho aur jo message banta hai bhej do. Returns kitne messages gaye."""
    now = now or datetime.now()
    sent = 0
    for o in db.orders_to_watch():
        done = o.get("reminders") or ""
        msg = None
        if o["status"] == "new":
            waited = _minutes_since(o["created_at"], now)
            if waited >= WAIT_MINUTES and "w" not in done:
                msg, flag = (f"Sorry, the shop has not seen your order #{o['no']} yet. It is very busy right now. "
                             "Would you like to wait a little more, or cancel the order?",
                             [_btn("Wait more", "waitmore"), _btn("Cancel order", "cancelwait")] + _call(o)), "bw"
            elif waited >= BUSY_MINUTES and "b" not in done:
                msg, flag = (f"The shop is busy right now. Your order #{o['no']} is in the queue and they will "
                             "reply soon. Thank you for waiting 🙏", _call(o)), "b"
        elif o["status"] == "confirmed" and o.get("eta_minutes") and "l" not in done:
            if _minutes_since(o.get("confirmed_at") or o["created_at"], now) >= o["eta_minutes"] + LATE_GRACE:
                msg, flag = (f"Your order #{o['no']} is taking a little longer than expected. "
                             "It is almost ready, thank you for your patience 🙏", _call(o)), "l"
        if msg:
            db.add_message(o["session_id"], "bot", msg[0], msg[1])
            db.update_order(o["id"], reminders="".join(sorted(set(done + flag))))
            sent += 1
    return sent
