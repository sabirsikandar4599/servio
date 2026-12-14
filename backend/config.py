"""
OWNER: Member 2 (Backend: server + database + login)

Secret settings (Google Client ID, Gmail app password) yahan se aati hain.
Yeh settings project folder ki `config.json` file mein hoti hain, jo GitHub pe NAHI jati
(.gitignore mein hai). Naya member `config.example.json` ko copy karke `config.json` bana le.

Agar config.json nahi hai to bhi project chalega:
  - "Continue with Google" button nazar nahi aayega
  - Forgot password ka link email ke bajaye server ke terminal mein print hoga (demo mode)
"""
import json

from .database import ROOT

CONFIG_PATH = ROOT / "config.json"
DEFAULTS = {
    "google_client_id": "",     # Google Cloud Console -> Credentials -> OAuth client ID
    "gmail_address": "",        # jis Gmail se reset email jayegi
    "gmail_app_password": "",   # Google account -> Security -> App passwords (16 letters)
    "gemini_api_key": "",       # aistudio.google.com -> Get API key (free). Menu ko AI se samajhne ke liye
    "gemini_model": "",         # khali chhoro to default (gemini-2.5-flash-lite, tez). Timeout aaye to yehi rakho
}


def load():
    """Har dafa file parhte hain, taake config.json badlo to server restart na karna pare."""
    settings = dict(DEFAULTS)
    try:
        settings.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except ValueError:
        print("WARNING: config.json theek nahi likhi (JSON error). Default settings use ho rahi hain.")
    # Server (Render waghera) pe config.json nahi hoti: wahan environment variables se aati hain,
    # jaise GEMINI_API_KEY, GOOGLE_CLIENT_ID, GMAIL_ADDRESS, GMAIL_APP_PASSWORD, GEMINI_MODEL
    import os
    for k in DEFAULTS:
        if os.environ.get(k.upper()):
            settings[k] = os.environ[k.upper()]
    return {k: (str(v).strip() if v is not None else "") for k, v in settings.items()}


def google_client_id():
    return load()["google_client_id"]


def email_ready():
    s = load()
    return bool(s["gmail_address"] and s["gmail_app_password"])
