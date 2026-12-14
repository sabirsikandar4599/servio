"""
OWNER: Member 8 (AI: LLM)

Customer ka TYPE kiya hua message samajhna (English ya Roman Urdu, spelling ghalat ho tab bhi):
  understand("bhai 2 chiken shwarma aur ek naan")
  -> {"intent": "order", "items": [{"item_id": "..shawarma", "quantity": 2, "size": None}, {"item_id": "..naan", "quantity": 1}],
      "missing": []}

Do tareeqe:
  1. Apna matcher (bina internet, foran): quantity ("2", "do", "aadha kilo") + item ka naam (spelling ghalat ho to bhi milta hai).
  2. Gemini (agar config.json mein key ho): jab apna matcher kuch na samjhe, tab AI se poocho.

Yaad rakho: AI kabhi price ya bill nahi batata. Sirf item_id aur quantity. Bill hamesha orders.py file se banata hai.
"""
import difflib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from . import config
from . import database as db

# ---------------- numbers (English + Roman Urdu) ----------------
NUM_WORDS = {
    "aik": 1, "ek": 1, "ik": 1, "one": 1, "single": 1,
    "do": 2, "doo": 2, "two": 2, "teen": 3, "tin": 3, "three": 3, "char": 4, "chaar": 4, "chār": 4, "four": 4,
    "panch": 5, "paanch": 5, "panj": 5, "five": 5, "chay": 6, "che": 6, "chhe": 6, "six": 6, "saat": 7, "seven": 7,
    "aath": 8, "ath": 8, "eight": 8, "nau": 9, "nine": 9, "das": 10, "dus": 10, "ten": 10,
    "darjan": 12, "dozen": 12,
    "aadha": 0.5, "adha": 0.5, "aadhi": 0.5, "adhi": 0.5, "pao": 0.25, "paao": 0.25, "quarter": 0.25,
    "derh": 1.5, "dairh": 1.5, "dhai": 2.5, "dhaai": 2.5,
}
# Yeh words item ke naam ka hissa nahi hote, hata do
FILLER = set("""bhai bhae yaar sir please plz pls mujhe muje mjhe hamein humein hume chahiye chahye chaiye chahiay
chaheye dedo de dena dein dijiye bhej bhejo bhejna send order karo kardo kar krdo krna karna kr wala wali wale
ki ka ke ko and aur or & + bhi hai hain h ji g kilo kg kgs kilogram litre liter ltr l pc pcs piece pieces plate
plates packet pack x i want need give me a an the some just bas mein me se of with kam zyada ziada thora thori""".split())
YES = {"yes", "y", "haan", "han", "ha", "haa", "ji", "jee", "ok", "okay", "theek", "thik", "confirm", "done", "sure", "g"}
NO = {"no", "nahi", "nai", "nhi", "nahin", "cancel", "na", "mat"}


