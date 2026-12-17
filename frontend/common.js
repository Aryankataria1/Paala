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

async function getJSON(path, opts) {
  const res = await fetch(`${API}${path}`, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
const postJSON = (path, body) => getJSON(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

// ---------- voice out: Polly mp3 when deployed, browser voice locally ----------
let currentAudio = null;
function speak(text, audioUrl) {
  stopSpeaking();
  if (audioUrl) {
    currentAudio = new Audio(audioUrl);
    return currentAudio.play();
  }
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "hi-IN";
  u.rate = 0.95;
  const v = speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("hi"));
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}
function stopSpeaking() {
  if (currentAudio) { currentAudio.pause(); currentAudio = null; }
  if (window.speechSynthesis) speechSynthesis.cancel();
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
function listen(mic, onText, onStatus = () => {}) {
  if (useTranscribe && window.MediaRecorder) return recordAndTranscribe(mic, onText, onStatus);
  if (!Recognition) return onStatus("Voice input is not available in this browser");
  const rec = new Recognition();
  rec.lang = "hi-IN";
  rec.interimResults = false;
  mic.classList.add("live");
  onStatus("सुन रहा हूं… बोलिए");
  rec.onresult = (e) => onText(e.results[0][0].transcript);
  rec.onend = () => { mic.classList.remove("live"); onStatus(""); };
  rec.onerror = (e) => { mic.classList.remove("live"); onStatus(e.error === "not-allowed" ? "Microphone permission was denied" : ""); };
  rec.start();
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
const SUGGESTIONS = ["क्या आज रात सिंचाई करूं?", "कल रात पाला पड़ेगा?", "फसल की अवस्था क्या है?", "धुआं कब करना है?"];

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
      $(".replay", wait).onclick = () => speak(a.text, a.audio_url);
      speak(a.text, a.audio_url);
    } catch (e) {
      wait.textContent = `माफ़ कीजिए, जवाब नहीं मिल पाया (${e.message})`;
    }
  }

  form.onsubmit = (e) => { e.preventDefault(); ask(input.value); };
  root.querySelectorAll(".q-chip").forEach((b) => (b.onclick = () => ask(b.textContent)));
  if (!voiceInputAvailable()) mic.hidden = true;
  mic.onclick = () => listen(mic, ask, (t) => (status.textContent = t));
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
