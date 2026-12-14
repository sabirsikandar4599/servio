"""
OWNER: Member 2 (Backend: server + database)

FastAPI server. Saare pages aur saari APIs yahan se chalti hain.
Chalane ke liye project folder mein:   py -m uvicorn backend.main:app --reload
Phir browser mein:
   http://127.0.0.1:8000         customer (sign in / sign up, phir sirf chat)
   http://127.0.0.1:8000/staff   staff sign in (kitchen, manager, admin)
Saari APIs ki list: API.md

GENERIC: ek hi system har business ke liye (restaurant, meat shop, grocery).
Business ki files: data/businesses/*.json. Admin /business page se badal sakta hai.

Kaun kya dekh sakta hai:
  customer -> sirf chat
  kitchen  -> kitchen screen
  manager  -> kitchen + report + customers + kitchen staff accounts
  admin    -> sab kuch + orders history + managers ke accounts
"""
import base64
import re
import threading
import time
from datetime import date, timedelta

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from apscheduler.schedulers.background import BackgroundScheduler
import atexit
from . import auth
from . import chat_flow
from . import config
from . import database as db
from . import emailer
from . import onboarding
from . import orders
from . import promos
from . import reminders
from . import tables_stock as ts

FRONTEND = db.ROOT / "frontend"

app = FastAPI(title="Servio")


class ShopMiddleware:
    """Har request kis dukaan ki hai: link /s/<dukaan>/... ya 'X-Shop' header. Na ho to default dukaan."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            key = None
            path = scope.get("path", "")
            if path.startswith("/s/"):
                key = path.split("/")[2] if len(path.split("/")) > 2 else None
            for name, value in scope.get("headers", []):
                if name == b"x-shop":
                    key = value.decode()[:80]
            token = db.use_business(key)
            try:
                await self.app(scope, receive, send)
            finally:
                db._CURRENT.reset(token)
        else:
            await self.app(scope, receive, send)


app.add_middleware(ShopMiddleware)


class NoCacheMiddleware:
    """Pages aur static files (js, css) pe "no-cache": browser har dafa server se poochta hai ke file badli to nahi.
    Is se nayi zip lagane ke baad purani file (cache) kabhi nahi chalti, Ctrl+Shift+R ki zaroorat nahi."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path", "").startswith("/api/"):
            return await self.app(scope, receive, send)

        async def send_no_cache(message):
            if message["type"] == "http.response.start":
                headers = [h for h in message.get("headers", []) if h[0].lower() != b"cache-control"]
                headers.append((b"cache-control", b"no-cache"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_no_cache)


app.add_middleware(NoCacheMiddleware)


@app.exception_handler(db.NoShop)
def no_shop(request, exc):
    return JSONResponse({"detail": "Please open your shop's own link."}, status_code=404)
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

# Owner ki apni item photos (Menu & prices page se upload). GitHub pe nahi jatin (.gitignore: data/uploads/)
UPLOAD_DIR = db.ROOT / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=UPLOAD_DIR), name="media")
db.init()
auth.seed_demo_accounts()


# --- AUTO BACKUP DAILY AT MIDNIGHT ---
try:
    scheduler = BackgroundScheduler()
    scheduler.add_job(db.backup_database, 'cron', hour=0, minute=0)
    scheduler.add_job(reminders.check, 'interval', seconds=30)   # rush time ke automatic messages
    scheduler.start()
    db.backup_database()
    atexit.register(lambda: scheduler.shutdown())
    print("✅ Backup scheduler started - Daily at midnight")
except Exception as e:
    print(f"Scheduler error: {e}")
class SignupIn(BaseModel):
    name: str
    phone: str = ""             # optional: kuch logon ke phone mein SIM nahi hoti
    email: str = ""             # optional, lekin "Forgot password" ke liye zaroori
    password: str


class GoogleIn(BaseModel):
    credential: str


class ForgotIn(BaseModel):
    email: str


class ResetIn(BaseModel):
    token: str
    password: str


class LoginIn(BaseModel):
    area: str = "customer"      # "customer" ya "staff"
    username: str
    password: str


class AccountIn(BaseModel):
    name: str
    username: str
    password: str
    role: str = "kitchen"


class ActiveIn(BaseModel):
    active: bool


class ChatIn(BaseModel):
    action: str | None = None   # button press, e.g. "item"
    value: str = ""             # button value, e.g. "zinger"
    label: str = ""             # what the button said (shown in chat)
    text: str = ""              # typed message


class EtaIn(BaseModel):
    minutes: int

class DelayIn(BaseModel):
    minutes: int = 10


class SizeIn(BaseModel):
    name: str
    price: float


class ItemIn(BaseModel):
    """Menu & prices page (Role 7): naya item ya purana badlo."""
    name: str
    category: str = "Menu"
    unit: str = "piece"
    price: float = 0
    stock: float = 50
    sizes: list[SizeIn] = []


class BusinessIn(BaseModel):
    key: str


class SetupReadIn(BaseModel):
    shop_name: str
    business_type: str = "other"
    menu_text: str


class SetupItem(BaseModel):
    name: str
    category: str = ""
    unit: str = "piece"
    price: int = 0
    sizes: list[dict] = []


class SetupLaunchIn(BaseModel):
    owner_name: str
    email: str
    password: str
    shop_name: str
    business_type: str
    items: list[SetupItem]