# ---------------- Urdu likhai -> Roman (voice "اردو" se aaya text) ----------------
URDU_WORDS = {
    "ایک": "ek", "دو": "do", "تین": "teen", "چار": "char", "پانچ": "panch", "چھ": "che", "سات": "saat",
    "آٹھ": "aath", "نو": "nau", "دس": "das", "آدھا": "aadha", "آدھی": "aadhi", "پاؤ": "pao", "ڈیڑھ": "derh",
    "ڈھائی": "dhai", "کلو": "kilo", "درجن": "darjan", "لیٹر": "litre", "اور": "aur", "بس": "bas", "ہاں": "haan",
    "جی": "ji", "نہیں": "nahi", "آرڈر": "order", "کر": "kar", "کرو": "karo", "کردو": "kardo", "دے": "de",
    "مینیو": "menu", "چاہیے": "chahiye", "پلیٹ": "plate", "کپ": "cup", "بڑا": "large", "چھوٹا": "small",
    "ہاف": "half", "فل": "full", "کہاں": "kahan", "ہے": "hai", "میرا": "mera",
}
URDU_CHARS = {
    "ا": "a", "آ": "aa", "ب": "b", "پ": "p", "ت": "t", "ٹ": "t", "ث": "s", "ج": "j", "چ": "ch", "ح": "h",
    "خ": "kh", "د": "d", "ڈ": "d", "ذ": "z", "ر": "r", "ڑ": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh",
    "ص": "s", "ض": "z", "ط": "t", "ظ": "z", "ع": "a", "غ": "gh", "ف": "f", "ق": "q", "ک": "k", "ك": "k",
    "گ": "g", "ل": "l", "م": "m", "ن": "n", "ں": "n", "و": "o", "ؤ": "o", "ہ": "h", "ۂ": "h", "ة": "h",
    "ھ": "h", "ء": "", "ئ": "i", "ی": "i", "ي": "i", "ے": "e", "ۓ": "e", "،": ",", "۔": ".", "؟": "?",
}
URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def romanize(text):
    """'دو زنگر برگر اور ایک کوک' -> 'do zngr brgr aur ek kok'. Vowels kam hon to bhi skeleton() milata hai.
    Jis text mein Urdu likhai na ho, woh waisa hi wapas."""
    if not re.search(r"[\u0600-\u06FF]", text or ""):
        return text
    text = re.sub(r"[\u064B-\u0652\u0670]", "", text.translate(URDU_DIGITS))     # zer, zabar, pesh hatao
    out = []
    for w in re.split(r"(\s+)", text):
        if w.strip() and w in URDU_WORDS:
            out.append(URDU_WORDS[w])
        else:
            if len(w) > 2 and w.endswith("ہ"):             # aakhir ka "ہ" aksar "a" bolta hai: قیمہ -> qima
                w = w[:-1] + "ا"
            out.append("".join(URDU_CHARS.get(ch, ch) for ch in w))
    return "".join(out)


def words(text):
    return re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())


def skeleton(w):
    """Roman Urdu mein har koi alag spelling likhta hai (chicken / chiken / chikan / chken).
    Vowels hata kar dhancha milao: sab 'chkn' ban jate hain."""
    w = w.lower().replace("ck", "k").replace("c", "k").replace("q", "k").replace("ph", "f").replace("j", "g")
    w = re.sub(r"(.)\1+", r"\1", w)              # "doodh" -> "dodh", "pizza" -> "piza"
    return re.sub(r"[aeiouyw]", "", w)             # "coke" / "kok" -> "kk", "qeema" / "qima" -> "km"


def close(a, b):
    """Do words kitne milte hain (0..1). 'chiken' ~ 'chicken', 'shwarma' ~ 'shawarma', 'chken' ~ 'chikan'."""
    if a == b:
        return 1.0
    if len(a) < 3 or len(b) < 3:
        return 0.0
    score = difflib.SequenceMatcher(None, a, b).ratio()
    sa, sb = skeleton(a), skeleton(b)
    if len(sa) >= 3 and len(sb) >= 3:
        score = max(score, 0.95 * difflib.SequenceMatcher(None, sa, sb).ratio())
    elif len(sa) == 2 and sa == sb:                # chhote words: "kok" = "coke", "qima" = "qeema"
        score = max(score, 0.8)
    return score


def num_word(w):
    """'char' / 'chaar' / 'chhar' -> 4. Number na ho to None."""
    if w in NUM_WORDS:
        return NUM_WORDS[w]
    if len(w) >= 4:                                # "chhar" ~ "char", "paanch" ~ "panch" (pehla harf same ho)
        for k, v in NUM_WORDS.items():
            if len(k) >= 3 and k[0] == w[0] and difflib.SequenceMatcher(None, w, k).ratio() >= 0.85:
                return v
    return None


def is_num(w):
    return bool(re.fullmatch(r"\d+(\.\d+)?", w)) or num_word(w) is not None


def name_words(item):
    return [w for w in words(item["name"]) if w not in FILLER and not w.replace(".", "").isdigit()] or words(item["name"])


def name_score(seg_words, item):
    """Customer ke words item ke naam se kitne milte hain (0..1).
    'chiken shwarma' ~ 'Chicken Shawarma' (pura naam), 'coke' ~ 'Coke ki bari botal' (customer ka har word naam mein)."""
    name_w = name_words(item)
    if not name_w or not seg_words:
        return 0.0
    match = lambda a, pool: max((close(a, b) for b in pool), default=0)
    hits = [match(nw, seg_words) for nw in name_w]
    full = sum(h for h in hits if h >= 0.78) / len(name_w)          # naam ka kitna hissa likha
    said = [match(sw, name_w) for sw in seg_words]
    cover = sum(1 for h in said if h >= 0.78) / len(seg_words)      # customer ke kitne words naam mein hain
    # Customer ke saare words naam mein mil gaye ("coke" -> "Coke ki bari botal"): jitna saaf mila utna zyada score
    part = 0.6 + 0.3 * sum(said) / len(said) if cover == 1 else 0
    return max(full, part) - 0.05 * sum(1 for h in said if h < 0.78)


