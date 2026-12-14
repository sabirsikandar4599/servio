"""
OWNER: Member 2 (Backend: server + database)

Database ka saara kaam yahan hai. SQLite ek single file hai (restaurant.db),
kuch install nahi karna parta. Server pehli dafa chalega to yeh file khud ban jayegi.

GENERIC: system kisi bhi dukaan ke liye chal sakta hai (restaurant, meat shop, grocery...).
Har business ki apni file data/businesses/<naam>.json mein hai (items, labels, order types, delivery).
Kaunsa business chal raha hai, yeh data/settings.json mein likha hai (admin "Business" page se bhi badalta hai).
"""
import contextvars
import json
from urllib.parse import quote
import threading
from collections.abc import Mapping
from contextlib import contextmanager
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
import shutil
import os

ROOT = Path(__file__).resolve().parent.parent
# Tests apni alag database aur dukaanein use karte hain (SERVIO_DB, SERVIO_SHOPS), asli data ko haath nahi lagate
DB_PATH = Path(os.environ.get("SERVIO_DB") or ROOT / "restaurant.db")
BUSINESS_DIR = Path(os.environ.get("SERVIO_SHOPS") or ROOT / "data" / "businesses")   # owners ki dukaanein: shop_<naam>.json
TEMPLATE_DIR = ROOT / "data" / "templates"      # tayyar types (restaurant, grocery, general ...): setup inhi se labels leta hai

# ---------------- har request ka apna business (Phase 2: bohat si dukaanein ek saath) ----------------
# Har request kis dukaan ki hai, yeh main.py ka middleware batata hai (link /s/<dukaan>/... ya X-Shop header).
# Doosri files pehle ki tarah db.MENU, db.MENU_BY_ID aur db.ACTIVE["key"] use karti hain; yeh "proxy" hamesha
# us request ki dukaan ka data dete hain. Link mein dukaan na ho to koi dukaan nahi (Servio ka apna page).
_CURRENT = contextvars.ContextVar("servio_business", default=None)
_CACHE = {}                      # key -> (file time, data, items by id)
_LOCK = threading.Lock()


class NoShop(Exception):
    """Request mein koi dukaan nahi (jaise seedha localhost:8000/api/menu)."""


def business_keys():
    """Sirf owners ki banayi hui dukaanein (shop_*.json)."""
    BUSINESS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(p.stem for p in BUSINESS_DIR.glob("shop_*.json"))


def read_business(key):
    if key not in business_keys():
        raise KeyError(key)
    return json.loads((BUSINESS_DIR / f"{key}.json").read_text(encoding="utf-8"))


def business_data(key):
    """Business file (cache ke saath). File badle to dobara parho, aur naye items ka stock bhar do."""
    path = BUSINESS_DIR / f"{key}.json"
    mtime = path.stat().st_mtime
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] == mtime:
            return hit[1], hit[2]
    data = json.loads(path.read_text(encoding="utf-8"))
    by_id = {m["id"]: m for m in data["items"]}
    with connect() as con:
        for item in data["items"]:
            con.execute("INSERT OR IGNORE INTO stock (item_id, quantity) VALUES (?, ?)", (item["id"], item.get("stock", 50)))
    with _LOCK:
        _CACHE[key] = (mtime, data, by_id)
    return data, by_id


def current_key():
    """Is request ki dukaan, ya None (Servio ka apna page)."""
    return _CURRENT.get()


def require_key():
    key = _CURRENT.get()
    if not key:
        raise NoShop()
    return key


def use_business(key):
    """Is request (ya test) ke liye dukaan chuno. Ghalat / khali naam ho to koi dukaan nahi."""
    if not key or key not in business_keys():
        key = None
    return _CURRENT.set(key)


class _MenuProxy(Mapping):
    def _d(self):
        return business_data(require_key())[0]
    def __getitem__(self, k): return self._d()[k]
    def __iter__(self): return iter(self._d())
    def __len__(self): return len(self._d())


