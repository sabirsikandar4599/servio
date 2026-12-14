"""
OWNER: Lead + Member 8 (AI)

Dukaan ka owner khud apni dukaan banata hai (admin ki zaroorat nahi):
  1. Dukaan ka naam, business type aur menu / products (simple text) likhta hai
  2. Yeh file us text ko samajh kar items banati hai: naam, category, price, unit (kg, litre...), sizes
  3. Owner preview dekh kar theek karta hai, phir "Launch" -> nayi business file + owner ka account

Menu samajhne ke 2 tareeqe:
  - AI (Gemini): config.json mein "gemini_api_key" ho to. Roman Urdu, typos aur ajeeb format bhi samajhta hai.
  - Rules (bina AI): har line "Naam  price" ya "Naam: Small 800, Large 1200". AI na ho ya fail ho to yehi chalta hai.
AI sirf items ki list banata hai. Prices owner preview mein khud check karta hai, aur bill hamesha file se banta hai.
"""
import json
import re

from . import ai
from . import database as db

UNITS = ("piece", "pack", "dozen", "litre", "kg")
TYPES = ("restaurant", "cafe", "bakery", "meat_shop", "dairy", "grocery", "general")

# Business type ke liye keywords (owner "Other" likhe to andaza lagane ke liye)
TYPE_WORDS = {
    "restaurant": ["restaurant", "hotel", "dhaba", "biryani", "karahi", "bbq", "pizza", "burger", "fast food", "kitchen", "tikka"],
    "cafe": ["cafe", "coffee", "tea", "chai"],
    "bakery": ["bakery", "bakers", "sweet", "mithai", "cake", "confection"],
    "meat_shop": ["meat", "butcher", "qasai", "gosht", "chicken shop", "mutton", "beef"],
    "dairy": ["dairy", "milk", "doodh", "dahi"],
    "grocery": ["grocery", "mart", "kiryana", "karyana", "general store", "super store", "atta", "daal", "sabzi", "fruit"],
    "general": ["pharmacy", "medical", "chemist", "flower", "stationery", "book", "cosmetic", "mobile", "electronic",
                "garment", "cloth", "shoe", "toy", "gift", "hardware", "pet", "boutique", "salon", "perfume"],
}

UNIT_WORDS = {
    "kg": ["kg", "kilo", "kilogram", "per kg"],
    "litre": ["litre", "liter", "ltr", "per l"],
    "dozen": ["dozen", "darjan"],
    "pack": ["pack", "packet", "box"],
}
SIZE_WORDS = ["small", "regular", "medium", "large", "xl", "half", "full", "quarter", "single", "double",
              "pound", "lb", "cup", "mug", "glass", "bottle", "combo"]


