"""
Password bhool gaye? (Servio team ke liye, apne laptop pe)

VS Code terminal mein (server band karne ki zaroorat nahi):
    py -m backend.set_password owner@gmail.com naya_password

Shop owner, manager, staff ya customer, kisi ka bhi password badal deta hai (email ya username se).
"""
import sys

from . import auth
from . import database as db


def main():
    if len(sys.argv) != 3:
        print("Use: py -m backend.set_password <email or username> <new password>")
        return
    who, password = sys.argv[1].strip().lower(), sys.argv[2]
    if len(password) < 6:
        print("Password must be at least 6 characters.")
        return
    user = db.find_user(who) or db.find_user_by_email(who)
    if not user:
        print(f"No account found for {who}.")
        return
    digest, salt = auth.hash_password(password)
    db.set_password(user["id"], digest, salt)
    shop = user.get("business") or "Servio (no shop)"
    print(f"Done. New password set for {user['name']} ({user['role']}, {shop}).")


if __name__ == "__main__":
    main()
