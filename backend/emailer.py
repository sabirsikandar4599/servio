"""
OWNER: Member 2 (Backend: server + database + login)

Forgot password ki email. Gmail se bhejte hain (smtp.gmail.com).
config.json mein gmail_address aur gmail_app_password chahiye (README dekho).

Agar yeh set nahi, ya email na ja sake, to link server ke TERMINAL mein print hota hai.
Demo ke liye yeh kaafi hai: terminal se link copy karke browser mein khol lo.
"""
import smtplib
from email.message import EmailMessage

from . import config


def print_link(to, link, reason):
    print("\n" + "=" * 70)
    print(f"  PASSWORD RESET LINK for {to}  ({reason})")
    print(f"  {link}")
    print("=" * 70 + "\n", flush=True)


def send_reset(to, name, link, minutes):
    s = config.load()
    if not (s["gmail_address"] and s["gmail_app_password"]):
        print_link(to, link, "demo mode: Gmail not set up in config.json")
        return False
    msg = EmailMessage()
    msg["Subject"] = "Reset your Servio password"
    msg["From"] = f"Servio <{s['gmail_address']}>"
    msg["To"] = to
    msg.set_content(
        f"Assalam o alaikum {name},\n\n"
        f"Click this link to set a new password for your Servio account:\n{link}\n\n"
        f"The link works for {minutes} minutes and only once.\n"
        "If you did not ask for this, you can ignore this email.\n\nServio"
    )
    password = s["gmail_app_password"].replace(" ", "")
    errors = []
    # Pehle port 465 (SSL). Kuch WiFi / antivirus isay rokte hain, to phir port 587 (STARTTLS).
    for port in (465, 587):
        try:
            if port == 465:
                smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15)
            else:
                smtp = smtplib.SMTP("smtp.gmail.com", 587, timeout=15)
                smtp.starttls()
            with smtp:
                smtp.login(s["gmail_address"], password)
                smtp.send_message(msg)
            print(f"Reset email sent to {to} (port {port}).", flush=True)
            return True
        except smtplib.SMTPAuthenticationError:
            print_link(to, link, "email failed: wrong gmail_address or gmail_app_password in config.json")
            return False
        except (smtplib.SMTPException, OSError) as e:
            errors.append(f"port {port}: {e.__class__.__name__} {e}".strip())
    print_link(to, link, "email failed: " + " | ".join(errors))
    return False


def send_notice(to, subject, text):
    """Order ka update email pe (ready, rider on the way...). Gmail set na ho ya fail ho to chup chaap chhod do:
    chat mein message to pehle hi chala gaya hai."""
    s = config.load()
    if not (to and s["gmail_address"] and s["gmail_app_password"]):
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Servio <{s['gmail_address']}>"
    msg["To"] = to
    msg.set_content(text + "\n\nServio")
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(s["gmail_address"], s["gmail_app_password"].replace(" ", ""))
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as e:
        print(f"Order email to {to} failed: {e}", flush=True)
        return False
