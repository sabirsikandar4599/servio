# Servio test checklist (Role 10)

Pehle automatic tests: `py -m unittest discover tests -v` → aakhir mein **OK** aana chahiye.
Phir yeh haath se check karo. Har line ke aage ✅ ya ❌ lagao, ❌ ho to screenshot lead ko bhejo.

## 1. Owner setup
- [ ] `localhost:8000` → **Create your chatbot** khulta hai
- [ ] Menu mein headings, sizes (`Small 800, Large 1600`), `per kg`, `darjan` sab preview mein sahi aate hain
- [ ] Preview mein item badla / hataya / add kiya → launch ke baad wahi nazar aata hai
- [ ] Launch → dukaan ka link milta hai, landing page ke **Live shops** mein dukaan aati hai
- [ ] Wohi email dobara → "already exists" error

## 2. Customer
- [ ] Dukaan ke link pe **Create account** (email) → chat khulti hai
- [ ] Buttons se order: Show menu → category → item → size → quantity → Place order
- [ ] Type: `2 chiken shwarma aur ek naan` → dono cart mein
- [ ] `chicken` → "Which one?" | `gifts` (category ka naam) → category khulti hai
- [ ] 🎤 `اردو`: "do zinger burger aur ek coke" bolo → cart mein | `EN` pe bhi
- [ ] Mic ki ijazat na do → saaf message aata hai
- [ ] Place order ke 2 minute ke andar **Change order** → cart wapas
- [ ] Staff time de → `haan` → confirm | `nahi` → cancel
- [ ] Dine-in → 3–4 people → "Table N is booked" | staff screen pe "Table N"
- [ ] Delivery → area → charge sahi → address + landmark → phone number (email wale account pe) → bill
- [ ] Delivery mein **📍 Share my location** → Allow → "Location saved" (ya Google Maps ka link paste karo)
- [ ] Staff screen pe delivery order ke saath poora phone number (📞) aur 📍 Map nazar aata hai
- [ ] Accounts → **Delivery boy (rider)** banao → rider login → sirf **Deliveries** page khulta hai
- [ ] Staff **Ready** kare → rider ko awaaz + "Ready to pick up" → **Pick up** → customer ko "on the way" → **Delivered** → customer ko "delivered"
- [ ] **Where is my order?** → minutes left | chat ke upar status patti
- [ ] **My orders** page pe order nazar aata hai
- [ ] Naya order → **Reorder last order** → pichla order cart mein
- [ ] Phone (Chrome mobile ya F12 → phone size) pe chat, My orders, landing theek dikhte hain

## 3. Staff screen
- [ ] Naya order awaaz ke saath aata hai | time button → customer ko message
- [ ] Delay +10 min → customer ko message | Ready → customer ko "ready" message
- [ ] Print ticket | low-stock laal patti (kisi item ka stock 3 karo)

- [ ] Rush time: order do, staff 3 min time na de → customer ko "shop is busy" | 10 min → "Wait more / Cancel order" | staff screen pe order laal + upar laal patti
- [ ] Confirm ke baad ready time guzar jaye aur Ready na dabao → customer ko "taking a little longer", staff pe "Late"

- [ ] Order Ready (ya Delivered) → chat mein ⭐ rating ke buttons → rating do → Report mein "Customer rating"
- [ ] Order bhejte waqt browser "Allow notifications" poochta hai → Allow → doosra tab kholo → staff Ready kare → popup aata hai

## 4. Owner / manager
- [ ] Report: Daily / Weekly / Monthly, chart, **Download CSV** Excel mein khulta hai
- [ ] Menu & prices: price badlo → chat ke bill mein nayi price | stock 0 → "sold out" + alternative
- [ ] Customers: sirf is dukaan ke customers | Accounts: staff banao → woh login kar sakta hai
- [ ] Orders: date filter, CSV
- [ ] Settings: promo FIRST10 (10%, first order) banao → chat mein greeting pe deal → cart mein `first10` likho → bill mein discount → doosre order pe "only for your first order"
- [ ] Report: Busy hours chart + busiest time | Staff screen: "New customer" / "2nd order" / "last time ⭐⭐"
- [ ] Settings: timings lagao (jaise abhi se 2 ghante baad khule) → chat mein "closed", order nahi jata → wapas "Open 24 hours"
- [ ] Settings: shop ka naam, ready-time buttons, delivery area / charge, tables badlo → Save → chat aur staff screen mein naya
- [ ] Settings: shop ka phone number likho → Save → chat ke upar 📞 Call, shop page pe "📞 Call ...", chat mein `call` likho → number + Call shop button (phone pe dabao → number dial hota hai)

## 5. Security
- [ ] Dukaan A ke owner se dukaan B ka `/staff` login → "belongs to another shop"
- [ ] Purana `manager` / `kitchen` account kisi dukaan mein login nahi hota
- [ ] Landing page pe admin ka link ya demo passwords nazar nahi aate
- [ ] `py -m backend.set_password <email> <naya>` → naye password se login

## Naye features (cart, People also buy, WhatsApp, sign in)
- [ ] `localhost:8000` kholo (sign out ho kar) → pehle Sign in page aata hai. "Own a shop?" box se /setup khulta hai
- [ ] Sign in ke baad saari dukaanein photo ke saath, search box, 💬 Order now / 📞 / 🟢 WhatsApp
- [ ] Laptop: chat ke daayein taraf 🛒 cart, item ka ✕ se hatao, Place order
- [ ] Mobile: neeche "🛒 2 · Rs 1,300" button → cart neeche se khulta hai
- [ ] Place order → "People also buy" popup → + Add → Place order now
- [ ] Chat ke upar 💬 WhatsApp (mobile number ho to) → WhatsApp chat khulti hai
- [ ] Settings → Payments: JazzCash / Easypaisa number + naam → Save
- [ ] Order confirm → pickup/delivery → bot poochta hai "How would you like to pay?" → Cash ya JazzCash / Easypaisa → TID likho → bill mein Payment line
- [ ] Staff screen: ticket pe "📱 JazzCash/Easypaisa · TID ..." + "check payment" → 💰 Mark paid → customer ko "payment received"
- [ ] Number na ho to: payment ka sawal nahi, bill mein "💵 Cash on delivery" / "💵 Pay at the counter"
