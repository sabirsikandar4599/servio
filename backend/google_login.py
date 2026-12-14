"""
OWNER: Member 2 (Backend: server + database + login)

"Continue with Google" ka check. Browser Google se ek "credential" (ID token) leta hai
aur humein bhejta hai. Hum Google se poochte hain ke yeh token asli hai ya nahi.
Koi naya package nahi chahiye, sirf Python ka urllib. (Internet zaroori hai.)
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo?id_token="
GOOGLE_ISSUERS = ("accounts.google.com", "https://accounts.google.com")


def ask_google(credential):
    url = TOKENINFO_URL + urllib.parse.quote(credential)
    try:
        with urllib.request.urlopen(url, timeout=10) as res:
            return json.loads(res.read().decode())
    except urllib.error.HTTPError:
        raise HTTPException(401, "Google sign-in failed. Please try again.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise HTTPException(503, "Could not reach Google. Please check the internet connection.")


def verify(credential, client_id):
    """Sahi ho to {sub, email, name} do, warna error."""
    if not credential or len(credential) > 5000:
        raise HTTPException(400, "Missing Google sign-in data.")
    info = ask_google(credential)
    if info.get("aud") != client_id:                       # token humari website ke liye bana ho
        raise HTTPException(401, "This Google sign-in was not made for Servio.")
    if info.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(401, "Google sign-in failed. Please try again.")
    if int(info.get("exp", 0)) < time.time():
        raise HTTPException(401, "Google sign-in expired. Please try again.")
    if str(info.get("email_verified")).lower() != "true" or not info.get("email"):
        raise HTTPException(401, "Your Google email is not verified.")
    email = info["email"].strip().lower()
    return {"sub": info["sub"], "email": email, "name": (info.get("name") or email.split("@")[0]).strip()[:60]}
