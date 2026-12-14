// OWNER: Member 9 (AI: voice)
// Mic se order: browser ki Web Speech API (Chrome / Edge mein free) awaaz ko text banati hai,
// phir woh text bilkul typed order ki tarah chat mein jata hai (Role 8 wala matcher usay samajhta hai).
//
// Do zubaanein (mic ke saath wala button badalta hai):
//   اردو  -> "ur-PK": Urdu mein bolo. Text Urdu likhai mein aata hai; server usay Roman mein badal kar samajhta hai.
//   EN    -> "en-IN": English ya Roman Urdu (jaise "do zinger aur ek coke").

const VOICE_LANGS = [
  { code: "en-IN", label: "EN", name: "English / Roman Urdu" },
  { code: "ur-PK", label: "اردو", name: "Urdu" },
];

function voiceLang() {
  try { return localStorage.getItem("servio_voice_lang") || "en-IN"; } catch (e) { return "en-IN"; }
}

function setupVoice(micBtn, langBtn, onText, onMessage) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const showLang = () => {
    const l = VOICE_LANGS.find(x => x.code === voiceLang()) || VOICE_LANGS[0];
    if (langBtn) { langBtn.textContent = l.label; langBtn.title = `Voice language: ${l.name} (tap to change)`; }
  };
  showLang();
  if (langBtn) langBtn.onclick = () => {
    const i = VOICE_LANGS.findIndex(x => x.code === voiceLang());
    const next = VOICE_LANGS[(i + 1) % VOICE_LANGS.length];
    try { localStorage.setItem("servio_voice_lang", next.code); } catch (e) { /* ignore */ }
    showLang();
    onMessage(`Voice language: ${next.name}. Tap 🎤 and speak your order.`);
  };

  let rec = null;
  micBtn.onclick = () => {
    if (!SR) {
      onMessage("Voice ordering works in Google Chrome or Microsoft Edge. Please type your order, or open this page in Chrome.");
      return;
    }
    if (rec) { rec.stop(); return; }                 // dobara dabaya: sunna band
    rec = new SR();
    rec.lang = voiceLang();
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    micBtn.classList.add("listening");
    micBtn.setAttribute("aria-label", "Listening… tap to stop");
    rec.onresult = e => {
      const text = e.results[0][0].transcript.trim();
      if (text) onText(text);
    };
    rec.onerror = e => {
      const why = {
        "not-allowed": "Please allow the microphone: click the 🔒 lock next to the address bar, turn on Microphone, then try again.",
        "service-not-allowed": "Please allow the microphone in your browser settings, then try again.",
        "no-speech": "I did not hear anything. Tap 🎤 and speak a little louder.",
        "audio-capture": "No microphone found. Please check your mic, or type your order.",
        "network": "Voice needs the internet. Please check your connection, or type your order.",
      }[e.error];
      if (why) onMessage(why);
    };
    rec.onend = () => {
      rec = null;
      micBtn.classList.remove("listening");
      micBtn.setAttribute("aria-label", "Speak your order");
    };
    try { rec.start(); } catch (e) { rec = null; micBtn.classList.remove("listening"); }
  };
}

// Purane pages ke liye (pehle sirf yeh tha)
function startVoice(onText) {
  const btn = document.createElement("button");
  setupVoice(btn, null, onText, msg => alert(msg));
  btn.onclick();
}
