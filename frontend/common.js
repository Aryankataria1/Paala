// Shared by the officer dashboard (index.html) and the farmer's page (farmer.html).
const API = window.PAALA_API;

const $ = (s, root = document) => root.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hhmm = (iso) => iso.slice(11, 16);

const LEVEL = {
  SEVERE: { en: "Severe frost", hi: "भारी पाला", short: "Severe" },
  WARNING: { en: "Frost warning", hi: "पाले की चेतावनी", short: "Warning" },
  WATCH: { en: "Frost watch", hi: "पाले की संभावना", short: "Watch" },
  SAFE: { en: "No frost risk", hi: "खतरा नहीं", short: "Safe" },
};
const ORDER = { SEVERE: 0, WARNING: 1, WATCH: 2, SAFE: 3 };
const STAGE_EN = (k) => (k || "").replace(/_/g, " ");

const WEEKDAY_HI = ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"];
const WEEKDAY_EN = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const dayOf = (iso) => new Date(iso + "T12:00:00");

// ---------- officer session (Amazon Cognito ID token, kept for this browser tab only) ----------
const officer = {
  get() {
    const t = JSON.parse(sessionStorage.getItem("paalaOfficer") || "null");
    return t && t.exp > Date.now() + 60e3 ? t : null;
  },
  set(t) { sessionStorage.setItem("paalaOfficer", JSON.stringify(t)); },
  clear() { sessionStorage.removeItem("paalaOfficer"); },
};

async function getJSON(path, opts = {}) {
  const t = officer.get();
  const headers = { ...(opts.headers || {}), ...(t ? { Authorization: `Bearer ${t.idToken}` } : {}) };
  const res = await fetch(`${API}${path}`, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) {  // API Gateway refused: not signed in, or the session ended
    officer.clear();
    const e = new Error("Please sign in as an officer to do this.");
    e.needsSignIn = true;
    throw e;
  }
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
const postJSON = (path, body) => getJSON(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

// ---------- voice out: Amazon Polly; the browser's Hindi voice only as a last resort ----------
// speak(text, audioUrl, {btn, refresh}): a second tap on the same button stops it.
// `refresh()` fetches a fresh Polly link (links expire after an hour, and fields shown in
// a list may not have one yet), so a Listen button never goes silent.
let currentAudio = null, currentBtn = null;

function setBtn(btn, state) {
  if (!btn) return;
  if (!btn.dataset.label) btn.dataset.label = btn.innerHTML;
  const hi = document.documentElement.lang === "hi";
  btn.classList.toggle("is-playing", state !== "idle");
  btn.innerHTML = state === "loading" ? (hi ? "… आवाज़ आ रही है" : "… loading voice")
    : state === "playing" ? (hi ? "■ रोकें" : "■ Stop") : btn.dataset.label;
}

function playUrl(url, btn) {
  const audio = new Audio(url);
  currentAudio = audio;
  audio.onended = () => { if (currentAudio === audio) stopSpeaking(); };
  return audio.play().then(() => {
    if (currentAudio !== audio) audio.pause();  // stopped while it was loading
    else setBtn(btn, "playing");
  });
}

async function speak(text, audioUrl, opts = {}) {
  const { btn = null, refresh = null } = opts;
  if (btn && btn === currentBtn) { stopSpeaking(); return; }
  stopSpeaking();
  currentBtn = btn;
  setBtn(btn, "loading");
  let url = audioUrl, refreshed = false;
  while (true) {
    if (!url && refresh && !refreshed) {
      refreshed = true;
      url = await refresh().catch(() => null);
    }
    if (!url || currentBtn !== btn) break;
    try { await playUrl(url, btn); return; } catch (e) { url = null; }
  }
  if (currentBtn !== btn) return;  // stopped meanwhile
  // On the live site only Amazon Polly speaks: the browser's own Hindi voice is robotic,
  // so it is used only for local previews without AWS.
  if (window.PAALA_AWS_TRANSCRIBE) { voiceFailed(btn); return; }
  browserVoice(text, btn);
}

function voiceFailed(btn) {
  currentBtn = null;
  setBtn(btn, "idle");
  if (!btn) return;
  const hi = document.documentElement.lang === "hi";
  btn.innerHTML = hi ? "↻ आवाज़ नहीं चली, फिर दबाएं" : "↻ Voice didn't start, tap again";
  setTimeout(() => { if (!btn.classList.contains("is-playing")) btn.innerHTML = btn.dataset.label; }, 4000);
}

async function browserVoice(text, btn) {
  if (!window.speechSynthesis) { setBtn(btn, "idle"); return; }
  let voices = speechSynthesis.getVoices();
  if (!voices.length) {  // Chrome loads the voice list after the page
    await new Promise((ok) => { speechSynthesis.onvoiceschanged = ok; setTimeout(ok, 1000); });
    voices = speechSynthesis.getVoices();
  }
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "hi-IN";
  u.rate = 0.9;
  const v = voices.find((x) => x.lang.toLowerCase().startsWith("hi"));
  if (v) u.voice = v;
  u.onend = u.onerror = () => { if (currentBtn === btn) stopSpeaking(); };
  setBtn(btn, "playing");
  speechSynthesis.speak(u);
}

function stopSpeaking() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null; }
  if (window.speechSynthesis) speechSynthesis.cancel();
  setBtn(currentBtn, "idle");
  currentBtn = null;
}