# ---------------- pages ----------------
def page(name):
    return FileResponse(FRONTEND / name)


# Har dukaan ka apna link: /s/<dukaan>/  /s/<dukaan>/chat  /s/<dukaan>/kitchen ...  (wohi pages, us dukaan ka data)
SHOP_PAGES = {"": "landing.html", "signin": "home.html", "signup": "signup.html", "chat": "chat.html",
              "staff": "login.html", "kitchen": "kitchen.html", "report": "report.html", "customers": "customers.html",
              "orders": "orders.html", "accounts": "accounts.html", "forgot": "forgot.html", "reset": "reset.html",
              "menu": "menu.html", "my-orders": "myorders.html", "settings": "settings.html", "rider": "rider.html"}


@app.get("/s/{shop}")
@app.get("/s/{shop}/")
@app.get("/s/{shop}/{name}")
def shop_page(shop: str, name: str = ""):
    if shop not in db.business_keys() or name not in SHOP_PAGES:
        raise HTTPException(404, "Shop or page not found.")
    return page(SHOP_PAGES[name])


def shop_link(key):
    return f"/s/{key}/"


@app.get("/")
def platform_home():
    return page("platform.html")      # Servio ka apna page: owners apna chatbot banate hain, live dukaanein


@app.get("/staff")
def staff_login_page():
    return page("login.html")         # Servio admin sign in (dukaan ka staff apne link /s/<dukaan>/staff pe)


# Servio ke apne page pe pehle sign in: customer ka ek hi account saari dukaanon mein chalta hai
@app.get("/signin")
def platform_signin():
    return page("home.html")


@app.get("/signup")
def platform_signup():
    return page("signup.html")


# Customer aur staff ke pages dukaan ke link ke bina nahi chalte -> Servio ke page pe bhej do
@app.get("/chat")
@app.get("/kitchen")
@app.get("/report")
@app.get("/customers")
@app.get("/orders")
@app.get("/accounts")
@app.get("/menu")
@app.get("/my-orders")
@app.get("/settings")
@app.get("/rider")
def needs_shop():
    return RedirectResponse("/")


@app.get("/setup")
def setup_page():
    return page("setup.html")


@app.get("/business")
def business_page():
    return page("business.html")


@app.get("/forgot")
def forgot_page():
    return page("forgot.html")


@app.get("/reset")
def reset_page():
    return page("reset.html")


# ---------------- sign up / sign in ----------------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")


def clean_phone(phone):
    return phone.strip().replace(" ", "").replace("-", "")


def clean_email(email):
    return email.strip().lower()


@app.get("/api/business")
def business_info():
    """Har page isay parhta hai: dukaan ka naam, 'Kitchen' ya 'Packing' jaise labels, ETA buttons."""
    if not db.current_key():          # Servio ka apna page (koi dukaan nahi)
        return {"key": None, "type": None, "title": "Servio", "name": "Servio", "theme": "theme-navy",
                "labels": {"catalog": "menu", "extras": "extras", "staff_screen": "Kitchen", "staff_team": "kitchen",
                           "preparing": "Cooking", "sales": "Sales", "tagline": "Order by chat"},
                "eta_options": [10, 15, 20, 30], "order_types": [], "delivery": None}
    b = db.MENU
    return {"key": db.ACTIVE["key"], "type": b.get("type"), "title": b.get("title"), "name": b["name"],
            "labels": b["labels"], "theme": b.get("theme", "theme-navy"), "eta_options": b.get("eta_options", [10, 15, 20, 30]),
            "order_types": [{"id": t["id"], "label": t["label"]} for t in b["order_types"]],
            "delivery": {k: b["delivery"][k] for k in ("free_km", "base_charge", "per_km", "max_km")},
            "phone": b.get("phone", ""), "whatsapp": chat_flow.whatsapp_number(b.get("phone", ""))}


# ---------------- owner self-setup (dukaan ka owner khud) ----------------
def setup_type(btype, shop_name, text):
    return btype if btype in onboarding.TYPES else onboarding.guess_type(shop_name, text)


@app.post("/api/setup/read")
def setup_read(body: SetupReadIn):
    """Owner ka likha menu samjho (AI ya rules) aur preview ke liye items wapas do."""
    if len(body.shop_name.strip()) < 2:
        raise HTTPException(400, "Please enter your shop name.")
    if len(body.menu_text.strip()) < 3:
        raise HTTPException(400, "Please write your menu or products.")
    btype = setup_type(body.business_type, body.shop_name, body.menu_text)
    result = onboarding.read_menu(body.menu_text[:8000], btype)
    if not result["items"]:
        raise HTTPException(400, "We could not find items with prices. Write one item per line, like: Zinger burger 650")
    return result