class _ByIdProxy(Mapping):
    def _d(self):
        return business_data(require_key())[1]
    def __getitem__(self, k): return self._d()[k]
    def __iter__(self): return iter(self._d())
    def __len__(self): return len(self._d())


class _ActiveProxy(Mapping):
    def __getitem__(self, k):
        if k != "key":
            raise KeyError(k)
        return require_key()
    def __iter__(self): return iter(["key"])
    def __len__(self): return 1


MENU = _MenuProxy()          # chalti dukaan: items, labels, delivery...
MENU_BY_ID = _ByIdProxy()    # item id -> item
ACTIVE = _ActiveProxy()      # ACTIVE["key"] = chalti dukaan ka naam


def list_businesses():
    out = []
    for key in business_keys():
        b = read_business(key)
        out.append({"key": key, "type": b.get("type", key), "title": b.get("title", key), "name": b["name"],
                    "description": b.get("description", ""), "items": len(b["items"]),
                    "staff_screen": b["labels"]["staff_screen"],
                    "units": sorted({i.get("unit", "piece") for i in b["items"]}),
                    "order_types": [t["label"] for t in b["order_types"]], "phone": b.get("phone", "")})
    return out


# ---------- "People also buy" (isi dukaan ke purane orders se) ----------
def also_bought(item_ids, limit=6):
    """Jin orders mein cart wali cheezein thin, un mein aur kya aksar saath liya gaya. [(item_id, orders)]"""
    if not item_ids:
        return []
    q = ",".join("?" * len(item_ids))
    with connect() as con:
        rows = con.execute(
            f"SELECT b.item_id, COUNT(DISTINCT b.order_id) AS n FROM order_items a "
            f"JOIN order_items b ON a.order_id = b.order_id JOIN orders o ON o.id = a.order_id "
            f"WHERE o.business = ? AND o.status != 'cancelled' AND a.item_id IN ({q}) AND b.item_id NOT IN ({q}) "
            f"GROUP BY b.item_id ORDER BY n DESC LIMIT ?",
            (ACTIVE["key"], *item_ids, *item_ids, limit)).fetchall()
    return [(r["item_id"], r["n"]) for r in rows]


def popular_items(limit=6):
    """Isi dukaan ki sab se zyada bikne wali cheezein. [(item_id, orders)]"""
    with connect() as con:
        rows = con.execute(
            "SELECT i.item_id, COUNT(DISTINCT i.order_id) AS n FROM order_items i JOIN orders o ON o.id = i.order_id "
            "WHERE o.business = ? AND o.status != 'cancelled' GROUP BY i.item_id ORDER BY n DESC LIMIT ?",
            (ACTIVE["key"], limit)).fetchall()
    return [(r["item_id"], r["n"]) for r in rows]


def seed_stock(con):
    """Sab dukaanon ke items ka stock (pehli dafa)."""
    for key in business_keys():
        data = json.loads((BUSINESS_DIR / f"{key}.json").read_text(encoding="utf-8"))
        for item in data["items"]:
            con.execute("INSERT OR IGNORE INTO stock (item_id, quantity) VALUES (?, ?)", (item["id"], item.get("stock", 50)))

