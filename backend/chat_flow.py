"""
OWNER: Member 3 (Backend: order logic)

Chatbot ka dimagh: har customer ka ek "state" hota hai, aur button ya message
ke hisaab se bot agla step decide karta hai.

GENERIC: koi naam ya option yahan "hard-code" nahi. Business ka naam, "menu" ya "products",
units (kg, dozen...), order types (Dine-in, Pickup...) sab business ki file se aate hain.

States:
  START -> CHOOSING (menu, items, extras, quantity) -> WAITING_KITCHEN -> QUOTED
        -> ORDER_TYPE -> (PEOPLE / AREA -> ADDRESS -> PHONE) -> DONE
"""
import re
from datetime import datetime

from . import ai
from . import database as db
from . import orders
from . import promos
from . import tables_stock as ts

GREETINGS = {"hi", "hello", "hey", "salam", "aoa", "assalam o alaikum", "assalamualaikum", "start"}


def btn(label, action, value=""):
    return {"label": label, "action": action, "value": value}


def menu_btn():
    """'Show menu' (restaurant) ya 'Show products' (dukaan)."""
    return btn(f"Show {db.MENU['labels']['catalog']}", "menu")


def order_types():
    return db.MENU["order_types"]


def type_label(type_id):
    return next((t["label"] for t in order_types() if t["id"] == type_id), type_id)


def reply(text, buttons=None):
    return {"text": text, "buttons": buttons or []}


def shop_phone():
    """Owner ne Settings mein dukaan ka phone diya ho to woh, warna khali."""
    return db.MENU.get("phone", "")


def whatsapp_number(phone):
    """WhatsApp sirf mobile number pe: 03001234567 / +923001234567 -> 923001234567. Landline (042...) -> ''"""
    p = (phone or "").lstrip("+")
    if p.startswith("03") and len(p) == 11:
        return "92" + p[1:]
    if p.startswith("923") and len(p) == 12:
        return p
    return ""


def call_button():
    """"📞 Call shop" (phone dial) aur mobile number ho to "💬 WhatsApp" (laptop pe bhi chalta hai). chat.js kholta hai."""
    if not shop_phone():
        return []
    out = [btn("📞 Call shop", "call", shop_phone())]
    if whatsapp_number(shop_phone()):
        out.append(btn("💬 WhatsApp", "whatsapp", whatsapp_number(shop_phone())))
    return out


CALL_WORDS = {"call", "phone", "contact", "rabta", "fon", "helpline"}


def menu_words():
    """Menu ke items ke words: mobile shop pe "phone cover" order hai, call nahi."""
    return {w for m in db.MENU["items"] for w in ai.words(f"{m['name']} {m.get('category', '')}".lower())}


def cart_buttons():
    return [btn("Add more", "menu"), btn("Place order", "place"), btn("Clear cart", "clear")]