@app.post("/api/setup/launch")
def setup_launch(body: SetupLaunchIn):
    """Owner ne preview confirm kiya: nayi business file, owner ka account (admin), aur yahi business chalu."""
    name, email, shop = body.owner_name.strip(), clean_email(body.email), body.shop_name.strip()
    if len(name) < 2 or len(shop) < 2:
        raise HTTPException(400, "Please enter your name and shop name.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400, "Please enter a valid email.")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    items = [i.model_dump() for i in body.items if i.name.strip() and (i.price > 0 or i.sizes)]
    if not items:
        raise HTTPException(400, "Please keep at least one item with a price.")
    if db.find_user(email) or db.find_user_by_email(email):
        raise HTTPException(400, "This email already has an account. Please use another email.")
    btype = setup_type(body.business_type, shop, "")
    key = onboarding.build_business(shop, btype, items)          # nayi dukaan, apne link ke saath
    uid = auth.create_user(email, name, "admin", body.password, email=email, business=key)
    db.use_business(key)                                          # is request mein owner ki dukaan
    return {**auth.start_session(db.get_user(uid)), "business": key, "items": len(items), "link": f"/s/{key}/"}


@app.get("/api/config")
def public_config():
    """Sign in pages ko batao: Google button dikhana hai ya nahi."""
    return {"google_client_id": config.google_client_id()}


@app.post("/api/signup")
def signup(body: SignupIn):
    """Customer phone ya email (ya dono) se account bana sakta hai. Kam az kam ek zaroori."""
    name, phone, email = body.name.strip(), clean_phone(body.phone), clean_email(body.email)
    if len(name) < 2:
        raise HTTPException(400, "Please enter your name.")
    if not phone and not email:
        raise HTTPException(400, "Please enter a phone number or an email.")
    if phone and (not phone.isdigit() or len(phone) < 10):
        raise HTTPException(400, "Please enter a valid phone number, e.g. 03001234567.")
    if email and not EMAIL_RE.match(email):
        raise HTTPException(400, "Please enter a valid email, e.g. ali@gmail.com.")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    username = phone or email
    auth.create_user(username, name, "customer", body.password, email=email or None)
    return auth.login(username, body.password, "customer")


@app.post("/api/login")
def login(body: LoginIn):
    username = body.username.strip()
    if body.area == "customer":
        username = clean_email(username) if "@" in username else clean_phone(username)
    else:
        username = username.lower()
    return auth.login(username, body.password, body.area)


@app.post("/api/google")
def google(body: GoogleIn):
    """Continue with Google (sirf customers)."""
    return auth.google_sign_in(body.credential)


@app.post("/api/forgot")
def forgot(body: ForgotIn, request: Request):
    email = clean_email(body.email)
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Please enter a valid email.")
    auth.send_reset_link(email, str(request.base_url))
    return {"ok": True}


@app.post("/api/reset")
def reset(body: ResetIn):
    auth.reset_password(body.token.strip(), body.password)
    return {"ok": True}


@app.post("/api/logout")
def logout(user=Depends(auth.current_user)):
    db.delete_token(user["token"])
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(auth.current_user)):
    return {"name": user["name"], "role": user["role"], "username": user["username"], "business": user.get("business")}


# ---------------- customer chat ----------------
def session_id(user):
    """Har customer ki har business ke liye alag chat (meat shop ki chat mein restaurant ke purane messages nahi)."""
    return f"user-{user['id']}-{db.ACTIVE['key']}"


def chat_session(user):
    s = db.get_session(session_id(user))
    s["data"]["name"] = user["name"]
    s["data"]["user_id"] = user["id"]
    if "@" not in user["username"] and user["username"].isdigit():
        s["data"]["phone"] = user["username"]        # phone se account bana -> delivery pe dobara na poocho
    return s


@app.post("/api/chat")
def chat(msg: ChatIn, user=Depends(auth.current_user)):
    auth.require(user, "customer")
    s = chat_session(user)
    shown = (msg.label or msg.text).strip()[:300]
    if shown:
        db.add_message(s["session_id"], "user", shown)
    replies = chat_flow.handle(s, msg.action, msg.value, msg.text[:300])
    db.save_session(s)
    out = []
    for r in replies:
        out.append({"id": db.add_message(s["session_id"], "bot", r["text"], r["buttons"]), **r})
    return {"messages": out, "state": s["state"]}


# ---------------- cart panel aur "People also buy" ----------------
@app.get("/api/cart")
def my_cart(user=Depends(auth.current_user)):
    """Chat ke saath wala cart: lines, subtotal, aur kya abhi order bheja ja sakta hai."""
    auth.require(user, "customer")
    s = chat_session(user)
    cart = s["data"].get("cart", [])
    return {"lines": [{"index": i, "item_id": l["item_id"], "name": l["name"], "quantity": l["quantity"],
                       "unit": l.get("unit", "piece"), "extras": [e["name"] for e in l.get("extras", [])],
                       "line_total": l["line_total"]} for i, l in enumerate(cart)],
            "subtotal": orders.subtotal(cart), "state": s["state"],
            "editable": s["state"] in ("START", "CHOOSING"),
            "promo": s["data"].get("promo")}


def suggestions_for(cart_ids, limit=3):
    """Cart ke saath kya achha lagta hai: pehle isi dukaan ke orders (saath kharida), phir popular, phir doosri category."""
    stock = db.get_stock()
    ok = lambda iid: iid in db.MENU_BY_ID and iid not in cart_ids and stock.get(iid, 0) >= 1
    picked, out = set(), []

    def add(iid, why):
        if ok(iid) and iid not in picked and len(out) < limit:
            picked.add(iid)
            m = db.MENU_BY_ID[iid]
            out.append({"id": iid, "name": m["name"], "price": orders.price_label(m), "category": m.get("category", ""),
                        "photo": m.get("photo", ""), "why": why, "needs_choice": bool(m.get("sizes") or m.get("choice"))})

    for iid, _ in db.also_bought(list(cart_ids), 10):
        add(iid, "People also buy this")
    for iid, _ in db.popular_items(10):
        add(iid, "Popular here")
    cart_cats = {db.MENU_BY_ID[i].get("category", "") for i in cart_ids if i in db.MENU_BY_ID}
    items = sorted(db.MENU["items"], key=lambda m: m.get("price", 0))
    for m in items:                                   # koi history nahi: doosri category ki sasti cheez (jaise drink)
        if m.get("category", "") not in cart_cats:
            add(m["id"], "Goes well with your order")
    return out


