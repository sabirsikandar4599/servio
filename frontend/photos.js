// OWNER: Member 5 (Frontend). Dukaan ki cheezon ki professional photos (chat, dukaan ka pehla page, Menu & prices).
//
// 1) Owner ne item ki apni photo lagayi ho (Menu & prices -> Upload my own photo) to HAMESHA wohi.
// 2) Warna item ke NAAM se sample photo: "Coke" -> Coke ki photo, "Chicken whole" -> poori murgi.
//    Naam se na mile to category se, phir dukaan ki type se.
// Sample photos: Unsplash (free license, internet chahiye). Internet na ho to sirf rang nazar aate hain.

const PHOTO_ID = {
  // drinks
  coke: "1514218953589-2d7d37efd2dc", water: "1561041695-d2fadf9f318c", juice: "1650316710473-8b2ecdcd2b10",
  drink: "1579109788443-68073c1fd623", coffee: "1673568438355-6136a2034d4b", tea: "1753719056010-314f9d2b190d",
  milk: "1639151082235-406d8eb262b9",
  // fast food
  burger: "1594212699903-ec8a3eca50f5", pizza: "1716237389720-2c4fdabf0ac0", fries: "1526230427044-d092040d48dc",
  sandwich: "1768257164310-5f53c8d83a4e", broast: "1426869981800-95ebf51ce900",
  // desi
  desi: "1631515243349-e0cb75fb8d3a", bbq: "1521473717695-e8f5635b7f6a",
  // bakery, sweets
  cake: "1650229576497-67e1369cd432", croissant: "1702090888946-d330cd452f5e", bread: "1561406186-9fe502481035",
  // meat shop (kacha gosht)
  chicken: "1672787380735-2fb682c30b18", beef: "1448907503123-67254d59ca4f", meat: "1551028150-64b9f398f678",
  fish: "1664867002015-b9a98bbb03df",
  // other shops
  grocery: "1722639096482-4e1a805f9b0b", pharmacy: "1698365140635-42894e5e63b4", flowers: "1762424361024-766d1a44f54e",
  metal: "1709244596176-0e14b3b8a517", bolts: "1645462478540-48da832a8e16", clothes: "1679212622264-646085f5653f",
  shoes: "1560769629-975ec94e6a86", stationery: "1632822253110-15a6ea9a293c", mobile: "1677145503755-5a8c581671fe",
  cosmetics: "1512496015851-a90fb38ba796", shop: "1566651787053-7574c08b1a9f",
};

