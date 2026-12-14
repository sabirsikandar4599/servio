"""
OWNER: Member 10 (Testing)

Servio ke automatic tests. Asli data (restaurant.db, aap ki dukaanein, config.json ki AI key) ko haath nahi lagate:
har dafa ek alag khali folder mein nayi database aur dukaanein banti hain.

Chalane ka tareeqa (VS Code terminal, project folder mein):
    py -m unittest discover tests -v

Sab "ok" aaye to sab theek. Koi "FAIL" ho to us test ka naam aur message lead ko bhejo.
"""
import os
import tempfile
import unittest
import warnings
from pathlib import Path

warnings.simplefilter("ignore", ResourceWarning)   # sqlite ke "unclosed database" warnings tests mein nahi chahiye

TMP = tempfile.mkdtemp(prefix="servio_test_")
os.environ["SERVIO_DB"] = str(Path(TMP) / "test.db")
os.environ["SERVIO_SHOPS"] = str(Path(TMP) / "shops")
os.environ["SERVIO_NO_AI"] = "1"            # tests mein Gemini nahi (internet / key ki zaroorat nahi)

from fastapi.testclient import TestClient   # noqa: E402

from backend import ai, main, onboarding    # noqa: E402

client = TestClient(main.app)

FLOWERS = """Bouquets
Red roses bouquet: Small 1500, Large 4000
Gajra 300, Phoolon ka haar 800
Gifts
Chocolate box 1800
Birthday card 250"""

DHABA = """Food
Chicken biryani 450
Beef biryani: Half 380, Full 650
Zinger burger 650
Chicken shawarma 300
Naan 30
Drinks
Coke 150
Doodh 220 litre"""


def make_shop(name, menu, email, btype="other"):
    r = client.post("/api/setup/read", json={"shop_name": name, "business_type": btype, "menu_text": menu})
    assert r.status_code == 200, r.text
    data = r.json()
    r = client.post("/api/setup/launch", json={"owner_name": "Owner", "email": email, "password": "secret12",
                                               "shop_name": name, "business_type": data["type"], "items": data["items"]})
    assert r.status_code == 200, r.text
    out = r.json()
    key = out["link"].split("/")[2]
    return key, {"X-Shop": key, "Authorization": f"Bearer {out['token']}"}


def customer(key, email):
    client.post("/api/signup", headers={"X-Shop": key}, json={"name": "Customer", "email": email, "password": "secret12"})
    r = client.post("/api/login", headers={"X-Shop": key},
                    json={"area": "customer", "username": email, "password": "secret12"})
    return {"X-Shop": key, "Authorization": f"Bearer {r.json()['token']}"}