@app.get("/api/suggest")
def suggest(user=Depends(auth.current_user)):
    """Place order se pehle popup: "People also buy". Cart khali ya order chal raha ho to kuch nahi."""
    auth.require(user, "customer")
    s = chat_session(user)
    cart = s["data"].get("cart", [])
    if not cart or s["state"] not in ("START", "CHOOSING"):
        return []
    return suggestions_for({l["item_id"] for l in cart})


@app.get("/api/my/orders")
def my_orders(user=Depends(auth.current_user)):
    """Customer ke is dukaan ke purane orders ("My orders" page aur chat ki status patti). (Role 5)"""
    auth.require(user, "customer")
    out = []
    for o in db.customer_orders(user["id"], 30):
        label = next((t["label"] for t in db.MENU["order_types"] if t["id"] == o["order_type"]), o["order_type"])
        out.append({"id": o["id"], "no": o["no"], "status": o["status"], "created_at": o["created_at"], "total": o["total"],
                    "eta_minutes": o["eta_minutes"], "confirmed_at": o.get("confirmed_at"), "order_type": label,
                    "table_no": o.get("table_no"),
                    "items": [{"name": i["name"], "quantity": i["quantity"], "unit": i["unit"]} for i in o["items"]]})
    return out


@app.get("/api/messages")
def new_messages(after: int = 0, user=Depends(auth.current_user)):
    """Chat page har 3 second yeh poochta hai, taake kitchen ka time foran nazar aaye."""
    auth.require(user, "customer")
    return {"messages": db.bot_messages_after(session_id(user), after)}


@app.get("/api/menu")
def menu():
    items = db.MENU["items"]          # pehle file parho (naye items ka stock is se ban jata hai), phir stock
    stock = db.get_stock()
    return [{**m, "stock": stock.get(m["id"], 0)} for m in items]


@app.get("/api/restaurant")
def restaurant_info():
    """Landing page ke liye: naam aur delivery ke rules."""
    d = db.MENU["delivery"]
    return {"name": db.MENU["name"],
            "delivery": {k: d[k] for k in ("free_km", "base_charge", "per_km", "max_km")}}


# ---------------- kitchen ----------------
@app.get("/api/kitchen/orders")
def kitchen_orders(user=Depends(auth.current_user)):
    auth.require(user, "kitchen", "manager", "admin")
    out = db.orders_with_status(["new", "quoted", "confirmed"])
    for o in out:                                   # staff ko customer ki history: naya / purana, aakhri rating
        o["history"] = db.customer_history(o["user_id"], o["id"]) if o.get("user_id") else None
    return out


def notify(order, text, buttons=None, subject=None):
    """Customer ko chat mein message, aur agar email se account hai (aur Gmail set hai) to email bhi,
    taake chat band ho tab bhi pata chale. Email alag thread mein, staff ka button ruke nahi."""
    db.add_message(order["session_id"], "bot", text, buttons or [])
    if subject:
        to = db.customer_email(order.get("user_id"))
        if to:
            threading.Thread(target=emailer.send_notice, args=(to, f"{db.MENU['name']}: {subject}", text),
                             daemon=True).start()


def ask_rating(order):
    notify(order, f"How was your order #{order['no']}? Please rate it:",
           [chat_flow.btn("⭐" * n, "rate", f"{order['id']}:{n}") for n in range(5, 0, -1)])


@app.post("/api/kitchen/orders/{oid}/eta")
def set_eta(oid: int, body: EtaIn, user=Depends(auth.current_user)):
    auth.require(user, "kitchen", "manager", "admin")
    order = db.get_order(oid)
    if not order or order["status"] != "new":
        raise HTTPException(400, "This order is not waiting for a time.")
    db.update_order(oid, eta_minutes=body.minutes, status="quoted")
    s = db.get_session(order["session_id"])
    s["state"] = "QUOTED"
    db.save_session(s)
    order = db.get_order(oid)
    staff = db.MENU["labels"].get("staff_team", db.MENU["labels"]["staff_screen"].lower())
    text = (orders.bill_text(order) + f"\n\nThe {staff} says your order will be ready in about "
            f"{body.minutes} minutes. Shall we confirm it?")
    notify(order, text, [chat_flow.btn("Confirm order", "confirm"), chat_flow.btn("Cancel", "cancel")],
           subject=f"order #{order['no']} ready in {body.minutes} min, please confirm")
    return {"ok": True}


@app.get("/api/stock/low")
def stock_low(user=Depends(auth.current_user)):
    """Staff screen ki laal patti: jo items khatam hone wale hain (Role 4)."""
    auth.require(user, "kitchen", "manager", "admin")
    return ts.low_stock()