def handle(s, action=None, value="", text=""):
    """Ek customer input ka jawab do. Returns list of bot replies."""
    d = s["data"]
    d.setdefault("cart", [])
    state = s["state"]

    # ---------- free text (typing) ----------
    if text and not action:
        text = ai.romanize(text)                      # voice "اردو": Urdu likhai -> Roman (Role 9)
        t = text.strip().lower()
        if state == "ADDRESS":
            link = map_link_from(text)
            if link:                                  # customer ne Google Maps ka link paste kiya
                return save_location(s, link)
            return finish_delivery(s, text.strip())
        if state == "PHONE":
            return save_phone(s, text.strip())
        if state == "PAYMENT_REF":
            return save_payment_ref(s, text.strip())
        if state == "PAYMENT":
            tl = text.lower()
            if any(w in tl for w in ("jazz", "easy", "wallet", "online", "transfer")):
                return choose_payment(s, "wallet")
            if any(w in tl for w in ("cash", "naqad", "counter", "cod")):
                return choose_payment(s, "cash")
            return [reply("Please choose how you will pay:", ask_payment(s)[0]["buttons"])]
        if state == "AREA":
            area = ts.find_area(text)
            if area:
                return choose_area(s, area)
            return [ask_area("Sorry, I don't know that area. Please choose from the list:")]
        tw = set(ai.words(t))
        cur = d.get("current")
        if state in ("START", "CHOOSING") and cur and cur.get("item_id") in db.MENU_BY_ID:
            typed = typed_answer(db.MENU_BY_ID[cur["item_id"]], cur, t)   # bot ne size / quantity poocha tha
            if typed:
                action, value = typed
        busy = state in ("WAITING_KITCHEN", "QUOTED", "ORDER_TYPE", "PEOPLE")
        if action:
            pass
        elif d.get("order_id") and (tw & {"where", "kahan", "kahaan", "kidhar", "status", "track"}
                                    or "kitna time" in t or "kitni der" in t or "kab aaye" in t or "kab aye" in t):
            action = "status"                              # "Where is my order?"
        elif (tw & CALL_WORDS) - menu_words() or any(p in t for p in ("shop number", "your number", "aap ka number", "apka number",
                                                    "number do", "number dein", "number de do", "baat karni")):
            action = "contact"                             # "call", "shop ka number do" -> dukaan ka phone
        elif state == "WAITING_KITCHEN" and tw & {"change", "badal", "badalna", "badlo", "edit", "tabdeel"}:
            action = "change"
        elif state in ("START", "CHOOSING", "DONE") and (tw & {"reorder"} or "same again" in t or "last order" in t
                                                         or "pichla order" in t or "wohi order" in t or "wahi order" in t):
            action = "reorder"
        elif state in ("START", "CHOOSING", "DONE") and promos.match(t):
            action, value = "promo", promos.match(t)          # customer ne promo code likha
        elif t in GREETINGS:
            action = "greet"
        elif ("menu" in t or "product" in t or t in ("list", "rates", "rate list")
              or t in ("add more", "more", "aur", "aur chahiye", "kuch aur", "aur kuch") or tw == {"add", "more"}):
            action = "menu"
        elif state in ("START", "CHOOSING") and typed_category(t):
            action, value = "cat", typed_category(t)      # "gifts" likha -> Gifts category kholo
        elif state == "QUOTED" and tw & ai.YES:
            action = "confirm"
        elif state == "QUOTED" and tw & ai.NO:
            action = "cancel"
        elif state == "ORDER_TYPE" and typed_type(t):
            action, value = "type", typed_type(t)
        elif state == "PEOPLE" and re.search(r"\d+", t):
            action, value = "people", re.search(r"\d+", t).group(0)
        elif state == "WAITING_KITCHEN":
            return [reply("Your order is with the team. They will tell us the time in a moment...")]
        elif state == "DONE" and tw & {"new", "naya", "nya", "dobara", "again"}:
            action = "new"
        elif d["cart"] and (tw & {"place", "confirm", "bas", "done", "checkout"} or "order kar" in t or "order kr" in t):
            action = "place"
        elif tw & {"clear", "empty", "khali"}:
            action = "clear"
        elif busy:
            return [reply("Please use the buttons to continue.")]
        else:
            understood = ai.understand(text)          # Stage 3 (Member 8): Roman Urdu / English typing
            if understood is None:
                return [reply("Sorry, I could not find that item. Please check the spelling or use the menu.",
                              [menu_btn()])]
            s["state"] = "CHOOSING"
            d["pending"] = understood["items"]
            d.pop("current", None)
            if understood.get("options") and not understood["items"]:
                return [reply("Which one would you like?",
                              [btn(f"{db.MENU_BY_ID[i]['name']} · {orders.price_label(db.MENU_BY_ID[i])}", "item", i)
                               for i in understood["options"] if i in db.MENU_BY_ID] + [menu_btn()])]
            note = ""
            if understood["missing"]:
                note = "I could not find: " + ", ".join(understood["missing"]) + "\n"
            out = add_pending(s, note)
            if understood.get("options") and not d.get("current"):     # baaki items add, ek pe "Which one?"
                out.append(reply("And which one of these did you mean?",
                                 [btn(f"{db.MENU_BY_ID[i]['name']} · {orders.price_label(db.MENU_BY_ID[i])}", "item", i)
                                  for i in understood["options"] if i in db.MENU_BY_ID]))
            return out

    # ---------- buttons ----------
    if action in (None, "greet") or state == "START" and action not in ("menu", "cat", "item", "reorder", "status", "contact", "quickadd", "remove"):
        s["state"] = "CHOOSING"
        name = d.get("name")
        hello = f"Assalam o alaikum {name}!" if name else "Assalam o alaikum!"
        closed = closed_text()
        if closed:
            return [reply(f"{hello} Welcome to {db.MENU['name']}. {closed} You can still look at the "
                          f"{db.MENU['labels']['catalog']}.", start_buttons(d))]
        deals = promos.today_deals(d.get("user_id"))
        deal_text = ("\n" + "\n".join(deals)) if deals else ""
        return [reply(f"{hello} Welcome to {db.MENU['name']}. What would you like to order? "
                      f"You can type it, or tap the buttons.{deal_text}", start_buttons(d))]

    if action == "menu":
        if state in ("WAITING_KITCHEN", "QUOTED", "ORDER_TYPE", "PEOPLE", "AREA", "ADDRESS", "PHONE"):
            return [reply("Your current order is still in progress. You can start a new order after it is done.")]
        s["state"] = "CHOOSING"
        return [reply("Please choose a category:", [btn(c, "cat", c) for c in orders.categories()])]

    if action == "cat":
        stock = db.get_stock()
        buttons = []
        for m in db.MENU["items"]:
            if m["category"] == value:
                if stock.get(m["id"], 0) > 0:
                    buttons.append(btn(f"{m['name']} · {orders.price_label(m)}", "item", m["id"]))
                else:
                    buttons.append(btn(f"{m['name']} (sold out)", "soldout", m["id"]))
        buttons.append(btn("Back", "menu"))
        return [reply(f"{value}:", buttons)]

    # Business badal gaya ho aur customer ke paas purana button ho
    if action in ("soldout", "item") and value not in db.MENU_BY_ID:
        return [reply("Sorry, that item is not available any more. Please choose again.", [menu_btn()])]

    if action == "soldout":
        alt = ts.suggest_alternative(value)           # Stage 2 (Member 4)
        name = db.MENU_BY_ID[value]["name"]
        if alt:
            a = db.MENU_BY_ID[alt]
            return [reply(f"Sorry, {name} is sold out. How about {a['name']}?",
                          [btn(f"{a['name']} · {orders.price_label(a)}", "item", alt), btn("Back", "menu")])]
        return [reply(f"Sorry, {name} is sold out right now. Please choose something else.", [menu_btn()])]

    if action == "item":
        item = db.MENU_BY_ID[value]
        d["current"] = {"item_id": value, "extras": [], "size": None, "choice": None}
        return [next_step(item, d["current"])]

    if action == "size":
        cur = d.get("current")
        if not cur or cur["item_id"] not in db.MENU_BY_ID:
            return [reply("Please choose an item first.", [menu_btn()])]
        item = db.MENU_BY_ID[cur["item_id"]]
        if not orders.find_size(item, value):
            return [ask_size(item)]
        cur["size"] = value
        if cur.get("qty"):                            # type kiye hue order ka item: quantity pehle se pata hai
            return add_pending(s)
        return [next_step(item, cur)]

    if action == "choice":
        cur = d.get("current")
        if not cur or cur["item_id"] not in db.MENU_BY_ID:
            return [reply("Please choose an item first.", [menu_btn()])]
        item = db.MENU_BY_ID[cur["item_id"]]
        if value not in item.get("choice", {}).get("options", []):
            return [ask_choice(item)]
        cur["choice"] = value
        if cur.get("qty"):                            # type kiye hue order ka item: quantity pehle se pata hai
            return add_pending(s)
        return [next_step(item, cur)]

    if action == "extra":
        cur = d.get("current")
        if not cur or cur["item_id"] not in db.MENU_BY_ID:
            return [reply("Please choose an item first.", [menu_btn()])]
        item = db.MENU_BY_ID[cur["item_id"]]
        if value == "done":
            return [ask_quantity(item)]
        if value not in cur["extras"]:
            cur["extras"].append(value)
        return [ask_extras(item, cur["extras"])]

    if action == "qty":
        cur = d.pop("current", None)
        if not cur or cur["item_id"] not in db.MENU_BY_ID:
            return [reply("Please choose an item first.", [menu_btn()])]
        try:
            qty = float(value)
        except ValueError:
            return [reply("Please choose a quantity from the buttons.", [menu_btn()])]
        if qty <= 0 or qty > 50:
            return [reply("Please choose a quantity from the buttons.", [menu_btn()])]
        if not ts.is_available(cur["item_id"], qty):
            return [reply("Sorry, we don't have that many left. Please choose a smaller quantity.", [menu_btn()])]
        d["cart"].append(orders.make_line(cur["item_id"], cur["extras"], qty, cur.get("size"), cur.get("choice")))
        return [reply("Added to your order:\n" + orders.cart_text(d["cart"]), cart_buttons())]

    if action == "clear":
        d["cart"] = []
        return [reply("Your cart is now empty.", [menu_btn()])]

    if action == "quickadd":                          # "People also buy" / cart panel: 1 item seedha cart mein
        if state not in ("START", "CHOOSING", "DONE") or value not in db.MENU_BY_ID:
            return [reply("You can add items before placing the order.", [menu_btn()])]
        s["state"] = "CHOOSING"
        d["pending"] = [{"item_id": value, "quantity": 1}]
        d.pop("current", None)
        return add_pending(s)

    if action == "remove":                            # cart panel ka ✕: ek line hatao
        if state not in ("START", "CHOOSING"):
            return [reply("Your order is already sent. Use Change order to edit it.")]
        try:
            line = d["cart"].pop(int(value))
        except (ValueError, IndexError):
            return [reply("That item is not in your cart any more.", cart_buttons() if d["cart"] else [menu_btn()])]
        if not d["cart"]:
            return [reply(f"Removed {line['name']}. Your cart is now empty.", [menu_btn()])]
        return [reply(f"Removed {line['name']}.\nYour order:\n" + orders.cart_text(d["cart"]), cart_buttons())]

    if action == "place":
        if not d["cart"]:
            return [reply("Your cart is empty. Please add something first.", [menu_btn()])]
        if closed_text():                             # dukaan band: order nahi jata, cart wahin rehta hai
            return [reply(closed_text() + " Your cart is saved, please place the order when we are open.",
                          [menu_btn()])]
        oid = db.create_order(s["session_id"], d["cart"], orders.subtotal(d["cart"]),
                              user_id=d.get("user_id"), customer_name=d.get("name"))
        promo_note = ""
        if d.get("promo"):
            sub = orders.subtotal(d["cart"])
            p = promos.find(d["promo"])
            why = promos.problem(p, d.get("user_id"), sub) if p else "that promo code has ended."
            if why:
                promo_note = f"(Promo not applied: {why})\n"
                d.pop("promo", None)
            else:
                off = promos.discount(p, sub)
                db.update_order(oid, discount=off, promo_code=p["code"], total=sub - off)
                promo_note = f"🎁 {p['code']}: Rs {off:,} off!\n"
        d["placed_promo"] = d.pop("promo", None)
        if d.get("phone"):
            db.update_order(oid, phone=d["phone"])
        d.update(placed_cart=d["cart"], cart=[], order_id=oid, placed_at=db.now())
        s["state"] = "WAITING_KITCHEN"
        staff = db.MENU["labels"].get("staff_team", db.MENU["labels"]["staff_screen"].lower())
        return [reply(promo_note + f"Order #{db.get_order(oid)['no']} has been sent to the {staff}. They will tell us the time in a moment...\n"
                      f"Want to change something? You can change it in the next {CHANGE_MINUTES} minutes.",
                      [btn("Change order", "change")])]

    if action == "confirm" and state == "QUOTED":
        order = db.get_order(d["order_id"])
        db.update_order(order["id"], status="confirmed", confirmed_at=db.now())
        ts.reduce_stock(order)
        s["state"] = "ORDER_TYPE"
        return [reply("Order confirmed! How would you like to receive it?",
                      [btn(t["label"], "type", t["id"]) for t in order_types()])]

    if action == "cancel" and state == "QUOTED":
        db.update_order(d["order_id"], status="cancelled")
        d.pop("order_id", None)
        s["state"] = "CHOOSING"
        return [reply("Your order has been cancelled.", [menu_btn()])]

    if action == "type" and state == "ORDER_TYPE":
        if value not in [t["id"] for t in order_types()]:
            return [reply("Please choose one of these:", [btn(t["label"], "type", t["id"]) for t in order_types()])]
        db.update_order(d["order_id"], order_type=value)
        if value == "dine-in":
            s["state"] = "PEOPLE"
            return [reply("How many people are coming?",
                          [btn("1–2", "people", "2"), btn("3–4", "people", "4"), btn("5–6", "people", "6"),
                           btn("7+", "people", "8")])]
        if value == "delivery":
            s["state"] = "AREA"
            return [ask_area("Which area should we deliver to?")]
        return finish(s, "We will send you a message when your order is ready to collect.")

    if action == "location" and state == "ADDRESS":
        m = re.fullmatch(r"(-?\d{1,2}\.\d+),(-?\d{1,3}\.\d+)", value)
        if not m:
            return [reply("Could not get your location. Please type your address instead.")]
        return save_location(s, f"https://www.google.com/maps?q={m.group(1)},{m.group(2)}")

    if action == "area" and state == "AREA":
        if value not in ts.areas():
            return [ask_area("Please choose your area from the list:")]
        return choose_area(s, value)

    if action == "people" and state == "PEOPLE":
        db.update_order(d["order_id"], people=int(value))
        table = ts.book_table(int(value), d["order_id"])          # Role 4: sab se chhoti khaali table
        note = (f"Table {table['number']} ({table['seats']} seats) is booked for you." if table
                else "All our tables are busy right now. We will seat you at the first free table.")
        return finish(s, note)

    if action == "new":
        s["state"] = "CHOOSING"
        return [reply("Sure! What would you like this time?", start_buttons(d))]

    if action == "reorder":                       # Role 3: pichla order ek tap mein
        if state not in ("START", "CHOOSING", "DONE"):
            return [reply("Your current order is still in progress. You can order again after it is done.")]
        s["state"] = "CHOOSING"
        return reorder(d)

    if action == "status":                        # Role 3: "Where is my order?"
        return [order_status(d)]

    if action == "contact":                       # "📞 Call shop" / "shop ka number do"
        if not shop_phone():
            return [reply("Sorry, the shop has not added a phone number yet. You can keep chatting here, "
                          "the team reads every message.")]
        return [reply(f"You can call {db.MENU['name']} at {shop_phone()}. Tap the button to call.", call_button())]

    if action == "promo":                             # promo code lagao (promos.py)
        p = promos.find(value)
        if not p:
            return [reply("Sorry, that promo code is not valid.", cart_buttons() if d["cart"] else [menu_btn()])]
        sub = orders.subtotal(d["cart"]) if d["cart"] else 0
        why = promos.problem(p, d.get("user_id"), sub)
        if why:
            return [reply("Sorry, " + why, cart_buttons() if d["cart"] else [menu_btn()])]
        d["promo"] = p["code"]
        if s["state"] == "DONE":
            s["state"] = "CHOOSING"
        if not d["cart"]:
            return [reply(f"✅ {p['code']} saved: {p['percent']}% off. It will be applied when you place your order.",
                          [menu_btn()])]
        return [reply(f"✅ {p['code']} applied: {p['percent']}% off, you save Rs {promos.discount(p, sub):,}.\n"
                      + orders.cart_text(d["cart"]), cart_buttons())]

    if action == "rate":                              # order ke baad ⭐ rating
        try:
            oid, stars = (int(x) for x in value.split(":"))
        except ValueError:
            return [reply("Please tap one of the stars.")]
        order = db.get_order(oid)
        if not order or order.get("user_id") != d.get("user_id") or not 1 <= stars <= 5:
            return [reply("Sorry, we could not find that order.")]
        if order.get("rating"):
            return [reply("You have already rated this order. Thank you!", [btn("New order", "new")])]
        db.update_order(oid, rating=stars, rated_at=db.now())
        text = "Thank you for your rating! " + "⭐" * stars
        if stars <= 2:
            text += "\nWe are sorry it was not great. The shop will see your rating and try to do better."
        return [reply(text, [btn("New order", "new")])]

    if action in ("waitmore", "cancelwait"):           # 10 min tak dukaan ne jawab nahi diya (reminders.py)
        order = db.get_order(d["order_id"]) if d.get("order_id") else None
        if not order or order["status"] != "new":
            return [reply("Good news, the shop has already replied to your order. Please check the messages above.")]
        if action == "waitmore":
            return [reply("Thank you for waiting! We will tell you as soon as the shop replies.")]
        db.update_order(order["id"], status="cancelled")
        d["cart"] = d.pop("placed_cart", []) or []
        d.pop("order_id", None)
        s["state"] = "CHOOSING"
        return [reply("Your order has been cancelled. Your items are back in the cart if you want to try again later.",
                      cart_buttons() if d["cart"] else [menu_btn()])]

    if action == "pay" and state in ("PAYMENT", "PAYMENT_REF"):
        return choose_payment(s, value)

    if action == "change" and state == "WAITING_KITCHEN":    # Role 3: 2 minute ke andar order badlo
        return change_order(s)

    if action == "ok":                            # "OK" button (jaise delay wale message pe)
        return [order_status(d)] if d.get("order_id") else [reply("OK!", [menu_btn()])]

    return [reply("Please use the buttons to continue.", [menu_btn()] if state in ("START", "CHOOSING") else [])]


