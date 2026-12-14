# API list

Yeh woh "zubaan" hai jis se pages server se baat karte hain. Koi API badalni ho to pehle Lead aur Member 2 se baat karo.

## Login

Har protected API ke saath header bhejna hai: `Authorization: Bearer <token>`

| API | Kaun | Kya karti hai |
|---|---|---|
| `POST /api/signup` `{ "name", "phone", "email", "password" }` | Naya customer | Account banao aur token do. Phone ya email, kam az kam ek |
| `POST /api/login` `{ "area", "username", "password" }` | Sab | Token do. area = "customer" (customer page) ya "staff" (kitchen, manager, admin). Customer: phone ya email |
| `GET /api/config` | Sab | `{ "google_client_id" }`. Khaali ho to Google button nahi dikhta |
| `POST /api/google` `{ "credential" }` | Customer | Google button ka token check karo, account banao/jodo, token do |
| `POST /api/forgot` `{ "email" }` | Customer | Reset link email karo (Gmail set nahi to terminal mein). Jawab hamesha `{ "ok": true }` |
| `POST /api/reset` `{ "token", "password" }` | Customer | Link wale token se naya password. 30 minute, sirf ek dafa |
| `POST /api/logout` | Sab | Token khatam |
| `GET /api/me` | Sab | Kaun login hai |

Jawab (signup / login): `{ "token": "...", "name": "Ali Khan", "role": "customer" }`

## Pages

`/` landing page · `/signin` customer sign in · `/signup` · `/forgot` · `/reset` · `/chat` · `/staff` (staff sign in) · `/kitchen` · `/report` · `/customers` · `/orders` · `/accounts` · `/business`

## Business (generic)

| API | Kaun | Kya karta hai |
|---|---|---|
| `GET /api/business` | Sab | Chalta business: `name`, `type`, `labels` (catalog, extras, staff_screen, staff_team, preparing, sales, tagline), `eta_options`, `order_types`, `delivery` (free_km, base_charge, per_km, max_km), `phone` (dukaan ka number, khali ho sakta hai) |
| `GET /api/businesses` | Admin | Saare businesses ki list + `active` |
| `POST /api/business` `{ "key": "meat_shop" }` | Admin | Business badlo (restaurant, meat_shop, grocery) |

Order items mein ab `unit` bhi hai (`piece`, `pack`, `dozen`, `litre`, `kg`), aur `quantity` 1.5 jaisi ho sakti hai.
Har order mein `business` (kis business ka order tha).

## Customer chat (sirf customer)

### `POST /api/chat`
Customer ne button dabaya ya kuch likha.

Button press:
```json
{ "action": "item", "value": "zinger", "label": "Zinger Burger · Rs 650" }
```
Typed message:
```json
{ "text": "hi" }
```
Jawab:
```json
{
  "state": "CHOOSING",
  "messages": [
    { "id": 12, "text": "Zinger Burger: Any extras?",
      "buttons": [ { "label": "Extra cheese +80", "action": "extra", "value": "cheese" } ] }
  ]
}
```

Button actions: `menu`, `cat`, `item`, `soldout`, `extra`, `qty`, `clear`, `place`, `confirm`, `cancel`, `type`, `people`, `new`

### `GET /api/messages?after=12`
Naye bot messages (jaise kitchen ka time). Chat page har 3 second poochta hai.

### `GET /api/menu`
Poora menu, har item ke `stock` ke saath.

## Kitchen (kitchen, manager, admin)

### `GET /api/kitchen/orders`
Orders jinka status `new`, `quoted` ya `confirmed` hai.

### `POST /api/kitchen/orders/{id}/eta`
```json
{ "minutes": 20 }
```
Chef ne time diya. Customer ko bill + time chala jata hai.

### `POST /api/kitchen/orders/{id}/ready`
Order tayyar. Customer ko message chala jata hai.

## Manager + admin

### `GET /api/report?day=2026-10-14`
Din ke orders, sales, top items, order types aur low stock.

### `GET /api/customers`
Har customer: naam, phone, email, Google se bana ya nahi, kitne orders, kitna kharch, aakhri order.

### `GET /api/accounts`
Staff accounts. Manager ko sirf kitchen staff, admin ko saara staff.

### `POST /api/accounts`
```json
{ "name": "Chef Bilal", "username": "bilal", "password": "bilal123", "role": "kitchen" }
```
Manager sirf `kitchen` bana sakta hai, admin `kitchen` aur `manager`.

## Admin only

### `GET /api/orders?day=2026-10-14`
Saare orders ki history (day na do to saare din).

### `POST /api/accounts/{id}/active`
```json
{ "active": false }
```
Staff account band ya chalu. Band hote hi us ka login khatam.