def find_item(seg_words, items):
    """Sab se milta hua item. Do items barabar milein (jaise sirf 'chicken') to (None, [dono])."""
    scored = sorted(((name_score(seg_words, it), it) for it in items), key=lambda x: -x[0])
    if not scored or scored[0][0] < 0.6:
        return None, []
    top = [it for sc, it in scored if sc >= 0.6 and scored[0][0] - sc < 0.02]
    if len(top) > 1:
        return None, top[:4]
    return scored[0][1], []


def find_size(seg_words, item):
    for s in item.get("sizes") or []:
        sw = words(s["name"])
        if sw and all(any(close(x, y) >= 0.8 for y in seg_words) for x in sw):
            return s["id"]
    return None


def find_qty(seg_words, unit):
    """'2' / 'do' / 'aadha kilo' / '1.5 kg' -> number. Na mile to 1."""
    total = None
    for i, w in enumerate(seg_words):
        if w == "do" and i and seg_words[i - 1] in ("de", "kar", "kr", "bhej", "la", "bana", "pack"):
            continue                          # "de do" = please give, 2 nahi
        if re.fullmatch(r"\d+(\.\d+)?", w):
            q = float(w)
            if q > 50 and unit != "kg":       # "250 gram" jaisa, quantity nahi
                continue
            total = q
            break
        if num_word(w) is not None:
            total = num_word(w)
            if w in ("darjan", "dozen") and unit == "dozen":
                total = 1
            break
    if total is None:
        return 1
    if any(w in ("gram", "gm", "g", "grams") for w in seg_words) and total >= 50:
        total = total / 1000             # "500 gram" -> 0.5 kg
    return total


def split_parts(text):
    """'2 shawarma aur 1 naan, coke' -> ['2 shawarma', '1 naan', 'coke']"""
    t = text.lower()
    return [p.strip() for p in re.split(r",|;|\n|\s(?:aur|or|and|&|\+|plus)\s", t) if p.strip()]


def local_understand(text, items):
    found, missing = [], []
    local_understand.options = []
    for part in split_parts(text):
        seg = [w for w in words(part) if w not in FILLER]
        clean = [w for w in seg if not is_num(w)]
        if not clean:
            continue
        item, options = find_item(clean, items)
        if not item:
            if options:                            # do items barabar mile: customer se poochenge "Which one?"
                local_understand.options = [o["id"] for o in options]
            else:
                missing.append(part)
            continue
        found.append({"item_id": item["id"], "quantity": find_qty(words(part), item.get("unit", "piece")),
                      "size": find_size(clean, item)})
    return found, missing


# ---------------- Gemini (dono jagah use hota hai: menu setup aur chat) ----------------
DEFAULT_MODEL = "gemini-3.5-flash-lite"           # chhota aur tez: menu padhne aur order samajhne ke liye kaafi
_WORKING_MODEL = {}                                # Google ne naya model bataya to yaad rakho (server chalne tak)


def gemini_json(prompt, timeout=40):
    """Gemini se JSON jawab lo. Key na ho ya fail ho to None (code phir apne tareeqe se chalta hai)."""
    if os.environ.get("SERVIO_NO_AI"):               # tests: AI ke baghair
        return None
    s = config.load()
    key = (s.get("gemini_api_key") or "").strip()
    if not key:
        return None
    model = (s.get("gemini_model") or "").strip() or DEFAULT_MODEL
    model = _WORKING_MODEL.get(model, model)
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }).encode()
    for _ in range(2):                               # 2nd chakkar: Google ka bataya hua naya model
        out, err, body = _ask(model, key, payload, timeout)
        if out is not None or err is None:
            return out
        # "models/gemini-x is no longer available ... use models/gemini-y" -> gemini-y se dobara
        newer = re.search(r"use models/([\w.\-]+)", body or "")
        if err.code == 404 and newer and newer.group(1) != model:
            print(f"AI: model {model} is old, trying {newer.group(1)}. "
                  f"(Tip: write \"gemini_model\": \"{newer.group(1)}\" in config.json)")
            _WORKING_MODEL[(s.get("gemini_model") or "").strip() or DEFAULT_MODEL] = newer.group(1)
            model = newer.group(1)
            continue
        print(f"AI (Gemini) failed: {reason(err, body)}")
        return None
    return None