// ---------- voice in: Amazon Transcribe when the account has it, else the browser ----------
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let useTranscribe = false;
// What the deployed account can do right now (Transcribe, Bedrock, WhatsApp).
const paalaStatus = window.PAALA_AWS_TRANSCRIBE
  ? getJSON("/status").catch(() => ({}))
  : Promise.resolve({});
paalaStatus.then((s) => (useTranscribe = !!s.transcribe));
const voiceInputAvailable = () => !!Recognition || !!(window.PAALA_AWS_TRANSCRIBE && window.MediaRecorder);

let recorder = null;
// Browser speech recognition (Chrome, Android, Edge), used while Transcribe is unavailable.
// It shows what it hears as you speak, a second tap stops it, and every failure says why
// (before, the "end" event wiped the error message, so the mic looked dead).
let activeRec = null;
const MIC_ERRORS = {
  "not-allowed": "माइक की अनुमति नहीं मिली। ब्राउज़र में 🔒 पर क्लिक करके Microphone को Allow करें।",
  "service-not-allowed": "माइक की अनुमति नहीं मिली। ब्राउज़र में 🔒 पर क्लिक करके Microphone को Allow करें।",
  "audio-capture": "कोई माइक नहीं मिला। माइक जोड़कर फिर कोशिश करें, या सवाल लिखें।",
  "no-speech": "कुछ सुनाई नहीं दिया। माइक दबाकर फिर से बोलें।",
  "network": "इस ब्राउज़र में आवाज़ से पूछना नहीं चल रहा। Google Chrome में खोलें, या सवाल लिखें / ऊपर का सवाल दबाएं।",
  "language-not-supported": "इस ब्राउज़र में हिंदी आवाज़ पहचान नहीं है। Google Chrome में खोलें, या सवाल लिखें।",
};

function listen(mic, onText, onStatus = () => {}, onHeard = () => {}) {
  if (useTranscribe && window.MediaRecorder) return recordAndTranscribe(mic, onText, onStatus);
  if (activeRec) { activeRec.stop(); return; }  // second tap: stop and send what was heard
  if (!Recognition) return onStatus("इस ब्राउज़र में आवाज़ से पूछना नहीं चलता। Google Chrome में खोलें, या सवाल लिखें।");
  stopSpeaking();  // don't let Paala's own voice be heard as the question
  const rec = new Recognition();
  activeRec = rec;
  rec.lang = "hi-IN";
  rec.interimResults = true;
  rec.continuous = false;
  let finalText = "", failed = false;
  mic.classList.add("live");
  onStatus("🎙️ सुन रहा हूं… बोलिए (रोकने के लिए माइक फिर दबाएं)");
  rec.onresult = (e) => {
    let heard = "";
    for (const r of e.results) heard += r[0].transcript;
    if (e.results[e.results.length - 1].isFinal) finalText = heard;
    onHeard(heard);
  };
  rec.onerror = (e) => {
    failed = e.error !== "aborted";
    onStatus(MIC_ERRORS[e.error] || `आवाज़ नहीं पहचानी जा सकी (${e.error})। सवाल लिखकर पूछें।`);
  };
  rec.onend = () => {
    activeRec = null;
    mic.classList.remove("live");
    if (finalText.trim()) { onStatus(""); onText(finalText.trim()); }
    else if (!failed) onStatus(MIC_ERRORS["no-speech"]);
  };
  try { rec.start(); } catch (e) { activeRec = null; mic.classList.remove("live"); onStatus(`माइक शुरू नहीं हुआ: ${e.message}`); }
}