SCHEMA = """
CREATE TABLE IF NOT EXISTS stock (
    item_id TEXT PRIMARY KEY,
    quantity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    state      TEXT NOT NULL DEFAULT 'START',
    data       TEXT NOT NULL DEFAULT '{}'        -- cart, current item, order id (JSON)
);
CREATE TABLE IF NOT EXISTS orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    status          TEXT NOT NULL,   -- new, quoted, confirmed, ready, cancelled
    eta_minutes     INTEGER,
    order_type      TEXT,            -- dine-in, takeaway, delivery
    people          INTEGER,
    address         TEXT,
    subtotal        INTEGER NOT NULL DEFAULT 0,
    delivery_charge INTEGER NOT NULL DEFAULT 0,
    total           INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id   INTEGER NOT NULL,
    item_id    TEXT NOT NULL,
    name       TEXT NOT NULL,
    quantity   REAL NOT NULL,        -- 2 (burger) ya 1.5 (kg chicken)
    unit_price INTEGER NOT NULL,     -- price at the time of order (per piece / per kg)
    extras     TEXT NOT NULL,        -- JSON list of {name, price}
    line_total INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,   -- customers: phone (ya email agar phone nahi), staff: username
    name          TEXT NOT NULL,
    role          TEXT NOT NULL,          -- customer, kitchen, manager, admin
    password_hash TEXT NOT NULL,          -- password kabhi seedha save nahi hota
    salt          TEXT NOT NULL,
    created_at    TEXT NOT NULL
    -- baad mein add hue: active, email, google_id (neeche init() dekho)
);
CREATE TABLE IF NOT EXISTS reset_tokens (
    token_hash TEXT PRIMARY KEY,          -- asli link ka code save nahi hota, sirf us ka hash
    user_id    INTEGER NOT NULL,
    expires_at TEXT NOT NULL,             -- 30 minute baad link bekaar
    used       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tokens (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    text TEXT NOT NULL,
    buttons TEXT,
    sender TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def now():
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect():
    """`with connect() as con:` kaam khatam hone pe save (commit) aur connection band bhi."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    """Tables banao, aur pehli dafa business ki file se stock bhar do."""
    with connect() as con:
        con.executescript(SCHEMA)
        # Purani restaurant.db (Stage 1) mein yeh columns nahi the, to add kar do
        cols = {r["name"] for r in con.execute("PRAGMA table_info(orders)")}
        if "user_id" not in cols:
            con.execute("ALTER TABLE orders ADD COLUMN user_id INTEGER")
        if "customer_name" not in cols:
            con.execute("ALTER TABLE orders ADD COLUMN customer_name TEXT")
        if "business" not in cols:
            con.execute("ALTER TABLE orders ADD COLUMN business TEXT")
            con.execute("UPDATE orders SET business='restaurant'")
        if "confirmed_at" not in cols:      # "Where is my order?" ke liye: kab confirm hua
            con.execute("ALTER TABLE orders ADD COLUMN confirmed_at TEXT")
        if "number" not in cols:            # har dukaan ka apna order number (1, 2, 3 ...), id poore Servio ka
            con.execute("ALTER TABLE orders ADD COLUMN number INTEGER")
        if "table_no" not in cols:          # dine-in: kaunsi table book hui (Role 4)
            con.execute("ALTER TABLE orders ADD COLUMN table_no INTEGER")
        if "phone" not in cols:             # delivery: rider customer ko call kar sake
            con.execute("ALTER TABLE orders ADD COLUMN phone TEXT")
        for col in ("map_link TEXT", "rider_id INTEGER", "rider_name TEXT", "picked_at TEXT", "delivered_at TEXT",
                    "reminders TEXT", "rating INTEGER", "rated_at TEXT", "discount INTEGER", "promo_code TEXT",
                    "payment_method TEXT", "payment_ref TEXT", "payment_status TEXT"):     # cash / wallet, TID, unpaid/pending/paid
            if col.split()[0] not in cols:  # Google Maps location + delivery boy (rider)
                con.execute(f"ALTER TABLE orders ADD COLUMN {col}")
        icols = {r["name"] for r in con.execute("PRAGMA table_info(order_items)")}
        if "unit" not in icols:
            con.execute("ALTER TABLE order_items ADD COLUMN unit TEXT NOT NULL DEFAULT 'piece'")
        ucols = {r["name"] for r in con.execute("PRAGMA table_info(users)")}
        if "active" not in ucols:
            con.execute("ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
        if "email" not in ucols:
            con.execute("ALTER TABLE users ADD COLUMN email TEXT")
        if "google_id" not in ucols:
            con.execute("ALTER TABLE users ADD COLUMN google_id TEXT")
        if "business" not in ucols:      # staff/owner kis dukaan ka hai (khali = Servio ka apna staff, har dukaan)
            con.execute("ALTER TABLE users ADD COLUMN business TEXT")
        tcols = {r["name"] for r in con.execute("PRAGMA table_info(tokens)")}
        if "expires_at" not in tcols:
            con.execute("ALTER TABLE tokens ADD COLUMN expires_at TEXT")
        seed_stock(con)


# ---------------- users ----------------
def add_user(username, name, role, password_hash, salt, email=None, google_id=None, business=None):
    with connect() as con:
        cur = con.execute("INSERT INTO users (username, name, role, password_hash, salt, created_at, email, google_id, business) "
                          "VALUES (?,?,?,?,?,?,?,?,?)",
                          (username, name, role, password_hash, salt, now(), email, google_id, business))
        return cur.lastrowid


def find_user(username):
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    return dict(row) if row else None


def find_user_by_email(email):
    """Email se user dhoondo (email column, ya woh customer jis ka username hi email hai)."""
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE email=? OR username=? ORDER BY id LIMIT 1",
                          (email, email)).fetchone()
    return dict(row) if row else None


def find_user_by_google(google_id):
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE google_id=?", (google_id,)).fetchone()
    return dict(row) if row else None


def link_google(user_id, google_id, email):
    with connect() as con:
        con.execute("UPDATE users SET google_id=?, email=COALESCE(email, ?) WHERE id=?", (google_id, email, user_id))


def set_password(user_id, password_hash, salt):
    """Naya password. Saare purane logins (tokens) khatam, taake chori wala login bhi band ho jaye."""
    with connect() as con:
        con.execute("UPDATE users SET password_hash=?, salt=? WHERE id=?", (password_hash, salt, user_id))
        con.execute("DELETE FROM tokens WHERE user_id=?", (user_id,))


# ---------------- forgot password ----------------
def save_reset(token_hash, user_id, expires_at):
    with connect() as con:
        con.execute("UPDATE reset_tokens SET used=1 WHERE user_id=?", (user_id,))   # purane link bekaar
        con.execute("INSERT INTO reset_tokens (token_hash, user_id, expires_at) VALUES (?,?,?)",
                    (token_hash, user_id, expires_at))


def use_reset(token_hash):
    """Link sahi, naya aur expire na hua ho to user_id do, aur link ko 'used' kar do."""
    with connect() as con:
        row = con.execute("SELECT user_id FROM reset_tokens WHERE token_hash=? AND used=0 AND expires_at>?",
                          (token_hash, now())).fetchone()
        if not row:
            return None
        con.execute("UPDATE reset_tokens SET used=1 WHERE token_hash=?", (token_hash,))
    return row["user_id"]


def list_users(roles, business=None):
    """Staff ki list. Dukaan ka owner sirf apni dukaan ka staff dekhta hai; Servio admin (business khali) apna."""
    q = ",".join("?" * len(roles))
    where = "business=?" if business else "business IS NULL"
    params = [*roles, business] if business else roles
    with connect() as con:
        rows = con.execute(f"SELECT id, username, name, role, active, created_at FROM users WHERE role IN ({q}) AND {where} "
                           f"ORDER BY role, id", params).fetchall()
    return [dict(r) for r in rows]


def get_user(user_id):
    with connect() as con:
        row = con.execute("SELECT id, username, name, role, active, business FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None


def customer_history(user_id, before_id):
    """Staff screen ke liye: is customer ne is dukaan se pehle kitne orders liye, aur aakhri rating kya thi."""
    with connect() as con:
        n = con.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND business=? AND id<? "
                        "AND status IN ('confirmed','ready')", (user_id, ACTIVE["key"], before_id)).fetchone()[0]
        r = con.execute("SELECT rating FROM orders WHERE user_id=? AND business=? AND id<? AND rating IS NOT NULL "
                        "ORDER BY id DESC LIMIT 1", (user_id, ACTIVE["key"], before_id)).fetchone()
    return {"past_orders": n, "last_rating": r["rating"] if r else None}


def customer_email(user_id):
    """Customer ki email (notification ke liye). Phone se bana account ho to None."""
    with connect() as con:
        row = con.execute("SELECT username, email FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        return None
    return row["email"] or (row["username"] if "@" in row["username"] else None)


def set_active(user_id, active):
    with connect() as con:
        con.execute("UPDATE users SET active=? WHERE id=?", (1 if active else 0, user_id))
        if not active:
            con.execute("DELETE FROM tokens WHERE user_id=?", (user_id,))   # foran logout


def customers_summary(only_this_shop=False):
    """Har customer: kitne orders, kitna kharch, aakhri order kab."""
    with connect() as con:
        rows = con.execute("""
            SELECT u.id, u.name,
                   CASE WHEN u.username LIKE '%@%' THEN '' ELSE u.username END AS phone,
                   COALESCE(u.email, CASE WHEN u.username LIKE '%@%' THEN u.username END, '') AS email,
                   (u.google_id IS NOT NULL) AS google, u.created_at,
                   COUNT(o.id) AS orders, COALESCE(SUM(o.total), 0) AS spent, MAX(o.created_at) AS last_order
            FROM users u
            LEFT JOIN orders o ON o.user_id = u.id AND o.status IN ('confirmed', 'ready') AND o.business = ?
            WHERE u.role = 'customer'
            GROUP BY u.id
            HAVING ? = 0 OR COUNT(o.id) > 0
            ORDER BY (MAX(o.created_at) IS NULL), MAX(o.created_at) DESC, u.id DESC""", (ACTIVE["key"], int(only_this_shop))).fetchall()
    return [dict(r) for r in rows]


def all_orders(day=None, limit=300):
    """Chalte business ke orders ki history, naye pehle. 'day' ho to sirf us din ke."""
    biz = ACTIVE["key"]
    with connect() as con:
        if day:
            rows = con.execute("SELECT id FROM orders WHERE DATE(created_at)=? AND business=? ORDER BY id DESC LIMIT ?", (day, biz, limit))
        else:
            rows = con.execute("SELECT id FROM orders WHERE business=? ORDER BY id DESC LIMIT ?", (biz, limit))
        ids = [r["id"] for r in rows]
    return [get_order(i) for i in ids]


def save_token(token, user_id, expires_at=None):
    with connect() as con:
        con.execute("INSERT INTO tokens (token, user_id, created_at, expires_at) VALUES (?,?,?,?)", (token, user_id, datetime.now().isoformat(), expires_at))

def user_for_token(token):
    with connect() as con:
        row = con.execute("SELECT u.id, u.username, u.name, u.role, u.business, t.expires_at FROM users u JOIN tokens t ON u.id=t.user_id "
                          "WHERE t.token=? AND u.active=1", (token,)).fetchone()
        if not row:
            return None
        # Session timeout: time khatam ho gaya (ya purana token bina time ke) to token hata do -> dobara sign in
        if not row["expires_at"] or row["expires_at"] < datetime.now().isoformat():
            con.execute("DELETE FROM tokens WHERE token=?", (token,))
            return None
        user = dict(row)
        user.pop("expires_at")
        return user


def delete_token(token):
    with connect() as con:
        con.execute("DELETE FROM tokens WHERE token=?", (token,))


# ---------------- sessions ----------------
def get_session(sid):
    with connect() as con:
        row = con.execute("SELECT * FROM sessions WHERE session_id=?", (sid,)).fetchone()
        if not row:
            con.execute("INSERT INTO sessions (session_id) VALUES (?)", (sid,))
            return {"session_id": sid, "state": "START", "data": {}}
    return {"session_id": sid, "state": row["state"], "data": json.loads(row["data"])}


def save_session(s):
    with connect() as con:
        con.execute("UPDATE sessions SET state=?, data=? WHERE session_id=?",
                    (s["state"], json.dumps(s["data"]), s["session_id"]))


# ---------------- messages ----------------
def add_message(sid, sender, text, buttons=None):
    with connect() as con:
        cur = con.execute("INSERT INTO messages (session_id, sender, text, buttons, created_at) VALUES (?,?,?,?,?)",
                          (sid, sender, text, json.dumps(buttons or []), now()))
        return cur.lastrowid


def bot_messages_after(sid, after_id):
    with connect() as con:
        rows = con.execute("SELECT id, text, buttons FROM messages WHERE session_id=? AND sender='bot' AND id>? "
                           "ORDER BY id", (sid, after_id)).fetchall()
    return [{"id": r["id"], "text": r["text"], "buttons": json.loads(r["buttons"])} for r in rows]


# ---------------- stock ----------------
def get_stock():
    with connect() as con:
        return {r["item_id"]: r["quantity"] for r in con.execute("SELECT * FROM stock")}


def change_stock(item_id, delta):
    with connect() as con:
        con.execute("UPDATE stock SET quantity = MAX(quantity + ?, 0) WHERE item_id=?", (delta, item_id))


def set_stock(item_id, quantity):
    with connect() as con:
        con.execute("UPDATE stock SET quantity=? WHERE item_id=?", (quantity, item_id))


# ---------------- orders ----------------
def create_order(sid, lines, subtotal, user_id=None, customer_name=None):
    t = now()
    with connect() as con:
        number = con.execute("SELECT COALESCE(MAX(number), 0) + 1 FROM orders WHERE business=?",
                             (ACTIVE["key"],)).fetchone()[0]          # nayi dukaan ka pehla order = #1
        cur = con.execute("INSERT INTO orders (session_id, status, subtotal, total, created_at, updated_at, "
                          "user_id, customer_name, business, number) VALUES (?, 'new', ?, ?, ?, ?, ?, ?, ?, ?)",
                          (sid, subtotal, subtotal, t, t, user_id, customer_name, ACTIVE["key"], number))
        oid = cur.lastrowid
        con.executemany("INSERT INTO order_items (order_id, item_id, name, quantity, unit_price, extras, line_total, unit) "
                        "VALUES (?,?,?,?,?,?,?,?)",
                        [(oid, l["item_id"], l["name"], l["quantity"], l["unit_price"],
                          json.dumps(l["extras"]), l["line_total"], l.get("unit", "piece")) for l in lines])
    return oid


def update_order(oid, **fields):
    fields["updated_at"] = now()
    cols = ", ".join(f"{k}=?" for k in fields)
    with connect() as con:
        con.execute(f"UPDATE orders SET {cols} WHERE id=?", (*fields.values(), oid))


def get_order(oid):
    with connect() as con:
        o = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not o:
            return None
        items = con.execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
    d = dict(o)
    d["no"] = d.get("number") or d["id"]          # customer aur staff ko yehi number dikhta hai
    d["customer_phone"] = d.get("phone") or ""     # staff screen: delivery pe poora number, warna last 4
    if not d.get("map_link") and d.get("address"):  # location share nahi ki -> address Google Maps pe search
        d["map_link"] = "https://www.google.com/maps/search/?api=1&query=" + quote(d["address"] + ", Pakistan")
    d["items"] = [{**dict(i), "extras": json.loads(i["extras"])} for i in items]
    return d


def orders_with_status(statuses):
    q = ",".join("?" * len(statuses))
    with connect() as con:
        # Sirf chalte business ke orders (meat shop ke orders sweets ki kitchen mein nahi)
        ids = [r["id"] for r in con.execute(f"SELECT id FROM orders WHERE status IN ({q}) AND business=? ORDER BY id",
                                            [*statuses, ACTIVE["key"]])]
    return [get_order(i) for i in ids]


def daily_report(day):
    """Ek din ki report (purana naam, taake baaki code chalta rahe)."""
    return report_range(day, day)


def report_range(start, end):
    """Manager report: start se end tak (dono din shamil). Sirf confirmed/ready orders, sirf chalte business ke.
    Weekly = 7 din, monthly = 30 din (Role 7). "days" mein har din ki sales chart ke liye."""
    biz = ACTIVE["key"]
    done = "o.status IN ('confirmed','ready') AND DATE(o.created_at) BETWEEN ? AND ? AND o.business=?"
    args = (start, end, biz)
    with connect() as con:
        s = con.execute(f"SELECT COUNT(*) n, COALESCE(SUM(subtotal),0) items, COALESCE(SUM(delivery_charge),0) delivery, "
                        f"COALESCE(SUM(total),0) total FROM orders o WHERE {done}", args).fetchone()
        items = con.execute(f"SELECT oi.name, SUM(oi.quantity) qty, MAX(oi.unit) unit, SUM(oi.line_total) revenue "
                            f"FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE {done} "
                            f"GROUP BY oi.name ORDER BY revenue DESC", args).fetchall()
        types = con.execute(f"SELECT order_type, COUNT(*) n FROM orders o WHERE {done} GROUP BY order_type",
                            args).fetchall()
        per_day = {r["d"]: (r["n"], r["total"]) for r in con.execute(
            f"SELECT DATE(o.created_at) d, COUNT(*) n, COALESCE(SUM(total),0) total FROM orders o WHERE {done} "
            f"GROUP BY d", args)}
        cancelled = con.execute("SELECT COUNT(*) FROM orders WHERE status='cancelled' AND DATE(created_at) BETWEEN ? AND ? "
                                "AND business=?", args).fetchone()[0]
    days, d = [], date.fromisoformat(start)
    while d <= date.fromisoformat(end):
        n, total = per_day.get(d.isoformat(), (0, 0))
        days.append({"date": d.isoformat(), "orders": n, "total": total})
        d += timedelta(days=1)
    stock = get_stock()
    low = [{"name": MENU_BY_ID[i]["name"], "quantity": q, "unit": MENU_BY_ID[i].get("unit", "piece")}
           for i, q in stock.items() if i in MENU_BY_ID and q <= 5]
    with connect() as con:
        rt = con.execute("SELECT COUNT(rating) n, AVG(rating) avg FROM orders WHERE business=? AND rating IS NOT NULL "
                         "AND DATE(created_at) BETWEEN ? AND ?", (biz, start, end)).fetchone()
    rating = {"count": rt["n"], "avg": round(rt["avg"], 1) if rt["avg"] else None}
    with connect() as con:                          # Busy hours: kis ghante / kis din zyada orders
        hrs = {int(r["h"]): r["n"] for r in con.execute(
            f"SELECT strftime('%H', o.created_at) h, COUNT(*) n FROM orders o WHERE {done} GROUP BY h", args)}
        wds = {int(r["w"]): r["n"] for r in con.execute(
            f"SELECT strftime('%w', o.created_at) w, COUNT(*) n FROM orders o WHERE {done} GROUP BY w", args)}
        disc = con.execute(f"SELECT COALESCE(SUM(discount),0) FROM orders o WHERE {done}", args).fetchone()[0]
    names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    hours = [{"hour": h, "orders": hrs.get(h, 0)} for h in range(24)]
    weekdays = [{"day": names[w], "orders": wds.get(w, 0)} for w in (1, 2, 3, 4, 5, 6, 0)]
    return {"date": end, "start": start, "end": end, "business": MENU["name"], "orders": s["n"],
            "items_revenue": s["items"], "delivery": s["delivery"], "grand_total": s["total"], "cancelled": cancelled,
            "items": [dict(r) for r in items],
            "by_type": {(r["order_type"] or "not chosen"): r["n"] for r in types},
            "days": days, "low_stock": low, "rating": rating, "hours": hours, "weekdays": weekdays,
            "discounts": disc}


# ---------------- tables, purane orders (Role 3, 4, 5) ----------------
def orders_to_watch():
    """Saari dukaanon ke woh orders jin pe automatic message ja sakta hai: staff ne jawab nahi diya (new),
    ya ban raha hai (confirmed) aur time guzar sakta hai."""
    with connect() as con:
        ids = [r["id"] for r in con.execute("SELECT id FROM orders WHERE status IN ('new','confirmed') ORDER BY id")]
    return [get_order(i) for i in ids]


def rider_orders():
    """Delivery orders jo abhi ghar nahi pohanche: banne wale (confirmed) aur ready."""
    with connect() as con:
        ids = [r["id"] for r in con.execute(
            "SELECT id FROM orders WHERE business=? AND order_type='delivery' AND status IN ('confirmed','ready') "
            "AND delivered_at IS NULL ORDER BY id", (ACTIVE["key"],))]
    return [get_order(i) for i in ids]


def delivered_today(rider_id=None):
    with connect() as con:
        q = ("SELECT id FROM orders WHERE business=? AND delivered_at IS NOT NULL AND DATE(delivered_at)=DATE('now','localtime')"
             + (" AND rider_id=?" if rider_id else "") + " ORDER BY delivered_at DESC")
        ids = [r["id"] for r in con.execute(q, (ACTIVE["key"], rider_id) if rider_id else (ACTIVE["key"],))]
    return [get_order(i) for i in ids]


def busy_tables(hours=2):
    """Woh tables jin pe abhi log baithe hain: is dukaan ke confirmed/ready dine-in orders, pichle 2 ghante ke."""
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    with connect() as con:
        rows = con.execute("SELECT table_no FROM orders WHERE business=? AND table_no IS NOT NULL "
                           "AND status IN ('confirmed','ready') AND created_at >= ?", (ACTIVE["key"], since)).fetchall()
    return {r["table_no"] for r in rows}


def customer_orders(user_id, limit=30, statuses=None):
    """Customer ke is dukaan ke orders, naye pehle."""
    q, args = "SELECT id FROM orders WHERE user_id=? AND business=?", [user_id, ACTIVE["key"]]
    if statuses:
        q += f" AND status IN ({','.join('?' * len(statuses))})"
        args += list(statuses)
    with connect() as con:
        ids = [r["id"] for r in con.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit))]
    return [get_order(i) for i in ids]


# ---------------- menu edit (Role 7: "Menu & prices" page) ----------------
def save_business(key, data):
    """Dukaan ki file dobara likho (pehle temp file, phir replace, taake aadhi file kabhi na bane)."""
    path = BUSINESS_DIR / f"{key}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    with _LOCK:
        _CACHE.pop(key, None)


def put_stock(item_id, quantity):
    with connect() as con:
        con.execute("INSERT INTO stock (item_id, quantity) VALUES (?, ?) "
                    "ON CONFLICT(item_id) DO UPDATE SET quantity=excluded.quantity", (item_id, quantity))


# --- AUTO BACKUP FEATURE - Daily at midnight ---
def backup_database():
    try:
        backup_dir = ROOT / "backups"
        backup_dir.mkdir(exist_ok=True)
        today = datetime.now().strftime("%Y-%m-%d")
        backup_file = backup_dir / f"backup_{today}.db"
        if DB_PATH.exists():
            shutil.copy2(DB_PATH, backup_file)
            print(f"✅ Backup created: {backup_file}")
            # 7 din purani files delete
            for file in backup_dir.glob("*.db"):
                import time
                if (time.time() - file.stat().st_mtime) > (7 * 24 * 3600):
                    file.unlink()
    except Exception as e:
        print(f"Backup failed: {e}")