## Order status

`new` (kitchen ke time ka intezar) → `quoted` (customer ke confirm ka intezar) → `confirmed` (ban raha hai) → `ready`
Ya `cancelled`.

---

## Naye endpoints (generic v11)

Har dukaan wali request ke saath `X-Shop: <dukaan>` header jata hai (`auth.js` khud lagata hai).

| Method | URL | Kaun | Kya |
|---|---|---|---|
| GET | `/api/report?day=YYYY-MM-DD&period=daily\|weekly\|monthly` | manager, admin | Report; `days` = har din ki sales (chart) |
| POST | `/api/menu/items` | manager, admin | Naya item `{name, category, unit, price, stock, sizes:[{name, price}]}` |
| PUT | `/api/menu/items/{id}` | manager, admin | Item badlo (wohi body) |
| DELETE | `/api/menu/items/{id}` | manager, admin | Item hatao |
| POST | `/api/menu/items/{id}/photo` | manager, admin | Owner ki apni photo `{data: "data:image/jpeg;base64,..."}` (JPG/PNG/WebP, 2 MB tak). Jawab `{photo: "/media/<shop>/<id>.jpg?v=..."}` |
| DELETE | `/api/menu/items/{id}/photo` | manager, admin | Apni photo hatao (phir sample photo dikhegi) |
| GET | `/api/stock/low` | staff | Jo items 5 ya kam bache hain |
| GET | `/api/my/orders` | customer | Is dukaan ke apne orders (My orders, status patti) |

**Chat ke naye actions** (`POST /api/chat` mein `action`): `change` (2 minute ke andar order wapas cart mein),
`status` (Where is my order?), `reorder` (pichla order), `ok`. Typed text bhi yeh samajhta hai
("mera order kahan hai", "order change karna hai", "pichla order").

## Dukaan ka phone (📞 Call shop)
- `GET /api/settings` aur `PUT /api/settings` mein `phone` (owner / manager). Khali = koi number nahi. `0300-123 4567` -> `03001234567`; ghalat number pe 400.
- Chat mein customer "call" / "shop ka number do" likhe -> bot number batata hai aur button `{label: "📞 Call shop", action: "call", value: "<number>"}`. Yeh button server ko nahi jata: `chat.js` phone pe number dial karta hai (`tel:`).
- Rush time ke "busy" / "Wait more" / "late" messages ke saath bhi yehi button (agar number diya ho).

## Cart panel, "People also buy", WhatsApp, Servio sign in
- `GET /api/cart` (customer): `{lines: [{index, item_id, name, quantity, unit, extras, line_total}], subtotal, state, editable}`. Chat ke saath wala cart isi se banta hai.
- `GET /api/suggest` (customer): Place order se pehle popup. Pehle isi dukaan ke orders mein jo cheezein cart ke saath aksar li gayin ("People also buy this"), phir popular ("Popular here"), phir doosri category ki cheez ("Goes well with your order"). Sirf stock wali, max 3. Cart khali ya order chal raha ho to `[]`.
- `/api/chat` naye actions: `quickadd` (value = item id: 1 cheez seedha cart mein; size/flavour chahiye ho to poochta hai), `remove` (value = cart line ka index).
- `whatsapp` button (`{action: "whatsapp", value: "923001234567"}`): dukaan ka number mobile ho to Call ke saath. Server ko nahi jata: `chat.js` `https://wa.me/<number>` kholta hai (phone pe WhatsApp, laptop pe WhatsApp Desktop / Web).
- `GET /api/business` aur `GET /api/shops` mein `whatsapp` (aur `/api/shops` mein `key`, `chat`, `phone`).
- `/signin` aur `/signup` ab Servio ke apne page pe bhi: `/` kholo to pehle sign in, phir saari dukaanon ki list. Customer ka ek hi account har dukaan mein chalta hai.

## Payment: cash ya JazzCash / Easypaisa
- Settings (`GET/PUT /api/settings`): `wallet_number` (03xxxxxxxxx, khali = sirf cash) aur `wallet_name`.
- Order ke aakhir mein (order type ke baad): dukaan ne wallet diya ho to bot poochta hai: `{action: "pay", value: "cash"}` ya `"wallet"`. Wallet: bot number batata hai, customer Transaction ID (TID) likhta hai.
- Order mein naye columns: `payment_method` (cash / wallet), `payment_ref` (TID), `payment_status` (unpaid / pending / paid). Bill mein "Payment: ..." line.
- `POST /api/orders/{id}/paid` (kitchen, rider, manager, admin): staff ne paise check kar liye. Wallet ho to customer ko "payment received" message. Rider "Delivered" kare to cash order khud "paid".