def chat(h, text=None, action=None, value=""):
    body = {"text": text} if text else {"action": action, "value": value, "label": action}
    r = client.post("/api/chat", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


class MenuReading(unittest.TestCase):
    def test_sizes_units_and_aur(self):
        items = onboarding.normalise(onboarding.parse_rules(
            "aaj ke rates!!\naloo 120 kilo, doodh 220 litre\natta 10kg ka thaila 1350 aur sugar 165 kg\n"
            "beef biryani half 380 full 650\nanday darjan 420", "Menu"), "Menu")
        by = {i["name"]: i for i in items}
        self.assertEqual(by["aloo"]["unit"], "kg")
        self.assertEqual(by["doodh"]["unit"], "litre")
        self.assertEqual(by["atta 10kg ka thaila"]["unit"], "pack")
        self.assertEqual(by["sugar"]["price"], 165)
        self.assertEqual([s["price"] for s in by["beef biryani"]["sizes"]], [380, 650])
        self.assertEqual(by["anday"]["unit"], "dozen")

    def test_guess_type(self):
        self.assertEqual(onboarding.guess_type("Bhai Jan Dhaba"), "restaurant")
        self.assertEqual(onboarding.guess_type("City Pharmacy"), "general")


class Matching(unittest.TestCase):
    ITEMS = [{"id": "a", "name": "Chicken biryani", "unit": "piece"}, {"id": "b", "name": "Chicken shawarma", "unit": "piece"},
             {"id": "c", "name": "Coke ki bari botal", "unit": "piece"}, {"id": "d", "name": "Naan", "unit": "piece"},
             {"id": "e", "name": "Mutton qeema", "unit": "kg"}]

    def found(self, text):
        f, _ = ai.local_understand(ai.romanize(text), self.ITEMS)
        return [(x["item_id"], x["quantity"]) for x in f]

    def test_roman_urdu_typos(self):
        self.assertEqual(self.found("bhai 2 chiken shwarma aur ek naan de do"), [("b", 2), ("d", 1)])
        self.assertEqual(self.found("chhar naan"), [("d", 4)])
        self.assertEqual(self.found("aadha kilo qeema"), [("e", 0.5)])

    def test_urdu_script_voice(self):
        self.assertEqual(self.found("دو چکن بریانی اور ایک کوک"), [("a", 2), ("c", 1)])

    def test_ambiguous_asks(self):
        self.assertEqual(self.found("chicken"), [])
        self.assertEqual(set(ai.local_understand.options), {"a", "b"})


class FullOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key, cls.owner = make_shop("Test Dhaba", DHABA, "dhaba@test.com", "restaurant")
        cls.cust = customer(cls.key, "zee@test.com")

    def staff_eta(self, minutes=20):
        new = [o for o in client.get("/api/kitchen/orders", headers=self.owner).json() if o["status"] == "new"]
        client.post(f"/api/kitchen/orders/{new[0]['id']}/eta", headers=self.owner, json={"minutes": minutes})
        return new[0]["id"]

    def test_1_typed_order_dine_in_table_and_report(self):
        out = chat(self.cust, "2 chiken shwarma aur ek naan")
        self.assertIn("Rs 630", out["messages"][-1]["text"])
        chat(self.cust, "bas order kar do")
        oid = self.staff_eta()
        self.assertEqual(chat(self.cust, "haan")["state"], "ORDER_TYPE")
        chat(self.cust, "dine in")
        out = chat(self.cust, action="people", value="4")
        self.assertIn("Table", out["messages"][-1]["text"])
        status = chat(self.cust, action="status")["messages"][-1]["text"]
        self.assertIn("minutes left", status)
        rep = client.get("/api/report?period=weekly", headers=self.owner).json()
        self.assertEqual(rep["grand_total"], 630)
        self.assertEqual(len(rep["days"]), 7)
        mine = client.get("/api/my/orders", headers=self.cust).json()
        self.assertEqual(mine[0]["id"], oid)

    def test_2_change_and_reorder(self):
        chat(self.cust, action="new")
        out = chat(self.cust, action="reorder")
        self.assertIn("back in the cart", out["messages"][-1]["text"])
        chat(self.cust, action="place")
        out = chat(self.cust, "order change karna hai")
        self.assertEqual(out["state"], "CHOOSING")
        chat(self.cust, action="clear")

    def test_3_menu_edit_and_sold_out(self):
        menu = client.get("/api/menu", headers=self.owner).json()
        zinger = next(i for i in menu if i["name"].lower().startswith("zinger"))
        r = client.put(f"/api/menu/items/{zinger['id']}", headers=self.owner,
                       json={"name": zinger["name"], "category": zinger["category"], "unit": "piece", "price": 700, "stock": 0})
        self.assertEqual(r.status_code, 200)
        out = chat(self.cust, "1 zinger burger")
        self.assertIn("sold out", out["messages"][-1]["text"])
        low = client.get("/api/stock/low", headers=self.owner).json()
        self.assertIn(zinger["id"], [i["id"] for i in low])
        self.assertEqual(client.post("/api/menu/items", headers=self.cust, json={"name": "x", "price": 1}).status_code, 403)


class Security(unittest.TestCase):
    def test_shops_are_separate(self):
        a, owner_a = make_shop("Phool Nagar", FLOWERS, "flowers@test.com", "general")
        b, owner_b = make_shop("Other Shop", "Tea 50\nCake 300", "other@test.com", "cafe")
        cross = {**owner_a, "X-Shop": b}
        self.assertEqual(client.get("/api/kitchen/orders", headers=cross).status_code, 403)
        names = [i["name"] for i in client.get("/api/menu", headers={"X-Shop": a}).json()]
        self.assertIn("Gajra", names)
        self.assertNotIn("Tea", names)

    def test_each_shop_numbers_from_one(self):
        key, owner = make_shop("Number Shop", "Tea 50\nCake 300", "numbers@test.com", "cafe")
        cust = customer(key, "num@test.com")
        chat(cust, "2 tea")
        out = chat(cust, "bas order kar do")
        self.assertIn("Order #1 ", out["messages"][-1]["text"])

    def test_roles(self):
        key, owner = make_shop("Role Shop", "Tea 50\nCake 300", "roles@test.com", "cafe")
        client.post("/api/accounts", headers=owner, json={"name": "Ali", "username": "ali_staff", "password": "secret12", "role": "kitchen"})
        client.post("/api/accounts", headers=owner, json={"name": "Sara", "username": "sara_mgr", "password": "secret12", "role": "manager"})
        def login(u):
            t = client.post("/api/login", headers={"X-Shop": key}, json={"area": "staff", "username": u, "password": "secret12"}).json()["token"]
            return {"X-Shop": key, "Authorization": f"Bearer {t}"}
        staff, mgr = login("ali_staff"), login("sara_mgr")
        tea = next(i for i in client.get("/api/menu", headers=staff).json() if i["name"] == "Tea")
        self.assertEqual(client.post(f"/api/menu/items/{tea['id']}/stock", headers=staff, json={"stock": 0}).status_code, 200)
        self.assertEqual(client.put(f"/api/menu/items/{tea['id']}", headers=staff, json={"name": "Tea", "price": 1}).status_code, 403)
        self.assertEqual(client.get("/api/report", headers=staff).status_code, 403)
        for url in ("/api/report", "/api/orders", "/api/customers", "/api/accounts"):
            self.assertEqual(client.get(url, headers=mgr).status_code, 200, url)

    def test_servio_admin_fixed_password(self):
        # Asal password yahan nahi likha (GitHub pe jata hai). Sirf check: hash wohi fixed wala hai, purana admin123 nahi chalta.
        from backend import auth
        user = main.db.find_user("admin")
        self.assertEqual(user["password_hash"], auth.SERVIO_ADMIN["hash"])
        self.assertIsNone(user.get("business"))
        self.assertEqual(client.post("/api/login", json={"area": "staff", "username": "admin", "password": "admin123"}).status_code, 401)

    def test_staff_sign_in_from_any_page_goes_to_own_shop(self):
        key, owner = make_shop("Own Shop", "Tea 50\nCake 300", "ownshop@test.com", "cafe")
        other, _ = make_shop("Next Door", "Tea 60", "nextdoor@test.com", "cafe")
        r = client.post("/api/login", json={"area": "staff", "username": "ownshop@test.com", "password": "secret12"})
        self.assertEqual((r.status_code, r.json()["business"]), (200, key))          # Servio ka /staff
        r = client.post("/api/login", headers={"X-Shop": other},
                        json={"area": "staff", "username": "ownshop@test.com", "password": "secret12"})
        self.assertEqual((r.status_code, r.json()["business"]), (200, key))          # doosri dukaan ka page
        tok = {"Authorization": f"Bearer {r.json()['token']}"}
        self.assertEqual(client.get("/api/kitchen/orders", headers={**tok, "X-Shop": other}).status_code, 403)
        self.assertEqual(client.get("/api/kitchen/orders", headers={**tok, "X-Shop": key}).status_code, 200)

    def test_old_demo_staff_blocked(self):
        from backend import auth
        if not main.db.find_user("oldkitchen"):
            auth.create_user("oldkitchen", "Kitchen", "kitchen", "kitchen123")
        key, _ = make_shop("Third Shop", "Tea 50", "third@test.com", "cafe")
        r = client.post("/api/login", headers={"X-Shop": key},
                        json={"area": "staff", "username": "oldkitchen", "password": "kitchen123"})
        self.assertEqual(r.status_code, 403)


class DeliveryAndSettings(unittest.TestCase):
    def test_delivery_asks_phone_and_staff_sees_it(self):
        key, owner = make_shop("Delivery Dhaba", DHABA, "deliv@test.com", "restaurant")
        cust = customer(key, "rider@test.com")              # email se account: phone maloom nahi
        chat(cust, "1 chicken biryani")
        chat(cust, "bas order kar do")
        new = [o for o in client.get("/api/kitchen/orders", headers=owner).json() if o["status"] == "new"]
        client.post(f"/api/kitchen/orders/{new[0]['id']}/eta", headers=owner, json={"minutes": 20})
        chat(cust, "haan")
        chat(cust, action="type", value="delivery")
        out = chat(cust, action="area", value="Gulberg")
        self.assertIn("landmark", out["messages"][-1]["text"])
        out = chat(cust, "House 12 Street 4 near Jamia Masjid")
        self.assertEqual(out["state"], "PHONE")
        self.assertEqual(chat(cust, "abc")["state"], "PHONE")
        out = chat(cust, "0300-123 4567")
        self.assertEqual(out["state"], "DONE")
        self.assertIn("03001234567", out["messages"][-1]["text"])
        orders_ = client.get("/api/kitchen/orders", headers=owner).json()
        self.assertEqual(orders_[0]["customer_phone"], "03001234567")
        self.assertIn("google.com/maps", orders_[0]["map_link"])        # address se Maps search link

    def test_location_and_rider(self):
        key, owner = make_shop("Rider Dhaba", DHABA, "riders@test.com", "restaurant")
        r = client.post("/api/accounts", headers=owner, json={"name": "Bilal", "username": "bilal_rider",
                                                              "password": "secret12", "role": "rider"})
        self.assertEqual(r.status_code, 200, r.text)
        t = client.post("/api/login", headers={"X-Shop": key},
                        json={"area": "staff", "username": "bilal_rider", "password": "secret12"}).json()["token"]
        rider = {"X-Shop": key, "Authorization": f"Bearer {t}"}
        self.assertEqual(client.get("/api/kitchen/orders", headers=rider).status_code, 403)   # rider sirf deliveries
        cust = customer(key, "loc@test.com")
        chat(cust, "1 naan")
        chat(cust, "bas order kar do")
        oid = [o for o in client.get("/api/kitchen/orders", headers=owner).json() if o["status"] == "new"][0]["id"]
        client.post(f"/api/kitchen/orders/{oid}/eta", headers=owner, json={"minutes": 10})
        chat(cust, "haan")
        chat(cust, action="type", value="delivery")
        chat(cust, action="area", value="Gulberg")
        out = chat(cust, action="location", value="31.520400,74.358700")
        self.assertIn("Location saved", out["messages"][-1]["text"])
        chat(cust, "House 5, near park")
        chat(cust, "03211234567")
        self.assertEqual(client.post(f"/api/rider/orders/{oid}/pickup", headers=rider).status_code, 400)  # abhi ready nahi
        client.post(f"/api/kitchen/orders/{oid}/ready", headers=owner)
        lst = client.get("/api/rider/orders", headers=rider).json()["orders"]
        self.assertEqual(lst[0]["map_link"], "https://www.google.com/maps?q=31.520400,74.358700")
        self.assertEqual(client.post(f"/api/rider/orders/{oid}/pickup", headers=rider).status_code, 200)
        self.assertEqual(client.post(f"/api/rider/orders/{oid}/delivered", headers=rider).status_code, 200)
        data = client.get("/api/rider/orders", headers=rider).json()
        self.assertEqual(data["orders"], [])
        self.assertEqual(data["delivered"][0]["id"], oid)
        msgs = client.get("/api/messages?after=0", headers=cust).json()["messages"]
        self.assertIn("delivered", msgs[-2]["text"])
        self.assertIn("rate", msgs[-1]["text"])                     # deliver ke baad rating ka sawal
        out = chat(cust, action="rate", value=msgs[-1]["buttons"][0]["value"])   # 5 stars
        self.assertIn("⭐⭐⭐⭐⭐", out["messages"][-1]["text"])
        rep = client.get("/api/report", headers=owner).json()
        self.assertEqual(rep["rating"], {"count": 1, "avg": 5.0})
        self.assertIn("already", chat(cust, action="rate", value=f"{oid}:1")["messages"][-1]["text"])

    def test_settings_page(self):
        key, owner = make_shop("Settings Cafe", DHABA, "settings@test.com", "restaurant")
        s = client.get("/api/settings", headers=owner).json()
        s.update(name="New Name Cafe", eta_options=[5, 25], tables=[2, 4],
                 areas=[{"name": "Johar Town", "km": 4}], max_km=12)
        r = client.put("/api/settings", headers=owner, json=s)
        self.assertEqual(r.status_code, 200, r.text)
        b = client.get("/api/business", headers={"X-Shop": key}).json()
        self.assertEqual(b["name"], "New Name Cafe")
        self.assertEqual(b["eta_options"], [5, 25])
        self.assertEqual(client.get("/api/settings", headers=owner).json()["tables"], [2, 4])
        self.assertEqual(client.put("/api/settings", headers=owner, json={**s, "name": "x"}).status_code, 400)
        cust = customer(key, "notowner@test.com")
        self.assertEqual(client.get("/api/settings", headers=cust).status_code, 403)

    def test_shop_phone_and_call_button(self):
        from datetime import datetime, timedelta
        from backend import reminders
        key, owner = make_shop("Call Dhaba", DHABA, "call@test.com", "restaurant")
        cust = customer(key, "callcust@test.com")
        self.assertIn("not added", chat(cust, "shop ka number do")["messages"][-1]["text"])
        s = client.get("/api/settings", headers=owner).json()
        self.assertEqual(s["phone"], "")
        self.assertEqual(client.put("/api/settings", headers=owner, json={**s, "phone": "abc"}).status_code, 400)
        r = client.put("/api/settings", headers=owner, json={**s, "phone": "0300-123 4567"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(client.get("/api/business", headers={"X-Shop": key}).json()["phone"], "03001234567")
        msg = chat(cust, "call")["messages"][-1]
        self.assertIn("03001234567", msg["text"])
        self.assertEqual(msg["buttons"], [{"label": "📞 Call shop", "action": "call", "value": "03001234567"},
                                          {"label": "💬 WhatsApp", "action": "whatsapp", "value": "923001234567"}])
        self.assertEqual(client.get("/api/business", headers={"X-Shop": key}).json()["whatsapp"], "923001234567")
        chat(cust, "2 naan")
        chat(cust, "bas order kar do")
        reminders.check(datetime.now() + timedelta(minutes=4))     # "busy" message ke saath Call button
        last = client.get("/api/messages?after=0", headers=cust).json()["messages"][-1]
        self.assertIn("busy", last["text"])
        self.assertEqual([b["action"] for b in last["buttons"]], ["call", "whatsapp"])
        client.put("/api/settings", headers=owner, json={**s, "phone": ""})      # number hatao
        self.assertEqual(client.get("/api/business", headers={"X-Shop": key}).json()["phone"], "")

    def test_cart_panel_and_people_also_buy(self):
        key, owner = make_shop("Cart Dhaba", DHABA, "cart@test.com", "restaurant")
        old = customer(key, "cartold@test.com")              # pehle ka order: naan + coke saath
        chat(old, "2 naan aur 1 coke")
        chat(old, "bas order kar do")
        cust = customer(key, "cartnew@test.com")
        self.assertEqual(client.get("/api/cart", headers=cust).json()["lines"], [])
        self.assertEqual(client.get("/api/suggest", headers=cust).json(), [])          # khali cart: kuch nahi
        chat(cust, "3 naan")
        cart = client.get("/api/cart", headers=cust).json()
        self.assertEqual([(l["name"], l["quantity"]) for l in cart["lines"]], [("Naan", 3)])
        self.assertTrue(cart["editable"])
        sug = client.get("/api/suggest", headers=cust).json()
        self.assertEqual(sug[0]["name"], "Coke")                                          # log naan ke saath coke lete hain
        self.assertEqual(sug[0]["why"], "People also buy this")
        r = client.post("/api/chat", headers=cust, json={"action": "quickadd", "value": sug[0]["id"]}).json()
        self.assertIn("1 x Coke", r["messages"][-1]["text"])
        r = client.post("/api/chat", headers=cust, json={"action": "remove", "value": "0"}).json()
        self.assertIn("Removed Naan", r["messages"][-1]["text"])
        self.assertEqual([l["name"] for l in client.get("/api/cart", headers=cust).json()["lines"]], ["Coke"])
        chat(cust, "bas order kar do")
        cart = client.get("/api/cart", headers=cust).json()
        self.assertEqual((cart["lines"], cart["editable"]), ([], False))                 # order gaya: cart khali
        self.assertEqual(client.get("/api/suggest", headers=cust).json(), [])

    def test_payment_cash_and_wallet(self):
        key, owner = make_shop("Pay Dhaba", DHABA, "pay@test.com", "restaurant")
        s = client.get("/api/settings", headers=owner).json()
        self.assertEqual(client.put("/api/settings", headers=owner, json={**s, "wallet_number": "12345"}).status_code, 400)

        def order_to_pickup(cust):
            chat(cust, "2 naan")
            chat(cust, "bas order kar do")
            oid = client.get("/api/my/orders", headers=cust).json()[0]["id"]
            client.post(f"/api/kitchen/orders/{oid}/eta", headers=owner, json={"minutes": 15})
            client.post("/api/chat", headers=cust, json={"action": "confirm"})
            return oid, client.post("/api/chat", headers=cust, json={"action": "type", "value": "takeaway"}).json()

        cash = customer(key, "paycash@test.com")             # sirf cash: seedha bill
        oid, r = order_to_pickup(cash)
        self.assertIn("Payment: 💵 Pay at the counter", r["messages"][-1]["text"])
        r = client.put("/api/settings", headers=owner, json={**s, "wallet_number": "0300-1234567", "wallet_name": "Ahmed Ali"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(client.get("/api/settings", headers=owner).json()["wallet_number"], "03001234567")
        wal = customer(key, "paywallet@test.com")             # JazzCash / Easypaisa: TID
        oid, r = order_to_pickup(wal)
        self.assertEqual([b["value"] for b in r["messages"][-1]["buttons"]], ["cash", "wallet"])
        r = client.post("/api/chat", headers=wal, json={"action": "pay", "value": "wallet"}).json()
        self.assertIn("03001234567", r["messages"][-1]["text"])
        self.assertIn("Transaction ID", chat(wal, "abc")["messages"][-1]["text"])         # ghalat TID
        r = chat(wal, "TID 0123 4567 8912")
        self.assertIn("TID 012345678912 (the shop will check it)", r["messages"][-1]["text"])
        order = client.get("/api/kitchen/orders", headers=owner).json()
        o = next(x for x in (order if isinstance(order, list) else order.get("orders", [])) if x["id"] == oid)
        self.assertEqual((o["payment_method"], o["payment_status"]), ("wallet", "pending"))
        self.assertEqual(client.post(f"/api/orders/{oid}/paid", headers=wal).status_code, 403)   # customer nahi kar sakta
        self.assertEqual(client.post(f"/api/orders/{oid}/paid", headers=owner).status_code, 200)
        msgs = client.get("/api/messages?after=0", headers=wal).json()["messages"]
        self.assertIn("received your payment", msgs[-1]["text"])

    def test_platform_sign_in_and_shop_list(self):
        key, owner = make_shop("List Dhaba", DHABA, "list@test.com", "restaurant")
        self.assertEqual(client.get("/signin").status_code, 200)                           # Servio pe pehle sign in
        self.assertEqual(client.get("/signup").status_code, 200)
        shop = next(s for s in client.get("/api/shops").json() if s["key"] == key)
        self.assertEqual(shop["chat"], f"/s/{key}/chat")
        self.assertEqual(client.get(shop["chat"]).status_code, 200)


class RushTime(unittest.TestCase):
    def test_reminders_busy_wait_cancel_and_late(self):
        from datetime import datetime, timedelta
        from backend import reminders
        key, owner = make_shop("Rush Dhaba", DHABA, "rush@test.com", "restaurant")
        cust = customer(key, "rushcust@test.com")
        chat(cust, "2 naan")
        chat(cust, "bas order kar do")
        now = datetime.now()
        reminders.check(now + timedelta(minutes=4))
        reminders.check(now + timedelta(minutes=5))            # dobara nahi bhejta
        msgs = client.get("/api/messages?after=0", headers=cust).json()["messages"]
        self.assertEqual(sum("busy" in m["text"] for m in msgs), 1)
        reminders.check(now + timedelta(minutes=11))
        msgs = client.get("/api/messages?after=0", headers=cust).json()["messages"]
        self.assertEqual([b["action"] for b in msgs[-1]["buttons"]], ["waitmore", "cancelwait"])
        out = chat(cust, action="cancelwait")
        self.assertIn("cancelled", out["messages"][-1]["text"])
        self.assertEqual(out["state"], "CHOOSING")
        # Late: confirm hua, ready time guzar gaya
        chat(cust, action="place")
        oid = [o for o in client.get("/api/kitchen/orders", headers=owner).json() if o["status"] == "new"][0]["id"]
        client.post(f"/api/kitchen/orders/{oid}/eta", headers=owner, json={"minutes": 10})
        chat(cust, "haan")
        reminders.check(datetime.now() + timedelta(minutes=13))
        msgs = client.get("/api/messages?after=0", headers=cust).json()["messages"]
        self.assertIn("longer", msgs[-1]["text"])


class ShopHours(unittest.TestCase):
    def test_closed_shop_does_not_take_orders(self):
        from datetime import datetime, timedelta
        key, owner = make_shop("Night Cafe", "Tea 50\nCake 300", "hours@test.com", "cafe")
        now = datetime.now()
        open_t = (now + timedelta(hours=2)).strftime("%H:%M")
        close_t = (now + timedelta(hours=4)).strftime("%H:%M")
        st = client.get("/api/settings", headers=owner).json()
        r = client.put("/api/settings", headers=owner, json={**st, "always_open": False,
                                                             "open_time": open_t, "close_time": close_t})
        self.assertEqual(r.status_code, 200, r.text)
        cust = customer(key, "night@test.com")
        self.assertIn("closed", chat(cust, action="greet")["messages"][-1]["text"])
        chat(cust, "2 tea")
        out = chat(cust, action="place")
        self.assertIn("closed", out["messages"][-1]["text"])
        self.assertEqual(client.get("/api/kitchen/orders", headers=owner).json(), [])
        st = client.get("/api/settings", headers=owner).json()
        self.assertFalse(st["always_open"])
        client.put("/api/settings", headers=owner, json={**st, "always_open": True})
        self.assertIn("sent", chat(cust, action="place")["messages"][-1]["text"])


class ShopTools(unittest.TestCase):
    def test_promo_busy_hours_and_customer_history(self):
        key, owner = make_shop("Promo Cafe", "Tea 50\nCake 300", "promo@test.com", "cafe")
        st = client.get("/api/settings", headers=owner).json()
        bad = client.put("/api/settings", headers=owner, json={**st, "promos": [{"code": "a b", "percent": 10}]})
        self.assertEqual(bad.status_code, 400)
        r = client.put("/api/settings", headers=owner, json={**st, "promos": [
            {"code": "first10", "percent": 10, "first_order": True},
            {"code": "BIG20", "percent": 20, "min_order": 1000}]})
        self.assertEqual(r.status_code, 200, r.text)
        cust = customer(key, "promocust@test.com")
        self.assertIn("FIRST10", chat(cust, action="greet")["messages"][-1]["text"])   # aaj ki deal
        chat(cust, "2 cake")
        self.assertIn("at least", chat(cust, "BIG20")["messages"][-1]["text"])         # Rs 600 < 1000
        self.assertIn("applied", chat(cust, "promo first10")["messages"][-1]["text"])
        chat(cust, action="place")
        new = [o for o in client.get("/api/kitchen/orders", headers=owner).json() if o["status"] == "new"][0]
        self.assertEqual((new["discount"], new["total"]), (60, 540))
        self.assertEqual(new["history"]["past_orders"], 0)                                # naya customer
        client.post(f"/api/kitchen/orders/{new['id']}/eta", headers=owner, json={"minutes": 10})
        self.assertIn("Discount (FIRST10): -Rs 60", client.get("/api/messages?after=0", headers=cust).json()["messages"][-1]["text"])
        chat(cust, "haan")
        rep = client.get("/api/report", headers=owner).json()
        self.assertEqual(rep["discounts"], 60)
        self.assertEqual(sum(h["orders"] for h in rep["hours"]), 1)
        self.assertEqual(len(rep["weekdays"]), 7)
        chat(cust, action="new")
        chat(cust, "1 tea")
        self.assertIn("first order", chat(cust, "FIRST10")["messages"][-1]["text"])      # doosri dafa nahi
        chat(cust, action="place")
        new = [o for o in client.get("/api/kitchen/orders", headers=owner).json() if o["status"] == "new"][0]
        self.assertEqual(new["history"]["past_orders"], 1)


if __name__ == "__main__":
    unittest.main()