def typed_type(t):
    """'delivery' / 'pickup' / 'dine in' likha ho to us order type ka id."""
    for ot in order_types():
        if ot["id"].replace("-", " ") in t.replace("-", " ") or ot["label"].lower() in t:
            return ot["id"]
    return None


CHANGE_MINUTES = 2


def fmt_time(hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def closed_text(now=None):
    """Dukaan ke timings (Settings): band ho to message, khuli ho (ya timings na hon) to None.
    Raat se aage wale timings bhi chalte hain, jaise 6 PM se 2 AM."""
    hours = db.MENU.get("hours")
    if not hours:
        return None
    now = (now or datetime.now()).strftime("%H:%M")
    open_, close = hours["open"], hours["close"]
    is_open = open_ <= now < close if open_ < close else (now >= open_ or now < close)
    if is_open:
        return None
    return f"Sorry, we are closed right now. We open at {fmt_time(open_)} (until {fmt_time(close)})."


def start_buttons(d):
    """Menu ka button, aur pehle order kiya ho to "Reorder last order" bhi."""
    buttons = [menu_btn()]
    if d.get("user_id") and db.customer_orders(d["user_id"], 1, ("confirmed", "ready")):
        buttons.append(btn("Reorder last order", "reorder"))
    return buttons


def reorder(d):
    """Pichle order ki cheezein dobara cart mein (aaj ki price se). Jo ab nahi milti woh bata do."""
    past = db.customer_orders(d.get("user_id"), 1, ("confirmed", "ready")) if d.get("user_id") else []
    if not past:
        return [reply("You have no past order here yet. What would you like?", [menu_btn()])]
    added, missing = [], []
    for line in past[0]["items"]:
        item = db.MENU_BY_ID.get(line["item_id"])
        if not item:
            missing.append(line["name"])
            continue
        size_id, choice = orders.details_from_name(item, line["name"])
        extra_ids = [e["id"] for e in item.get("extras", []) if e["name"] in {x["name"] for x in line["extras"]}]
        if (item.get("sizes") and not size_id) or not ts.is_available(item["id"], line["quantity"]):
            missing.append(line["name"])
            continue
        d["cart"].append(orders.make_line(item["id"], extra_ids, line["quantity"], size_id, choice))
        added.append(line["name"])
    note = ("Not available now: " + ", ".join(missing) + "\n") if missing else ""
    if not added:
        return [reply(note + "Sorry, nothing from your last order is available right now.", [menu_btn()])]
    return [reply(f"Your last order (#{past[0]['no']}) is back in the cart, with today's prices:\n" + note
                  + orders.cart_text(d["cart"]), cart_buttons())]


def order_status(d):
    """Where is my order? Order ka haal saaf alfaaz mein."""
    order = db.get_order(d["order_id"]) if d.get("order_id") else None
    if not order:
        return reply("You have no order in progress.", [menu_btn()])
    staff = db.MENU["labels"].get("staff_team", db.MENU["labels"]["staff_screen"].lower())
    oid, st = order["no"], order["status"]
    if st == "new":
        return reply(f"Order #{oid} is with the {staff}. They will tell us the time in a moment.")
    if st == "quoted":
        return reply(f"Order #{oid}: the {staff} says about {order['eta_minutes']} minutes. Please confirm it.",
                     [btn("Confirm order", "confirm"), btn("Cancel", "cancel")])
    if st == "cancelled":
        return reply(f"Order #{oid} was cancelled.", [menu_btn()])
    if st == "ready":
        msg = next((t.get("ready_msg", "is ready") for t in order_types() if t["id"] == order["order_type"]), "is ready")
        return reply(f"Order #{oid} {msg}.", [btn("New order", "new")])
    # confirmed: kitna time reh gaya
    from datetime import datetime
    start = datetime.fromisoformat(order.get("confirmed_at") or order["updated_at"])
    left = round((order["eta_minutes"] or 0) - (datetime.now() - start).total_seconds() / 60)
    preparing = db.MENU["labels"].get("preparing", "Preparing").lower()
    when = f"about {left} minutes left" if left > 0 else "it should be ready any minute now"
    return reply(f"Order #{oid} is being prepared ({preparing}): {when}.", [btn("Where is my order?", "status")])


def change_order(s):
    """Order bhejne ke 2 minute ke andar, jab tak staff ne time nahi diya: order wapas cart mein."""
    d = s["data"]
    order = db.get_order(d.get("order_id")) if d.get("order_id") else None
    from datetime import datetime
    placed = d.get("placed_at")
    late = not placed or (datetime.now() - datetime.fromisoformat(placed)).total_seconds() > CHANGE_MINUTES * 60
    if not order or order["status"] != "new" or late:
        return [reply("Sorry, this order can not be changed any more. It is already being worked on.")]
    db.update_order(order["id"], status="cancelled")
    d["cart"] = d.pop("placed_cart", []) or []
    if d.get("placed_promo"):
        d["promo"] = d.pop("placed_promo")
    d.pop("order_id", None)
    s["state"] = "CHOOSING"
    return [reply(f"Order #{order['no']} is back in your cart. Add or remove items, then place it again:\n"
                  + orders.cart_text(d["cart"]), cart_buttons())]


def typed_category(t):
    """Customer ne sirf category ka naam likha ('gifts', 'bouquet') to woh category."""
    w = [x for x in ai.words(t) if x not in ai.FILLER]
    if not w or len(w) > 3:
        return None
    for c in orders.categories():
        cw = ai.words(c)
        if cw and all(any(ai.close(x, y) >= 0.8 for y in cw) for x in w):
            return c
    return None


def typed_answer(item, cur, t):
    """Bot ne 'which size?' / 'How many?' poocha aur customer ne button ki jagah likh diya ('teen', '2', 'full')."""
    w = ai.words(t)
    if item.get("sizes") and not cur.get("size"):
        for sz in item["sizes"]:
            if any(ai.close(x, y) >= 0.8 for x in ai.words(sz["name"]) for y in w):
                return "size", sz["id"]
        return None
    if item.get("choice") and not cur.get("choice"):
        for o in item["choice"]["options"]:
            if any(ai.close(x, y) >= 0.8 for x in ai.words(o) for y in w):
                return "choice", o
        return None
    if cur.get("qty"):
        return None
    has_num = any(ai.is_num(x) for x in w)
    if has_num and len(w) <= 3:                       # "teen", "2", "2 kg", "aadha kilo"
        q = ai.find_qty(w, orders.unit_of(item))
        if item.get("extras") and not cur.get("asked_extras"):
            cur["asked_extras"] = True
        return "qty", orders.num(q)
    return None


def needs_more(item, cur):
    """Type kiye hue order mein size ya flavour reh gaya ho to woh poochna hai."""
    if item.get("sizes") and not orders.find_size(item, cur.get("size")):
        return ask_size(item)
    if item.get("choice") and not cur.get("choice"):
        return ask_choice(item)
    return None


def add_pending(s, note=""):
    """Customer ke likhe hue items cart mein dalo. Size / flavour chahiye ho to pooch lo, phir aage barho."""
    d = s["data"]
    cur = d.pop("current", None)
    if cur and cur.get("qty") and cur["item_id"] in db.MENU_BY_ID:
        d.setdefault("pending", []).insert(0, {"item_id": cur["item_id"], "quantity": cur["qty"],
                                               "size": cur.get("size"), "choice": cur.get("choice")})
    added, notes = 0, []
    while d.get("pending"):
        p = d["pending"].pop(0)
        item = db.MENU_BY_ID.get(p["item_id"])
        if not item:
            continue
        cur = {"item_id": item["id"], "extras": [], "size": p.get("size"), "choice": p.get("choice"),
               "qty": p["quantity"], "asked_extras": True}
        ask = needs_more(item, cur)
        if ask:
            d["current"] = cur
            text = (note + "\n".join(notes) + "\n" if note or notes else "") + ask["text"]
            return [reply(text.strip(), ask["buttons"])]
        qty = float(p["quantity"])
        if qty <= 0 or qty > 50:
            notes.append(f"Please choose the quantity for {item['name']} from the menu.")
            continue
        if not ts.is_available(item["id"], qty):
            alt = ts.suggest_alternative(item["id"])
            notes.append(f"Sorry, {item['name']} is sold out or not enough left."
                         + (f" How about {db.MENU_BY_ID[alt]['name']}?" if alt else ""))
            continue
        line = orders.make_line(item["id"], [], qty, cur.get("size"), cur.get("choice"))
        same = next((l for l in d["cart"] if l["item_id"] == line["item_id"] and l["name"] == line["name"]
                     and not l["extras"]), None)
        if same:                                      # wohi item dobara likha: quantity barha do
            line = orders.make_line(item["id"], [], same["quantity"] + qty, cur.get("size"), cur.get("choice"))
            d["cart"][d["cart"].index(same)] = line
        else:
            d["cart"].append(line)
        added += 1
    d.pop("pending", None)
    head = note + ("\n".join(notes) + "\n" if notes else "")
    if not d["cart"]:
        return [reply((head or "Sorry, I could not add that. ") + "Please use the menu.", [menu_btn()])]
    return [reply(head + "Your order:\n" + orders.cart_text(d["cart"]) +
                  "\n\nType more items, or tap Place order.", cart_buttons())]


def next_step(item, cur):
    """Item chunne ke baad: pehle size, phir flavour/crust, phir extras, phir quantity."""
    if item.get("sizes") and not cur.get("size"):
        return ask_size(item)
    if item.get("choice") and not cur.get("choice"):
        return ask_choice(item)
    if item.get("extras") and not cur.get("asked_extras"):
        cur["asked_extras"] = True
        return ask_extras(item, [])
    return ask_quantity(item)


def ask_size(item):
    note = f"\n{item['note']}" if item.get("note") else ""
    return reply(f"{item['name']}: which size?{note}",
                 [btn(f"{s['name']} · {orders.price_text(dict(item, price=s['price']))}", "size", s["id"])
                  for s in item["sizes"]])


def ask_choice(item):
    c = item["choice"]
    return reply(f"{item['name']}: choose {c['title'].lower()}", [btn(o, "choice", o) for o in c["options"]])


def ask_extras(item, chosen):
    left = [e for e in item.get("extras", []) if e["id"] not in chosen]
    word = db.MENU["labels"].get("extras", "extras")       # "extras" (restaurant) ya "options" (dukaan)
    label = f"Any {word}?" if not chosen else "Added. Anything else?"
    buttons = [btn(orders.extra_text(e), "extra", e["id"]) for e in left]
    buttons.append(btn(f"No {word}" if not chosen else "Done", "extra", "done"))
    return reply(f"{item['name']}: {label}", buttons)


def ask_quantity(item):
    """Unit ke hisaab se sawal aur buttons: 'How many Zinger?' ya 'How much Chicken? (kg)'."""
    unit = orders.unit_of(item)
    opts = orders.qty_options(item)
    if unit == "piece":
        return reply(f"How many {item['name']}?", [btn(orders.num(n), "qty", orders.num(n)) for n in opts])
    question = f"How much {item['name']}? ({unit})" if unit in ("kg", "litre") else f"How many {item['name']}? ({unit})"
    return reply(question, [btn(orders.qty_text(n, unit), "qty", orders.num(n)) for n in opts])


def charge_label(km):
    charge = ts.delivery_charge(km)
    if charge is None:
        return "too far"
    return "free" if charge == 0 else orders.rs(charge)


def ask_area(text):
    """Har area ka button, saath mein us ka delivery charge."""
    buttons = [btn(f"{name} · {charge_label(km)}", "area", name) for name, km in ts.areas().items()]
    d = ts.delivery()
    note = (f"\nFree delivery within {d['free_km']} km. After that {orders.rs(d['base_charge'])} "
            f"+ {orders.rs(d['per_km'])} per extra km. We deliver up to {d['max_km']} km.")
    return reply(text + note, buttons)


def choose_area(s, area):
    km = ts.areas()[area]
    charge = ts.delivery_charge(km)
    if charge is None:
        s["state"] = "ORDER_TYPE"
        others = [t for t in order_types() if t["id"] != "delivery"]
        names = " or ".join(t["label"] for t in others)
        return [reply(f"Sorry, {area} is about {km} km away. We only deliver up to "
                      f"{ts.delivery()['max_km']} km. Would you like {names} instead?",
                      [btn(t["label"], "type", t["id"]) for t in others])]
    s["data"]["delivery"] = {"area": area, "km": km, "charge": charge}
    s["state"] = "ADDRESS"
    price = "free" if charge == 0 else orders.rs(charge)
    return [reply(f"{area} is about {km} km away, so delivery is {price}. "
                  "Please type your full address (house, street) and a nearby landmark, "
                  "e.g. \"House 12, Street 4, near Jamia Masjid\".\n"
                  "Tip: tap \"Share my location\" or paste a Google Maps link so the rider finds you easily.",
                  [btn("📍 Share my location", "location")])]


def map_link_from(text):
    """Google Maps ka link (google.com/maps ya maps.app.goo.gl) mila to wohi, warna None."""
    m = re.search(r"https://(?:www\.)?(?:google\.[a-z.]+/maps|maps\.google\.[a-z.]+|maps\.app\.goo\.gl/|goo\.gl/maps/)"
                  r"[^\s\"'<>]*", text)
    return m.group(0)[:300] if m else None


def save_location(s, link):
    s["data"]["map_link"] = link
    db.update_order(s["data"]["order_id"], map_link=link)
    return [reply("Location saved ✓ Now please type your house number, street and a nearby landmark.")]


def finish_delivery(s, address):
    if len(address) < 5:
        return [reply("Please type your full address (house, street, area).")]
    delivery = s["data"].pop("delivery", None)
    if not delivery:                                  # area abhi chuna nahi
        s["state"] = "AREA"
        return [ask_area("Please choose your area first:")]
    order = db.get_order(s["data"]["order_id"])
    db.update_order(order["id"], address=f"{address}, {delivery['area']}", delivery_charge=delivery["charge"],
                    total=order["subtotal"] - (order.get("discount") or 0) + delivery["charge"])
    if s["data"].get("phone"):                       # account phone number se bana tha
        return finish(s, DELIVERED.format(phone=s["data"]["phone"]))
    s["state"] = "PHONE"
    return [reply("Please type your phone number (e.g. 03001234567) so the rider can call you if he can't find "
                  "the address. Only this shop can see it.")]


DELIVERED = "Your order will be delivered to your address. The rider will call {phone} if needed."


def clean_phone(text):
    """'0300-123 4567' / '+92 300 1234567' -> '03001234567'. Ghalat ho to None."""
    digits = re.sub(r"\D", "", text)
    if digits.startswith("92") and len(digits) == 12:
        digits = "0" + digits[2:]
    return digits if 10 <= len(digits) <= 13 else None


def save_phone(s, text):
    phone = clean_phone(text)
    if not phone:
        return [reply("That doesn't look like a phone number. Please type it like 03001234567.")]
    s["data"]["phone"] = phone
    db.update_order(s["data"]["order_id"], phone=phone)
    return finish(s, DELIVERED.format(phone=phone))


# ---------------- Payment: cash ya JazzCash / Easypaisa ----------------
def wallet():
    """Owner ne Settings mein JazzCash / Easypaisa number diya ho to {number, name}, warna {}."""
    w = db.MENU.get("payment") or {}
    return w if w.get("number") else {}


def cash_label(order):
    return "💵 Cash on delivery" if order.get("order_type") == "delivery" else "💵 Pay at the counter"


def ask_payment(s):
    order = db.get_order(s["data"]["order_id"])
    s["state"] = "PAYMENT"
    return [reply(f"Total to pay: *{orders.rs(order['total'])}*. How would you like to pay?",
                  [btn(cash_label(order), "pay", "cash"), btn("📱 JazzCash / Easypaisa", "pay", "wallet")])]


def choose_payment(s, how):
    d = s["data"]
    order = db.get_order(d["order_id"])
    if how == "wallet" and wallet():
        w = wallet()
        s["state"] = "PAYMENT_REF"
        return [reply(f"Please send *{orders.rs(order['total'])}* on JazzCash or Easypaisa to:\n"
                      f"📱 *{w['number']}*" + (f" ({w['name']})" if w.get("name") else "") +
                      "\n\nThen type the Transaction ID (TID) from the payment SMS here.",
                      [btn(cash_label(order) + " instead", "pay", "cash")])]
    db.update_order(order["id"], payment_method="cash", payment_status="unpaid")
    return finish(s, d.pop("finish_note", ""), paid_ok=True)


def save_payment_ref(s, text):
    tid = re.sub(r"[\s#:-]", "", text.replace("TID", "").replace("tid", ""))
    if not re.fullmatch(r"[A-Za-z0-9]{6,24}", tid):
        order = db.get_order(s["data"]["order_id"])
        return [reply("Please type the Transaction ID from the SMS (6 to 24 letters or numbers), e.g. 012345678912.",
                      [btn(cash_label(order) + " instead", "pay", "cash")])]
    db.update_order(s["data"]["order_id"], payment_method="wallet", payment_ref=tid.upper(), payment_status="pending")
    return finish(s, s["data"].pop("finish_note", "") + " Thank you! The shop will check your payment.", paid_ok=True)


def finish(s, note, paid_ok=False):
    order = db.get_order(s["data"]["order_id"])
    if not order.get("payment_method") and not paid_ok:
        if wallet():                                  # dukaan JazzCash / Easypaisa leti hai: pehle poocho
            s["data"]["finish_note"] = note
            return ask_payment(s)
        db.update_order(order["id"], payment_method="cash", payment_status="unpaid")   # sirf cash
        order = db.get_order(order["id"])
    s["state"] = "DONE"
    return [reply(orders.bill_text(order) + f"\n\nReady in about {order['eta_minutes']} minutes. {note}",
                  [btn("Where is my order?", "status"), btn("New order", "new")])]