// Pehle jo rule mile, wohi. Pakki hui cheezein (karahi, tikka, broast) kache gosht se PEHLE.
const PHOTO_WORDS = [
  // drinks
  [/\bcoke|cola|pepsi|sprite|7 ?up|fanta|mirinda|\bdew\b|soft ?drink|cold ?drink|\bsoda\b/, "coke"],
  [/\bwater\b|aquafina|nestle|mineral/, "water"],
  [/juice|lemonade|fresh lime|orange|anaar|mango shake/, "juice"],
  [/coffee|cofee|capp?uc+ino|latte|espresso|mocha|americano/, "coffee"],
  [/\bchai\b|\btea\b|doodh pati|kahwa|qehwa/, "tea"],
  [/margarit|mojito|mocktail|slush|\bshake\b|smoothie/, "drink"],
  [/\blassi\b|\bmilk\b|doodh|dahi|yog|cheese|butter|makhan|ghee/, "milk"],
  // fast food
  [/burger|zinger/, "burger"], [/pizza/, "pizza"], [/fries|chips/, "fries"],
  [/broast|fried chicken|wings|nuggets|crispy|strips/, "broast"],
  [/sandwi|club|shawarma|wrap|\broll\b|paratha roll/, "sandwich"],
  // desi (pakka hua)
  [/tikka|boti|kabab|kebab|bbq|seekh|grill|tandoori|malai/, "bbq"],
  [/biryani|pulao|karahi|qorma|korma|handi|nihari|haleem|curry|daal|\bdal\b|salan|paye|chanay/, "desi"],
  // bakery, sweets
  [/brownie|cake|pastry|dessert|ice ?cream|donut|cookie|mithai|gulab|jalebi|barfi|ladoo|halwa|kheer/, "cake"],
  [/croissant|\bpuff|patties|samosa/, "croissant"], [/bread|naan|roti|paratha|\bbun\b|rusk|kulcha/, "bread"],
  // kacha gosht
  [/chicken|murg|murgi|broiler|desi hen/, "chicken"],
  [/\bfish\b|machli|prawn|jheenga|rahu|pomfret/, "fish"],
  [/\bbeef\b|\bcow\b|steak/, "beef"],
  [/mutton|goat|bakra|lamb|qeema|keema|mince|gosht|meat|chops|ribs/, "meat"],
  // other shops
  [/medicine|tablet|panadol|syrup|capsule|vitamin|injection|bandage/, "pharmacy"], [/flower|rose|bouquet|gajra/, "flowers"],
  [/shoe|sneaker|jogger|sandal|chappal|slipper|\bheels?\b|\bboots?\b|khussa|peshawari/, "shoes"],
  [/shirt|kurta|shalwar|kameez|dupatta|\bsuits?\b|dress|jeans|trouser|\bpants?\b|jacket|hoodie|sweater|abaya|lawn|clothes|fashion|scarf|shawl|frock/, "clothes"],
  [/\bpens?\b|pencil|notebook|\bcopy\b|register|eraser|sharpener|marker|stapler|paper|\bfile\b|ruler|stationery|geometry|highlighter/, "stationery"],
  [/charger|cable|usb|earphone|earbud|airpod|headphone|handsfree|power ?bank|phone|mobile|\bcovers?\b|\bcase\b|protector|adapter|speaker/, "mobile"],
  [/lipstick|makeup|mascara|foundation|nail polish|eyeliner|kajal|lotion|perfume|serum|face ?wash|shampoo|cosmetic|blush|\bcompact\b/, "cosmetics"],
  [/\bnuts?\b|bolt|screw|nail|kil\b|washer|rivet|hinge|spanner|wrench|hammer|drill|tool/, "bolts"],
  [/steel|iron|lohe|loha|metal|pipe|\brods?\b|sariy?a|girder|channel|alumin|brass|copper|\bwire|tube|sheet|angle/, "metal"],
  [/sugar|cheeni|atta|flour|rice|chawal|soap|\boil\b|masala|vegetable|sabzi|fruit|egg|anda/, "grocery"],
];
const PHOTO_TYPE = { restaurant: ["desi", "bbq"], cafe: ["coffee", "cake"], bakery: ["bread", "cake"],
  meat_shop: ["meat", "chicken"], dairy: ["milk", "bread"], grocery: ["grocery", "milk"], general: ["shop"] };
const DRINK_PHOTOS = ["coke", "water", "juice", "coffee", "tea", "drink", "milk"];

function photoUrl(key, w = 1000) {
  return `https://images.unsplash.com/photo-${PHOTO_ID[key] || PHOTO_ID.shop}?auto=format&fit=crop&w=${w}&q=75`;
}

function matchPhoto(text) {
  const t = String(text || "").toLowerCase();
  const hit = PHOTO_WORDS.find(([re]) => re.test(t));
  return hit ? hit[1] : null;
}

// Ek item ki sample photo ka naam: pehle item ka naam, phir category, phir dukaan ki type
function photoFor(item, type) {
  return matchPhoto(item.name) || matchPhoto(item.category) || (PHOTO_TYPE[type] || PHOTO_TYPE.general)[0];
}

// Item ki photo ka link: owner ki apni photo ho to wohi
function itemPhoto(item, type, w = 700) {
  return item.photo || photoUrl(photoFor(item, type), w);
}

// Dukaan ki 2 sab se achi photos (bari tasveeron ke liye): jo cheez menu mein sab se zyada hai. Ek drink + ek khana.
function pickPhotos(type, items) {
  const count = {};
  for (const it of items) {
    const k = matchPhoto(it.name) || matchPhoto(it.category);
    if (k) count[k] = (count[k] || 0) + 1;
  }
  const keys = Object.keys(count).sort((a, b) => count[b] - count[a]);
  for (const k of PHOTO_TYPE[type] || PHOTO_TYPE.general) if (!keys.includes(k)) keys.push(k);
  const drink = k => DRINK_PHOTOS.includes(k);
  const second = keys.slice(1).find(k => drink(k) !== drink(keys[0])) || keys[1];
  return [keys[0], second];
}