async function recordAndTranscribe(mic, onText, onStatus) {
  if (recorder) return recorder.stop(); // second tap stops recording
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const chunks = [];
  recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    recorder = null;
    mic.classList.remove("live");
    onStatus("Amazon Transcribe सुन रहा है…");
    const buf = await new Blob(chunks, { type: "audio/webm" }).arrayBuffer();
    let bin = "";
    new Uint8Array(buf).forEach((b) => (bin += String.fromCharCode(b)));
    try {
      const data = await postJSON("/transcribe", { audio_b64: btoa(bin), format: "webm" });
      onStatus("");
      onText(data.text);
    } catch (e) {
      onStatus(`Could not understand: ${e.message}`);
    }
  };
  mic.classList.add("live");
  onStatus("सुन रहा हूं… बोलिए (दोबारा दबाएं तो रुकेगा)");
  recorder.start();
  setTimeout(() => recorder && recorder.stop(), 8000); // max 8 s question
}

// ---------- Ask Paala: one chat widget for both pages ----------
const SUGGESTIONS = ["क्या आज रात सिंचाई करूं?", "कल रात पाला पड़ेगा?", "फसल की अवस्था क्या है?", "आज रात तापमान कितना जाएगा?"];

function mountChat(root, farmerId, getNight) {
  root.innerHTML = `
    <div class="suggest">${SUGGESTIONS.map((t) => `<button type="button" class="q-chip" lang="hi">${esc(t)}</button>`).join("")}</div>
    <div class="chat" aria-live="polite"></div>
    <p class="voice-status" aria-live="polite"></p>
    <form class="ask-form">
      <button type="button" class="mic" aria-label="Ask by voice" title="Ask by voice">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.92V21h2v-2.08A7 7 0 0 0 19 12h-2Z"/></svg>
      </button>
      <input name="q" lang="hi" autocomplete="off" placeholder="सवाल लिखें या माइक दबाकर बोलें">
      <button type="submit" class="send">${document.documentElement.lang === "hi" ? "पूछें" : "Ask"}</button>
    </form>`;
  const chat = $(".chat", root), form = $(".ask-form", root), input = $("input", form);
  const mic = $(".mic", form), status = $(".voice-status", root);

  const bubble = (who, html) => {
    const el = document.createElement("div");
    el.className = `bubble ${who}`;
    el.lang = "hi";
    el.innerHTML = html;
    chat.appendChild(el);
    el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    return el;
  };

  async function ask(question) {
    question = (question || "").trim();
    if (!question) return;
    input.value = "";
    bubble("me", esc(question));
    const wait = bubble("bot", '<span class="dots">…</span>');
    try {
      const { answer: a } = await postJSON("/ask", { farmer_id: farmerId, question, night: getNight() });
      wait.innerHTML = `${esc(a.text)}<small>${a.source === "bedrock" ? "Amazon Bedrock" : "Paala"}${a.audio_url ? " · voice: Amazon Polly" : ""}
        <button type="button" class="replay" aria-label="Play again">▶</button></small>`;
      const replay = $(".replay", wait);
      replay.onclick = () => speak(a.text, a.audio_url, { btn: replay });
      speak(a.text, a.audio_url, { btn: replay });
    } catch (e) {
      wait.textContent = `माफ़ कीजिए, जवाब नहीं मिल पाया (${e.message})`;
    }
  }

  form.onsubmit = (e) => { e.preventDefault(); ask(input.value); };
  root.querySelectorAll(".q-chip").forEach((b) => (b.onclick = () => ask(b.textContent)));
  // The mic stays visible everywhere: where voice input can't work, a tap explains why.
  mic.onclick = () => listen(mic, ask, (t) => (status.textContent = t), (heard) => (input.value = heard));
  return { ask };
}

// Five-night outlook strip, shared by both pages.
function outlookStrip(nights, hindi = false, firstIsToday = true) {
  if (!nights || !nights.length) return "";
  return `<ol class="outlook">${nights.map((n, i) => {
    const d = dayOf(n.night);
    const label = i === 0 && firstIsToday ? (hindi ? "आज" : "Tonight") : (hindi ? WEEKDAY_HI[d.getDay()] : WEEKDAY_EN[d.getDay()]);
    return `<li class="lv-${n.level}">
      <span class="o-day">${label}<small>${d.getDate()}</small></span>
      <span class="o-dot" title="${LEVEL[n.level].en}"></span>
      <span class="o-temp">${n.coldest_c.toFixed(0)}°</span>
      <span class="o-lvl">${hindi ? LEVEL[n.level].hi : LEVEL[n.level].short}</span>
    </li>`;
  }).join("")}</ol>`;
}