def _ask(model, key, payload, timeout):
    """Ek model se poocho. Returns (jawab, error, error ka text)."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    attempts = [  # kuch keys header se chalti hain, kuch "?key=" se. Dono try karo.
        urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "x-goog-api-key": key}),
        urllib.request.Request(url + "?key=" + urllib.parse.quote(key, safe=""), data=payload,
                               headers={"Content-Type": "application/json"}),
    ]
    for i, req in enumerate(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode())
            return json.loads(data["candidates"][0]["content"]["parts"][0]["text"]), None, ""
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode()
            except Exception:
                body = ""
            if e.code in (400, 401, 403) and i == 0:
                continue                             # doosra tareeqa try karo
            return None, e, body
        except Exception as e:                       # internet nahi, jawab ajeeb
            print(f"AI (Gemini) failed: {e}")
            return None, None, ""
    return None, None, ""


def reason(e, body=""):
    """Terminal mein samajh aane wali wajah."""
    try:
        msg = json.loads(body).get("error", {}).get("message", "")
    except Exception:
        msg = ""
    hint = {401: "API key is wrong or deleted. Make a new key in AI Studio and paste it in config.json.",
            403: "This key is not allowed to use Gemini. Make a new key in AI Studio.",
            404: "Model name is wrong. Leave \"gemini_model\" empty in config.json, or copy a model name from AI Studio.",
            429: "Free limit reached. Wait a minute and try again.",
            400: "Request or key not accepted."}.get(e.code, "")
    return f"HTTP {e.code}. {hint} {msg}".strip()


CHAT_PROMPT = """A customer is ordering from a shop by chat. The message may be English or Roman Urdu with spelling mistakes.
Match what they want to items in this list. Use ONLY these ids. Never invent items or prices.
Items: {menu}
Customer message: "{text}"
Return ONLY JSON: {{"items": [{{"item_id": str, "quantity": number, "size": str or null}}], "missing": [str]}}
"quantity" is a count, or kg/litre for items sold by weight/volume ("aadha kilo" = 0.5). Default 1.
"size" must be one of that item's size ids, or null if not said. Put anything you could not match in "missing"."""


def ai_understand(text, items):
    menu = [{"id": m["id"], "name": m["name"], "unit": m.get("unit", "piece"),
             **({"sizes": [s["id"] for s in m["sizes"]]} if m.get("sizes") else {})} for m in items]
    out = gemini_json(CHAT_PROMPT.format(menu=json.dumps(menu, ensure_ascii=False)[:8000], text=text[:300]), timeout=15)
    if not isinstance(out, dict):
        return None
    by_id = {m["id"]: m for m in items}
    found = []
    for it in out.get("items") or []:
        m = by_id.get(it.get("item_id"))
        if not m:
            continue
        try:
            q = float(it.get("quantity") or 1)
        except (TypeError, ValueError):
            q = 1
        size = it.get("size") if any(s["id"] == it.get("size") for s in m.get("sizes") or []) else None
        found.append({"item_id": m["id"], "quantity": q, "size": size})
    return found, [str(x) for x in out.get("missing") or []][:5]


def understand(text):
    """Customer ka likha hua order samjho. Kuch samajh na aaye to None."""
    items = db.MENU["items"]
    found, missing = local_understand(text, items)
    options = local_understand.options                 # "chicken" -> kaun sa? (biryani ya shawarma)
    if missing or not found:                          # apna matcher pura na samjha -> AI try karo
        ai = ai_understand(text, items)
        if ai and ai[0]:
            found, missing = ai
            options = []
    if not found and not options:
        return None
    return {"intent": "order", "items": found, "missing": missing, "options": options}