@app.post("/api/orders/{oid}/paid")
def mark_paid(oid: int, user=Depends(auth.current_user)):
    """Staff ne JazzCash / Easypaisa check kar liya, ya cash le liya: order "paid"."""
    auth.require(user, "kitchen", "rider", "manager", "admin")
    order = db.get_order(oid)
    if not order or order.get("business") != db.ACTIVE["key"] or order["status"] == "cancelled":
        raise HTTPException(404, "Order not found.")
    db.update_order(oid, payment_status="paid")
    if order.get("payment_method") == "wallet":
        notify(order, f"✅ We have received your payment for order #{order['no']}. Thank you!", [])
    return {"ok": True}


@app.post("/api/kitchen/orders/{oid}/ready")
def mark_ready(oid: int, user=Depends(auth.current_user)):
    auth.require(user, "kitchen", "manager", "admin")
    order = db.get_order(oid)
    if not order or order["status"] != "confirmed":
        raise HTTPException(400, "Only confirmed orders can be marked ready.")
    db.update_order(oid, status="ready")
    msg = next((t.get("ready_msg", "is ready") for t in db.MENU["order_types"] if t["id"] == order["order_type"]),
               "is ready")
    if order["order_type"] == "delivery":
        msg = "is packed. Our rider will pick it up and bring it to you soon"
    notify(order, f"Good news! Your order #{order['no']} {msg}. Thank you!", [chat_flow.btn("New order", "new")],
           subject=f"order #{order['no']} is ready")
    if order["order_type"] != "delivery":
        ask_rating(order)                         # delivery wale se rating deliver hone ke baad
    return {"ok": True}


@app.post("/api/kitchen/orders/{oid}/delay")
def delay_order(oid: int, body: DelayIn, user=Depends(auth.current_user)):
    auth.require(user, "kitchen", "manager", "admin")
    order = db.get_order(oid)
    if not order:
        raise HTTPException(404, "Order not found.")
    current_eta = order.get("eta_minutes") or 25
    new_eta = current_eta + body.minutes
    db.update_order(oid, eta_minutes=new_eta)
    try:
        msg_text = f"Sorry, your order will be {body.minutes} minutes late. New time: about {new_eta} minutes."
        db.add_message(order["session_id"], "bot", msg_text, [chat_flow.btn("OK", "ok")])
    except Exception as e:
        print(f"Delay message failed: {e}")
    return {"ok": True, "order_id": oid, "new_eta_minutes": new_eta}


# ---------------- manager + admin ----------------
PERIOD_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}


@app.get("/api/report")
def report(day: str | None = None, period: str = "daily", user=Depends(auth.current_user)):
    """Report: daily (ek din), weekly (pichle 7 din) ya monthly (pichle 30 din), "day" pe khatam. (Role 7)"""
    auth.require(user, "manager", "admin")
    try:
        end = date.fromisoformat(day) if day else date.today()
    except ValueError:
        raise HTTPException(400, "Please choose a valid date.")
    start = end - timedelta(days=PERIOD_DAYS.get(period, 1) - 1)
    return db.report_range(start.isoformat(), end.isoformat())


# ---------------- menu & prices (Role 7) ----------------
MENU_LOCK = threading.Lock()


def clean_item(body: ItemIn):
    name = re.sub(r"\s+", " ", body.name).strip()[:60]
    if not name:
        raise HTTPException(400, "Please write the item name.")
    if body.unit not in onboarding.UNITS:
        raise HTTPException(400, "Please choose a unit.")
    sizes = [{"id": onboarding.slug(s.name), "name": s.name.strip()[:30], "price": round(s.price)}
             for s in body.sizes if s.name.strip() and s.price > 0]
    if len({s["id"] for s in sizes}) != len(sizes):
        raise HTTPException(400, "Two sizes have the same name.")
    if len(sizes) == 1:
        raise HTTPException(400, "Add at least two sizes, or remove the size and use one price.")
    price = min((s["price"] for s in sizes), default=round(body.price))
    if price <= 0:
        raise HTTPException(400, "Price must be more than 0.")
    if body.stock < 0 or body.stock > 100000:
        raise HTTPException(400, "Stock must be between 0 and 100000.")
    return {"name": name, "category": (re.sub(r"\s+", " ", body.category).strip() or "Menu")[:40],
            "unit": body.unit, "price": price, "sizes": sizes}


def apply_item(item, fields):
    item.update({k: fields[k] for k in ("name", "category", "unit", "price")})
    if fields["sizes"]:
        item["sizes"] = fields["sizes"]
    else:
        item.pop("sizes", None)