def guess_type(shop_name, text=""):
    """Pehle dukaan ka naam dekho ("Ali Biryani House" -> restaurant), phir menu mein sab se zyada milne wale words."""
    name = (shop_name or "").lower()
    for key, words in TYPE_WORDS.items():
        if any(w in name for w in words):
            return key
    t = (text or "").lower()
    scores = {key: sum(t.count(w) for w in words) for key, words in TYPE_WORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"      # samajh na aaye to "Any other shop"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "item"


def to_int(s):
    try:
        return int(round(float(str(s).replace(",", ""))))
    except ValueError:
        return 0


def find_unit(text, default="piece"):
    """'Chicken per kg 820' / '2400/kg' -> kg. Lekin 'Atta 10kg bag' pack ka size hai, unit nahi."""
    t = " " + text.lower() + " "
    for unit, words in UNIT_WORDS.items():
        for w in words:
            # number ke saath chipka hua ("10kg", "1.5 litre") pack ka size hai, us ko chhor do
            if re.search(r"(?<![a-z0-9.])(?<!\d\s)" + re.escape(w) + r"(?![a-z])", t):
                return unit
    if re.search(r"\d\s*(kg|g|gm|ml|l|ltr|litre)(?![a-z])", t):
        return "pack"
    return default


def clean_name(name):
    name = re.sub(r"(?i)\b(rs\.?|pkr|price|/-)(?![a-z])", " ", name)
    # "per kg", "/kg", aur akela "kg" hatao; lekin "10kg", "1.5L" naam mein rehne do
    name = re.sub(r"(?i)(per\s+|/\s*)(kg|kilo|ltr|litre|liter|dozen|l)(?![a-z])", " ", name)
    name = re.sub(r"(?i)(?<![a-z0-9.])(?<!\d\s)(kg|kilo|ltr|litre|liter|dozen|darjan)(?![a-z])", " ", name)
    name = re.sub(r"(?i)\bper\b", " ", name)
    name = re.sub(r"[\s:\-–=|/.,]+$", "", name.strip())
    name = re.sub(r"^\s*(?:[•*\-–]+\s*|\d{1,2}[.)]\s+)(?=[A-Za-z0-9])", "", name)   # "1. ", "- ", "• " aage se hatao ("2 litre" nahi)
    name = re.sub(r"(?i)\b(wala|wali|wale)\b", " ", name)               # "2 litre wali pepsi" -> "2 litre pepsi"
    return re.sub(r"\s{2,}", " ", name).strip(" -:")


FILLER = re.compile(r"(?i)\b(aaj\s+k[ea]\s+rates?|today'?s?\s+rates?|new\s+rates?|rate\s*list|price\s*list|"
                    r"latest\s+rates?|sirf|only|fresh\s+stock)\b|[!?*#]+")
SIZE_AFTER = r"\s*(kg|kgs|kilo|kilogram|g|gm|gram|ml|l|ltr|litre|liter|pound|lb)(?![a-z])"
PER_UNIT = {"kg": "kg", "kgs": "kg", "kilo": "kg", "kilogram": "kg",
            "l": "litre", "ltr": "litre", "litre": "litre", "liter": "litre"}


def strip_filler(text):
    """'aaj ke rates!! aloo 120 kilo' -> 'aloo 120 kilo'"""
    t = FILLER.sub(" ", text or "")
    return re.sub(r"\s{2,}", " ", t).strip(" :-–")


def price_spots(chunk):
    """Woh numbers jo price ho sakte hain ("10kg" jaisa pack size nahi)."""
    return [m for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", chunk)
            if not re.match(SIZE_AFTER, chunk[m.end():], re.I)]


def pick_price(chunk):
    """(price, start, end, unit) ya None.
    'Atta 10kg bag 1350' -> 1350, pack   |   'aloo 120 kilo' / 'doodh 220 litre' -> 120 per kg / 220 per litre"""
    spots = price_spots(chunk)
    if spots:
        m = spots[-1]
        return to_int(m.group(0)), m.start(), m.end(), find_unit(chunk)
    # Sirf ek number jis ke baad kg/litre likha hai: woh price hai, aur unit "per kg / per litre"
    nums = list(re.finditer(r"\d[\d,]*(?:\.\d+)?", chunk))
    if not nums:
        return None
    m = nums[-1]
    price = to_int(m.group(0))
    if price < 20:                    # "Coke 1.5L" -> yeh size hai, price nahi
        return None
    word = re.match(SIZE_AFTER, chunk[m.end():], re.I).group(1).lower()
    unit = PER_UNIT.get(word, "pack")
    end = m.end() + re.match(SIZE_AFTER, chunk[m.end():], re.I).end()
    return price, m.start(), end, unit


# ---------------- rules (bina AI) ----------------
def parse_rules(text, default_category):
    items, category = [], default_category
    for raw in (text or "").splitlines():
        line = strip_filler(raw)
        if not line:
            continue
        # Heading: koi number nahi, ya ":" pe khatam
        if not re.search(r"\d", line) or (line.endswith(":") and not re.search(r"\d{2,}", line)):
            category = clean_name(line.rstrip(":")) or category
            continue
        # Sizes: "Pizza: Small 800, Medium 1200, Large 1600"
        if ":" in line:
            head, rest = line.split(":", 1)
            pairs = re.findall(r"([A-Za-z][A-Za-z0-9 .]*?)\s*(?:rs\.?\s*)?(\d[\d,]*)", rest, flags=re.I)
            if len(pairs) >= 2 and re.search(r"[A-Za-z]", head):
                sizes = [{"name": clean_name(n) or f"Option {i+1}", "price": to_int(p)} for i, (n, p) in enumerate(pairs)]
                sizes = [s for s in sizes if s["price"] > 0]
                if len(sizes) >= 2:
                    items.append({"name": clean_name(head), "category": category,
                                  "unit": find_unit(line), "sizes": sizes})
                    continue
        # Ek line mein kai items: "Zinger 650, Fries 250, Coke 180" ya "atta 1350 aur cheeni 165 kg"
        chunks = []
        for part in [p for p in re.split(r"[,;]", line) if p.strip()] or [line]:
            pieces = [c for c in re.split(r"(?i)\s+(?:aur|or|and|&|\+)\s+", part) if c.strip()]
            # "aur" se tabhi todo jab har hissay ki apni price ho ("Daal aur chawal 300" ek hi item hai)
            chunks += pieces if len(pieces) > 1 and all(pick_price(c) for c in pieces) else [part]
        if len(chunks) > 1 and not all(re.search(r"\d", c) for c in chunks):
            chunks = [line]
        for chunk in chunks:
            # "beef biryani half 380 full 650" -> ek item, 2 sizes
            sz = list(re.finditer(r"(?i)\b(" + "|".join(SIZE_WORDS) + r")\b\s*(?:rs\.?\s*)?(\d[\d,]*)", chunk))
            if len(sz) >= 2:
                name = clean_name(chunk[:sz[0].start()])
                if name:
                    items.append({"name": name, "category": category, "unit": find_unit(chunk),
                                  "sizes": [{"name": m.group(1).title(), "price": to_int(m.group(2))} for m in sz]})
                    continue
            found = pick_price(chunk)
            if not found:
                continue
            price, start, end, unit = found
            name = clean_name(chunk[:start] + " " + chunk[end:])
            if not name or price <= 0:
                continue
            items.append({"name": name, "category": category, "unit": unit, "price": price})
    return items


# ---------------- AI (Gemini) ----------------
AI_PROMPT = """You turn a shop owner's menu or product list into JSON for an ordering chatbot.
The text may be in English or Roman Urdu and may have spelling mistakes. Business type: {btype}.
Return ONLY JSON: {{"items": [{{"name": str, "category": str, "unit": one of {units}, "price": int,
"sizes": [{{"name": str, "price": int}}] (optional)}}]}}
Rules: use prices exactly as written (do not invent prices; skip items without a price). Fix obvious spelling
in names (e.g. "zingr" -> "Zinger"). Group items into short categories. Use "kg"/"litre"/"dozen" when the owner
sells by weight/volume/dozen, otherwise "piece" or "pack". If one item has several sizes with prices, put them in
"sizes" and set price to the smallest.
Menu text:
---
{text}
---"""


def parse_ai(text, btype):
    """Gemini se menu padhwao. Fail ho to None (phir rules chalte hain)."""
    out = ai.gemini_json(AI_PROMPT.format(btype=btype, units=list(UNITS), text=text[:6000]))
    items = out.get("items", []) if isinstance(out, dict) else None
    if out is not None and not items:
        print("AI menu reading gave no items, using rules instead.")
    return items if isinstance(items, list) and items else None


# ---------------- clean + build ----------------
def normalise(items, default_category):
    """AI ho ya rules, har item ko ek jaisa banao aur ghalat cheezein hatao."""
    out, seen = [], set()
    for it in items or []:
        name = clean_name(str(it.get("name", "")))[:60]
        if not name:
            continue
        unit = it.get("unit") if it.get("unit") in UNITS else "piece"
        sizes = []
        for s in it.get("sizes") or []:
            p = to_int(s.get("price", 0))
            n = clean_name(str(s.get("name", "")))[:30]
            if p > 0 and n:
                sizes.append({"name": n, "price": p})
        price = min((s["price"] for s in sizes), default=to_int(it.get("price", 0)))
        if price <= 0:
            continue
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        row = {"name": name, "category": (clean_name(str(it.get("category") or "")) or default_category)[:40],
               "unit": unit, "price": price}
        if len(sizes) >= 2:
            row["sizes"] = sizes
        out.append(row)
    return out[:200]


def template(btype):
    """Us business type ki tayyar file (labels, staff screen, order types, delivery)."""
    btype = btype if btype in TYPES else "general"
    return json.loads((db.TEMPLATE_DIR / f"{btype}.json").read_text(encoding="utf-8"))


def read_menu(text, btype):
    t = template(btype)
    default_cat = "Menu" if t["labels"]["catalog"] == "menu" else "Products"
    ai_items = parse_ai(text, btype)
    items = normalise(ai_items, default_cat) if ai_items else []
    used_ai = bool(items)
    if not items:
        items = normalise(parse_rules(text, default_cat), default_cat)
    return {"items": items, "used_ai": used_ai, "labels": t["labels"], "type": t["type"], "title": t["title"]}


def build_business(shop_name, btype, items):
    """Template + owner ke items -> nayi business file. Returns key."""
    t = template(btype)
    key = "shop_" + slug(shop_name)
    n, base = 2, key
    while key in db.business_keys():
        key = f"{base}_{n}"
        n += 1
    rows, used = [], set()
    for it in normalise(items, "Menu"):
        iid = f"{key}_{slug(it['name'])}"[:70]
        while iid in used:
            iid += "_x"
        used.add(iid)
        row = {"id": iid, "name": it["name"], "category": it["category"], "unit": it["unit"],
               "price": it["price"], "stock": 50, "extras": []}
        if it.get("sizes"):
            row["sizes"] = [{"id": slug(s["name"]), "name": s["name"], "price": s["price"]} for s in it["sizes"]]
        rows.append(row)
    data = {k: v for k, v in t.items() if k != "items"}
    data.update({
        "_owner": "Created by the shop owner on the Servio setup page.",
        "name": shop_name.strip()[:60],
        "title": t["title"],                    # "Restaurant", "Cafe" ... (type)
        "description": f"{t['title']} set up by its owner. {len(rows)} items.",
        "items": rows,
    })
    (db.BUSINESS_DIR / f"{key}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return key
