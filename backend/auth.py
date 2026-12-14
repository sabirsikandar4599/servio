"""
OWNER: Member 2 (Backend: server + database)

Login aur sign up. Chaar tarah ke users hain:
  customer -> sirf order wali chat
  kitchen  -> kitchen screen
  manager  -> kitchen + report + customers + kitchen staff accounts
  admin    -> sab kuch + orders history + managers ke accounts

Password kabhi seedha database mein save nahi hota. Hum usay "hash" karte hain
(ek aisa code jis se asli password wapas nahi nikal sakta). Login pe naya hash
bana ke purane se milate hain.

Login ke baad user ko ek "token" milta hai (lamba random code). Har request ke
saath browser yeh token bhejta hai, is se server ko pata chalta hai ke yeh kaun hai.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Header, HTTPException

from . import config
from . import database as db
from . import emailer
from . import google_login


ROLES = ("customer", "kitchen", "rider", "manager", "admin")
STAFF_ROLES = ("kitchen", "rider", "manager", "admin")

# --- SESSION TIMEOUT - Yahan add karo ---
CUSTOMER_TIMEOUT = 1   # Customer = 1 ghanta
STAFF_TIMEOUT = 12     # Staff = 12 ghante

# Demo ke liye pehle se bane accounts. Real launch pe passwords zaroor badalna.
# GENERIC: sirf Servio ka admin (Servio team, sab dukaanein). Har dukaan ka staff us dukaan ka owner khud banata hai.
# Is ka password hamesha ek hi rehta hai (lead ko pata hai). Code mein sirf hash hai, asal password nahi.
SERVIO_ADMIN = {"username": "admin", "name": "Servio admin", "role": "admin",
                "salt": "5e7v10adm1n5a1t0f1xedservio2026",
                "hash": "88d9dde8c64804b755f7d9dc91bc5ce89176199184d3627465500d909cdbaeba"}


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return digest, salt


def create_user(username, name, role, password, email=None, google_id=None, business=None):
    if role not in ROLES:
        raise HTTPException(400, "Unknown role.")
    if db.find_user(username) or (email and db.find_user_by_email(email)):
        raise HTTPException(400, "This account already exists. Please sign in.")
    digest, salt = hash_password(password)
    return db.add_user(username, name, role, digest, salt, email=email, google_id=google_id, business=business)

CUSTOMER_TIMEOUT = timedelta(hours=1)    # customer 1 ghante baad logout
STAFF_TIMEOUT = timedelta(hours=12)      # staff 12 ghante baad logout
def start_session(user):
    token = secrets.token_urlsafe(32)
    if user["role"] == "customer":
        expires_delta = CUSTOMER_TIMEOUT
    else:
        expires_delta = STAFF_TIMEOUT

    expires_at = datetime.now() + expires_delta
    db.save_token(token, user["id"], expires_at.isoformat())
    return {
        "token": token,
        "name": user["name"],
        "role": user["role"],
        "username": user["username"],
        "business": user.get("business"),
    }
def seed_demo_accounts():
    """Servio admin hamesha maujood, aur us ka password hamesha wohi fixed (koi badal de to server start pe wapas)."""
    a = SERVIO_ADMIN
    user = db.find_user(a["username"])
    if not user:
        db.add_user(a["username"], a["name"], a["role"], a["hash"], a["salt"])
    elif user["password_hash"] != a["hash"] or user["salt"] != a["salt"] or user.get("business"):
        db.set_password(user["id"], a["hash"], a["salt"])


def login(username, password, area):
    """area = 'customer' (customer page) ya 'staff' (staff page: kitchen, manager, admin)."""
    user = db.find_user(username)
    if not user and "@" in username:
        user = db.find_user_by_email(username)       # customer email se bhi sign in kar sakta hai
    if not user:
        raise HTTPException(401, "Wrong username or password.")
    digest, _ = hash_password(password, user["salt"])
    if not hmac.compare_digest(digest, user["password_hash"]):
        raise HTTPException(401, "Wrong username or password.")
    allowed = ("customer",) if area == "customer" else STAFF_ROLES
    if user["role"] not in allowed:
        where = "the staff sign-in page" if area == "customer" else "the customer page"
        raise HTTPException(403, f"Please use {where} for this account.")
    if not user.get("active", 1):
        raise HTTPException(403, "This account has been turned off. Please contact the admin.")
    shop = user.get("business")
    if area == "staff" and user["role"] != "customer" and shop and shop != db.current_key() \
            and shop in db.business_keys():
        # Owner / staff ne galat page (Servio ka /staff ya doosri dukaan) se sign in kiya:
        # login de do, page khud unhein unki apni dukaan pe bhej deta hai (login.html). Har API phir bhi
        # sirf unki apni dukaan pe chalti hai (current_user -> check_shop).
        return start_session(user)
    check_shop(user)
    return start_session(user)


def check_shop(user):
    """Dukaan ka staff / owner sirf apni dukaan ke link pe kaam kar sakta hai."""
    shop = user.get("business")
    if user["role"] in ("kitchen", "rider", "manager") and not shop:
        # Purane demo accounts (manager / kitchen) kisi dukaan ke nahi: un se koi dukaan nahi khulni chahiye
        raise HTTPException(403, "This staff account is not linked to any shop. Please ask the shop owner for an account.")
    if user["role"] != "customer" and shop and shop != db.current_key():
        raise HTTPException(403, "This account belongs to another shop. Please use your shop's own link.")


# ---------------- Continue with Google (sirf customers) ----------------
def google_sign_in(credential):
    """
    Google button se aaya "credential" check karo. Sahi ho to:
      - pehle Google se bana account hai -> login
      - isi email ka account pehle se hai -> us se Google jor do, phir login
      - naya customer -> account banao (password ki zaroorat nahi), phir login
    """
    client_id = config.google_client_id()
    if not client_id:
        raise HTTPException(400, "Google sign-in is not set up yet.")
    info = google_login.verify(credential, client_id)
    user = db.find_user_by_google(info["sub"]) or db.find_user_by_email(info["email"])
    if user:
        if user["role"] != "customer":
            raise HTTPException(403, "Staff accounts must use the staff sign-in page.")
        if not user.get("active", 1):
            raise HTTPException(403, "This account has been turned off. Please contact the restaurant.")
        if not user.get("google_id"):
            db.link_google(user["id"], info["sub"], info["email"])
        return start_session(user)
    # Naya customer. Random password, kyun ke yeh Google se login karega.
    # Baad mein chahe to "Forgot password" se apna password bhi bana sakta hai.
    create_user(info["email"], info["name"], "customer", secrets.token_urlsafe(24),
                email=info["email"], google_id=info["sub"])
    return start_session(db.find_user(info["email"]))


# ---------------- Forgot password ----------------
RESET_MINUTES = 30


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def send_reset_link(email, site_url):
    """
    Email pe reset link bhejo. Jawab hamesha same hota hai (account ho ya na ho),
    taake koi yeh na jaan sake ke kaunsi email humare paas registered hai.
    """
    user = db.find_user_by_email(email)
    # Customer, ya dukaan ka owner (jis ne setup pe email di thi)
    owner = user and user["role"] == "admin" and user.get("business")
    if user and (user["role"] == "customer" or owner) and user.get("active", 1):
        token = secrets.token_urlsafe(32)
        expires = (datetime.now() + timedelta(minutes=RESET_MINUTES)).isoformat(timespec="seconds")
        db.save_reset(token_hash(token), user["id"], expires)
        link = f"{site_url.rstrip('/')}/reset?token={token}"
        emailer.send_reset(email, user["name"], link, RESET_MINUTES)


def reset_password(token, new_password):
    if len(new_password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters.")
    user_id = db.use_reset(token_hash(token))
    if not user_id:
        raise HTTPException(400, "This link has expired or was already used. Please ask for a new one.")
    digest, salt = hash_password(new_password)
    db.set_password(user_id, digest, salt)


def current_user(authorization: str = Header(default="")):
    """Har protected API isay use karti hai. 'Authorization: Bearer <token>' header se user nikalta hai."""
    token = authorization.removeprefix("Bearer ").strip()
    user = db.user_for_token(token) if token else None
    if not user:
        raise HTTPException(401, "Please sign in.")
    check_shop(user)
    user["token"] = token
    return user


def require(user, *roles):
    """Agar user ka role allowed nahi to rok do."""
    if user["role"] not in roles:
        raise HTTPException(403, "You do not have access to this page.")
    return user