@app.post("/api/menu/items")
def add_item(body: ItemIn, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    fields = clean_item(body)
    key = db.ACTIVE["key"]
    with MENU_LOCK:
        data = db.read_business(key)
        if any(m["name"].lower() == fields["name"].lower() for m in data["items"]):
            raise HTTPException(400, "An item with this name already exists.")
        ids = {m["id"] for m in data["items"]}
        iid = f"{key}_{onboarding.slug(fields['name'])}"[:70]
        while iid in ids:
            iid += "_x"
        item = {"id": iid, "stock": body.stock, "extras": []}
        apply_item(item, fields)
        data["items"].append(item)
        db.save_business(key, data)
        db.put_stock(iid, body.stock)
    return {"ok": True, "id": iid}


class StockIn(BaseModel):
    stock: float


@app.post("/api/menu/items/{iid}/stock")
def set_item_stock(iid: str, body: StockIn, user=Depends(auth.current_user)):
    """Staff (order desk / kitchen) sirf stock badal sakta hai, jaise "sold out" (0). Price sirf manager / owner."""
    auth.require(user, "kitchen", "manager", "admin")
    if iid not in db.MENU_BY_ID:
        raise HTTPException(404, "Item not found.")
    if body.stock < 0 or body.stock > 100000:
        raise HTTPException(400, "Stock must be between 0 and 100000.")
    db.put_stock(iid, body.stock)
    return {"ok": True}


@app.put("/api/menu/items/{iid}")
def edit_item(iid: str, body: ItemIn, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    fields = clean_item(body)
    key = db.ACTIVE["key"]
    with MENU_LOCK:
        data = db.read_business(key)
        item = next((m for m in data["items"] if m["id"] == iid), None)
        if not item:
            raise HTTPException(404, "Item not found.")
        if any(m["id"] != iid and m["name"].lower() == fields["name"].lower() for m in data["items"]):
            raise HTTPException(400, "Another item already has this name.")
        apply_item(item, fields)
        db.save_business(key, data)
        db.put_stock(iid, body.stock)
    return {"ok": True}


class PhotoIn(BaseModel):
    data: str          # "data:image/jpeg;base64,..." (browser khud chhota kar ke bhejta hai)


@app.post("/api/menu/items/{iid}/photo")
def item_photo(iid: str, body: PhotoIn, user=Depends(auth.current_user)):
    """Owner apne item ki asli photo lagaye. Customer ko wohi photo dikhti hai (stock photo ki jagah)."""
    auth.require(user, "manager", "admin")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", iid):
        raise HTTPException(400, "Wrong item.")
    m = re.match(r"data:image/(jpeg|png|webp);base64,(.+)$", body.data, re.S)
    if not m:
        raise HTTPException(400, "Please choose a JPG, PNG or WEBP photo.")
    try:
        raw = base64.b64decode(m.group(2), validate=True)
    except ValueError:
        raise HTTPException(400, "This photo could not be read.")
    if len(raw) > 2_000_000:
        raise HTTPException(400, "Photo is too big. Please choose one under 2 MB.")
    key = db.ACTIVE["key"]
    ext = {"jpeg": "jpg"}.get(m.group(1), m.group(1))
    folder = UPLOAD_DIR / key
    folder.mkdir(parents=True, exist_ok=True)
    with MENU_LOCK:
        data = db.read_business(key)
        item = next((x for x in data["items"] if x["id"] == iid), None)
        if not item:
            raise HTTPException(404, "Item not found.")
        for old in folder.glob(f"{iid}.*"):
            old.unlink()
        (folder / f"{iid}.{ext}").write_bytes(raw)
        item["photo"] = f"/media/{key}/{iid}.{ext}?v={int(time.time())}"
        db.save_business(key, data)
    return {"photo": item["photo"]}


@app.delete("/api/menu/items/{iid}/photo")
def remove_item_photo(iid: str, user=Depends(auth.current_user)):
    """Apni photo hatao: phir dobara stock photo dikhegi."""
    auth.require(user, "manager", "admin")
    key = db.ACTIVE["key"]
    with MENU_LOCK:
        data = db.read_business(key)
        item = next((x for x in data["items"] if x["id"] == iid), None)
        if not item:
            raise HTTPException(404, "Item not found.")
        item.pop("photo", None)
        db.save_business(key, data)
    for old in (UPLOAD_DIR / key).glob(f"{iid}.*") if re.fullmatch(r"[A-Za-z0-9_-]+", iid) else []:
        old.unlink()
    return {"ok": True}


@app.delete("/api/menu/items/{iid}")
def delete_item(iid: str, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    key = db.ACTIVE["key"]
    with MENU_LOCK:
        data = db.read_business(key)
        left = [m for m in data["items"] if m["id"] != iid]
        if len(left) == len(data["items"]):
            raise HTTPException(404, "Item not found.")
        if not left:
            raise HTTPException(400, "Your shop needs at least one item.")
        data["items"] = left
        db.save_business(key, data)
    return {"ok": True}


# ---------------- delivery boy (rider) ----------------
@app.get("/api/rider/orders")
def rider_list(user=Depends(auth.current_user)):
    """Rider ko: ready orders (utha sakta hai), apne uthaye hue, aur jo abhi ban rahe hain. Owner / manager sab dekhte hain."""
    auth.require(user, "rider", "manager", "admin")
    mine_only = user["role"] == "rider"
    out = [o for o in db.rider_orders() if not mine_only or not o.get("rider_id") or o["rider_id"] == user["id"]]
    done = db.delivered_today(user["id"] if mine_only else None)
    return {"orders": out, "delivered": done, "me": user["id"]}


@app.post("/api/rider/orders/{oid}/pickup")
def rider_pickup(oid: int, user=Depends(auth.current_user)):
    auth.require(user, "rider", "manager", "admin")
    order = db.get_order(oid)
    if not order or order.get("order_type") != "delivery" or order.get("business") != db.ACTIVE["key"]:
        raise HTTPException(404, "Order not found.")
    if order["status"] != "ready":
        raise HTTPException(400, "This order is not ready yet.")
    if order.get("rider_id") and order["rider_id"] != user["id"]:
        raise HTTPException(400, f"{order.get('rider_name') or 'Another rider'} has already picked up this order.")
    db.update_order(oid, rider_id=user["id"], rider_name=user["name"], picked_at=db.now())
    notify(order, f"🛵 {user['name']} has picked up your order #{order['no']} and is on the way to you.",
           subject=f"order #{order['no']} is on the way")
    return {"ok": True}


@app.post("/api/rider/orders/{oid}/delivered")
def rider_delivered(oid: int, user=Depends(auth.current_user)):
    auth.require(user, "rider", "manager", "admin")
    order = db.get_order(oid)
    if not order or order.get("order_type") != "delivery" or order.get("business") != db.ACTIVE["key"]:
        raise HTTPException(404, "Order not found.")
    if not order.get("rider_id"):
        raise HTTPException(400, "Please pick up the order first.")
    if user["role"] == "rider" and order["rider_id"] != user["id"]:
        raise HTTPException(403, "This order belongs to another rider.")
    db.update_order(oid, delivered_at=db.now())
    if order.get("payment_method") != "wallet":       # rider ne cash le liya
        db.update_order(oid, payment_status="paid")
    notify(order, f"✅ Your order #{order['no']} has been delivered. Thank you!", [chat_flow.btn("New order", "new")])
    ask_rating(order)
    return {"ok": True}


# ---------------- shop settings (owner / manager) ----------------
class AreaIn(BaseModel):
    name: str
    km: float


class PromoIn(BaseModel):
    code: str
    percent: int
    min_order: int = 0
    first_order: bool = False
    day: str = ""


class SettingsIn(BaseModel):
    name: str
    eta_options: list[int] = []
    free_km: float = 0
    base_charge: int = 0
    per_km: int = 0
    max_km: float = 0
    areas: list[AreaIn] = []
    tables: list[int] = []
    promos: list[PromoIn] = []
    always_open: bool = True
    open_time: str = "12:00"
    close_time: str = "23:59"
    phone: str = ""             # dukaan ka phone: customer chat / shop page se "📞 Call shop" daba kar call kare
    wallet_number: str = ""     # JazzCash / Easypaisa number (khali = sirf cash)
    wallet_name: str = ""       # account ka naam, customer ko dikhta hai


def clean_shop_phone(raw):
    """'0300-1234567', '042 3576 1234', '+92 300 1234567' -> sirf digits (aur aage +). Khali = koi number nahi."""
    p = re.sub(r"[\s\-().]", "", raw or "")
    if not p:
        return ""
    if not re.fullmatch(r"\+?\d{7,15}", p):
        raise HTTPException(400, "Please enter a valid shop phone number, e.g. 03001234567 or 04235761234.")
    return p


def has_type(data, tid):
    return any(t["id"] == tid for t in data.get("order_types", []))


@app.get("/api/settings")
def get_settings(user=Depends(auth.current_user)):
    """Settings page: dukaan ka naam, ETA buttons, delivery areas aur charges, tables."""
    auth.require(user, "manager", "admin")
    b = db.MENU
    d = b.get("delivery") or {}
    return {"name": b["name"], "eta_options": b.get("eta_options", [10, 15, 20, 30]),
            "has_delivery": has_type(b, "delivery"), "has_dinein": has_type(b, "dine-in"),
            "free_km": d.get("free_km", 0), "base_charge": d.get("base_charge", 0), "per_km": d.get("per_km", 0),
            "max_km": d.get("max_km", 0), "areas": d.get("areas", []), "tables": ts.tables(),
            "always_open": not b.get("hours"), "open_time": (b.get("hours") or {}).get("open", "12:00"),
            "close_time": (b.get("hours") or {}).get("close", "23:59"), "promos": b.get("promos", []),
            "phone": b.get("phone", ""), "wallet_number": (b.get("payment") or {}).get("number", ""),
            "wallet_name": (b.get("payment") or {}).get("name", "")}


@app.put("/api/settings")
def save_settings(body: SettingsIn, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    name = re.sub(r"\s+", " ", body.name).strip()
    if not 2 <= len(name) <= 60:
        raise HTTPException(400, "Shop name must be 2 to 60 letters.")
    eta = sorted({m for m in body.eta_options if 1 <= m <= 600})
    if not 1 <= len(eta) <= 6:
        raise HTTPException(400, "Add 1 to 6 ready-time buttons (minutes, 1 to 600).")
    phone = clean_shop_phone(body.phone)
    wallet_no = re.sub(r"[\s\-]", "", body.wallet_number)
    wallet_name = re.sub(r"\s+", " ", body.wallet_name).strip()[:40]
    if wallet_no and not re.fullmatch(r"03\d{9}", wallet_no):
        raise HTTPException(400, "JazzCash / Easypaisa number must be a mobile number like 03001234567.")
    if wallet_no and len(wallet_name) < 2:
        raise HTTPException(400, "Please write the account name for JazzCash / Easypaisa.")
    key = db.ACTIVE["key"]
    with MENU_LOCK:
        data = db.read_business(key)
        data["name"], data["eta_options"] = name, eta
        if wallet_no:
            data["payment"] = {"number": wallet_no, "name": wallet_name}
        else:
            data.pop("payment", None)
        if phone:
            data["phone"] = phone
        else:
            data.pop("phone", None)
        clean, seen = [], set()
        for p in body.promos:
            code = p.code.strip().upper()
            if not code:
                continue
            if not re.fullmatch(r"[A-Z0-9]{3,15}", code):
                raise HTTPException(400, f"Promo code \"{code}\": use 3 to 15 letters or numbers, no spaces.")
            if code in seen:
                raise HTTPException(400, f"Promo code {code} is written twice.")
            if not 1 <= p.percent <= 90 or not 0 <= p.min_order <= 1000000 or p.day not in ("", *promos.DAYS):
                raise HTTPException(400, f"Please check promo {code}: discount 1 to 90%.")
            seen.add(code)
            clean.append({"code": code, "percent": p.percent, "min_order": p.min_order,
                          "first_order": p.first_order, "day": p.day})
        data["promos"] = clean
        if body.always_open:
            data.pop("hours", None)
        else:
            if not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in (body.open_time, body.close_time)) \
                    or body.open_time == body.close_time:
                raise HTTPException(400, "Please choose an opening and a closing time.")
            data["hours"] = {"open": body.open_time, "close": body.close_time}
        if has_type(data, "delivery"):
            areas, seen = [], set()
            for a in body.areas:
                n = re.sub(r"\s+", " ", a.name).strip()[:40]
                if not n:
                    continue
                if n.lower() in seen:
                    raise HTTPException(400, f"Area \"{n}\" is written twice.")
                if not 0 <= a.km <= 200:
                    raise HTTPException(400, f"Distance for {n} must be between 0 and 200 km.")
                seen.add(n.lower())
                areas.append({"name": n, "km": round(a.km, 1)})
            if not areas:
                raise HTTPException(400, "Add at least one delivery area.")
            if body.max_km <= 0 or body.free_km < 0 or body.free_km > body.max_km:
                raise HTTPException(400, "Free delivery distance must be between 0 and the max distance.")
            if body.base_charge < 0 or body.per_km < 0 or body.base_charge > 5000 or body.per_km > 1000:
                raise HTTPException(400, "Please check the delivery charges.")
            data["delivery"] = {**data.get("delivery", {}), "free_km": body.free_km, "base_charge": body.base_charge,
                                "per_km": body.per_km, "max_km": body.max_km, "areas": areas}
        if has_type(data, "dine-in"):
            if not 1 <= len(body.tables) <= 100 or any(not 1 <= t <= 50 for t in body.tables):
                raise HTTPException(400, "Add 1 to 100 tables, each with 1 to 50 seats.")
            data["tables"] = body.tables
        db.save_business(key, data)
    return {"ok": True}


@app.get("/api/customers")
def customers(user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    return db.customers_summary(only_this_shop=True)     # sirf woh jinhon ne isi dukaan se order kiya


@app.get("/api/accounts")
def accounts(user=Depends(auth.current_user)):
    """Manager sirf kitchen staff dekhta hai, admin saara staff."""
    auth.require(user, "manager", "admin")
    roles = ["kitchen", "rider"] if user["role"] == "manager" else ["admin", "manager", "kitchen", "rider"]
    return db.list_users(roles, user.get("business"))


@app.post("/api/accounts")
def add_account(body: AccountIn, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    allowed = ["kitchen", "rider"] if user["role"] == "manager" else ["kitchen", "rider", "manager"]
    if body.role not in allowed:
        raise HTTPException(403, f"You can only add: {', '.join(allowed)}.")
    username = body.username.strip().lower()
    # Username ya email dono chalte hain (jaise ali_staff ya ali@gmail.com)
    if len(body.name.strip()) < 2 or not re.fullmatch(r"[a-z0-9_.@-]{3,60}", username):
        raise HTTPException(400, "Please enter a name, and a username or email (3+ letters, no spaces).")
    if "@" in username and not EMAIL_RE.match(username):
        raise HTTPException(400, "Please enter a valid email, or a simple username like ali_staff.")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    auth.create_user(username, body.name.strip(), body.role, body.password,
                     email=username if "@" in username else None, business=user.get("business"))
    return {"ok": True}


# ---------------- admin only ----------------
@app.get("/api/orders")
def order_history(day: str | None = None, user=Depends(auth.current_user)):
    auth.require(user, "manager", "admin")
    return db.all_orders(day or None)


@app.get("/api/businesses")
def businesses(user=Depends(auth.current_user)):
    auth.require(user, "admin")
    if user.get("business"):
        raise HTTPException(403, "Only the Servio admin can see all shops.")
    return {"businesses": [{**b, "link": shop_link(b["key"])} for b in db.list_businesses()]}


@app.get("/api/shops")
def live_shops():
    """Servio ke page ke liye: saari live dukaanein (naam, type, link)."""
    return [{"key": b["key"], "name": b["name"], "title": b["title"], "type": b["type"], "items": b["items"],
             "link": shop_link(b["key"]), "chat": shop_link(b["key"]) + "chat", "phone": b.get("phone", ""),
             "whatsapp": chat_flow.whatsapp_number(b.get("phone", ""))}
            for b in db.list_businesses()]


@app.post("/api/accounts/{uid}/active")
def set_active(uid: int, body: ActiveIn, user=Depends(auth.current_user)):
    auth.require(user, "admin")
    target = db.get_user(uid)
    if not target or target["role"] == "customer":
        raise HTTPException(404, "Account not found.")
    if target["id"] == user["id"]:
        raise HTTPException(400, "You cannot turn off your own account.")
    db.set_active(uid, body.active)
    return {"ok": True}
