const API = window.PAALA_API;
const ORDER = { SEVERE: 0, WARNING: 1, WATCH: 2, SAFE: 3 };
const LEVEL_TEXT = {
  SEVERE: "Severe frost", WARNING: "Frost warning", WATCH: "Frost watch", SAFE: "No frost risk",
};
const FACTOR_TEXT = {
  clear_sky: "Clear sky · साफ आसमान",
  partly_clear: "Partly clear sky",
  calm_wind: "Calm air · शांत हवा",
  light_wind: "Light wind",
  dry_air: "Dry air · सूखी हवा",
  cold_surface: "Cold ground surface",
};
const COLORS = { SEVERE: "#ff5a4e", WARNING: "#ff9f2e", WATCH: "#f5d142", SAFE: "#3fd49a" };

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const hhmm = (iso) => iso.slice(11, 16);

// ---------- map ----------
const map = L.map("map", { zoomControl: false }).setView([28.9, 76.4], 7);
L.control.zoom({ position: "bottomleft" }).addTo(map);
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas";
L.tileLayer(`${ESRI}/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}`, {
  attribution: "Tiles &copy; Esri, HERE, Garmin, &copy; OpenStreetMap contributors", maxZoom: 16,
}).addTo(map);
L.tileLayer(`${ESRI}/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16 }).addTo(map);
const markers = L.layerGroup().addTo(map);

let results = [];
let activeId = null;
let currentNight = "tonight";
let failed = [];

// ---------- data ----------
async function load(night) {
  currentNight = night;
  $("#list").innerHTML = '<div class="loading">Scanning fields…</div>';
  $("#summary").innerHTML = "";
  $("#detail").hidden = true;
  $("#nightLabel").textContent = night === "demo"
    ? "Replaying the real weather of 11–12 Jan 2026, last winter's coldest night across these farms."
    : "Live forecast for tonight, 6 PM to 9 AM IST.";
  try {
    const res = await fetch(`${API}/scan?night=${night}`);
    if (!res.ok) throw new Error(`API ${res.status}`);
    const data = await res.json();
    results = data.results.filter((r) => !r.error)
      .sort((a, b) => ORDER[a.risk.level] - ORDER[b.risk.level] || b.risk.score - a.risk.score);
    failed = data.results.filter((r) => r.error);
    render();
  } catch (e) {
    $("#list").innerHTML = `<div class="error">Could not scan fields: ${esc(e.message)}</div>`;
  }
}

// ---------- render ----------
function render() {
  const counts = { SEVERE: 0, WARNING: 0, WATCH: 0, SAFE: 0 };
  results.forEach((r) => counts[r.risk.level]++);
  $("#summary").innerHTML = Object.entries(counts).map(([lvl, n]) =>
    `<div class="stat ${lvl}"><b>${n}</b><span>${lvl.toLowerCase()}</span></div>`).join("");

  const notice = failed.length
    ? `<div class="error">⚠ ${failed.length} field(s) could not be checked: ${esc(failed[0].error)}.
        <button class="retry">Retry</button></div>`
    : "";
  $("#list").innerHTML = notice + results.map((r) => {
    const f = r.farmer, k = r.risk;
    return `<button class="card" data-id="${esc(r.farmer_id)}">
      <span class="bar bg-${k.level}"></span>
      <span>
        <span class="who"><span lang="hi">${esc(f.name)}</span> · <span lang="hi">${esc(f.village)}</span></span>
        <span class="what" style="display:block">${esc(k.crop_en)} · ${esc(k.stage.replace("_", " "))}</span>
      </span>
      <span class="temp"><b>${k.coldest.canopy_c.toFixed(1)}°</b><small>crop at ${hhmm(k.coldest.time)}</small></span>
    </button>`;
  }).join("");
  document.querySelectorAll(".card").forEach((el) =>
    el.addEventListener("click", () => select(el.dataset.id)));
  const retry = document.querySelector(".retry");
  if (retry) retry.onclick = () => load(currentNight);

  markers.clearLayers();
  results.forEach((r) => {
    const icon = L.divIcon({ className: "", html: `<div class="pin ${r.risk.level} bg-${r.risk.level}"></div>`,
      iconSize: [18, 18], iconAnchor: [9, 9] });
    L.marker([r.farmer.lat, r.farmer.lon], { icon })
      .bindTooltip(`<span lang="hi">${esc(r.farmer.village)}</span> · ${r.risk.coldest.canopy_c.toFixed(1)}°C`,
        { className: "pin-label", direction: "top", offset: [0, -10] })
      .on("click", () => select(r.farmer_id))
      .addTo(markers);
  });
  if (results.length) map.fitBounds(results.map((r) => [r.farmer.lat, r.farmer.lon]), { padding: [60, 60], animate: false });
}

function select(id, animate = true) {
  activeId = id;
  const r = results.find((x) => x.farmer_id === id);
  if (!r) return;
  document.querySelectorAll(".card").forEach((el) => el.classList.toggle("active", el.dataset.id === id));

  const f = r.farmer, k = r.risk, c = k.coldest;
  const d = $("#detail");
  d.hidden = false;
  focusField(r, d, animate);
  d.innerHTML = `
    <button class="close" aria-label="Close">×</button>
    <span class="badge bg-${k.level}">${LEVEL_TEXT[k.level].toUpperCase()}</span>
    <h2><span lang="hi">${esc(f.name)}</span> · <span lang="hi">${esc(f.village)}</span></h2>
    <div class="sub">${esc(k.crop_en)} (<span lang="hi">${esc(k.crop_hi)}</span>) at ${esc(k.stage.replace("_", " "))} stage
      · frost damage below ${k.critical_c}°C</div>

    <div class="facts">
      <div class="fact"><b>${c.canopy_c.toFixed(1)}°C</b><span>coldest at crop, ${hhmm(c.time)}</span></div>
      <div class="fact"><b>${c.air_c.toFixed(1)}°C</b><span>air temp (forecast)</span></div>
      <div class="fact"><b>${k.score}</b><span>risk score / 100</span></div>
    </div>

    ${chart(k)}
    <div class="legend">
      <span><i style="background:#93a4c0"></i>Air (2 m)</span>
      <span><i style="background:${COLORS[k.level]}"></i>At crop (estimated)</span>
      <span><i style="background:#a5d8ff;height:0;border-top:2px dashed #a5d8ff"></i>Damage limit</span>
    </div>

    <div class="why">${c.factors.map((x) => `<span class="chip">${esc(FACTOR_TEXT[x] || x)}</span>`).join("")}</div>

    <div class="message-head">
      <h3>Message sent to farmer at 5 PM</h3>
      <button class="play">▶ सुनें / Listen</button>
    </div>
    <div class="message" lang="hi">${esc(r.advice.text)}</div>
    <div class="src">Written by ${r.advice.source === "bedrock" ? "Amazon Bedrock (Nova)" : "Paala's Hindi templates"}
      · ${r.audio_url ? `voiced by Amazon Polly${r.sent_at ? " · sent " + sentTime(r.sent_at) : ""}` : "browser voice (local preview)"}</div>

    <div class="ask">
      <h3>Ask Paala <span lang="hi">· पाला से पूछें</span></h3>
      <p class="ask-hint">The farmer can ask a question by voice. Paala answers in Hindi about their own field.</p>
      <div class="suggest">
        ${SUGGESTIONS.map((t) => `<button class="chip-btn" lang="hi">${esc(t)}</button>`).join("")}
      </div>
      <div class="chat" aria-live="polite"></div>
      <form class="ask-form">
        <button type="button" class="mic" aria-label="Ask by voice" title="Ask by voice">🎤</button>
        <input name="q" lang="hi" autocomplete="off" placeholder="सवाल पूछें… e.g. क्या सिंचाई करूं?">
        <button type="submit" class="send">Ask</button>
      </form>
    </div>`;
  d.querySelector(".close").onclick = () => { d.hidden = true; activeId = null; speechSynthesis.cancel(); };
  d.querySelector(".play").onclick = () => speak(r);
  setupAsk(d, r);
}

const sentTime = (ts) => new Date(ts * 1000).toLocaleString("en-IN",
  { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

// ---------- Ask Paala ----------
const SUGGESTIONS = ["क्या आज रात सिंचाई करूं?", "धुआं कब करना है?", "कितना नुकसान हो सकता है?"];
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
// Use Amazon Transcribe only when the deployed API says the account can call it.
let useTranscribe = false;
if (window.PAALA_AWS_TRANSCRIBE) {
  fetch(`${API}/status`).then((r) => r.json()).then((s) => (useTranscribe = !!s.transcribe)).catch(() => {});
}

function setupAsk(d, r) {
  const chat = d.querySelector(".chat");
  const form = d.querySelector(".ask-form");
  const input = form.querySelector("input");
  const mic = form.querySelector(".mic");

  const bubble = (who, text, extra = "") => {
    const el = document.createElement("div");
    el.className = `bubble ${who}`;
    el.lang = "hi";
    el.innerHTML = esc(text) + extra;
    chat.appendChild(el);
    d.scrollTo({ top: d.scrollHeight, behavior: "smooth" }); // scroll only the panel, never the page
    return el;
  };

  async function ask(question) {
    question = question.trim();
    if (!question) return;
    input.value = "";
    bubble("me", question);
    const wait = bubble("bot", "…");
    try {
      const res = await fetch(`${API}/ask`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ farmer_id: r.farmer_id, question, night: currentNight }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || res.status);
      const a = data.answer;
      wait.innerHTML = esc(a.text) +
        `<small>${a.source === "bedrock" ? "Amazon Bedrock" : "Paala rules"}${a.audio_url ? " · Amazon Polly" : ""}</small>`;
      speak({ advice: { text: a.text }, audio_url: a.audio_url });
    } catch (e) {
      wait.textContent = `Sorry, could not answer: ${e.message}`;
    }
  }

  form.onsubmit = (e) => { e.preventDefault(); ask(input.value); };
  d.querySelectorAll(".chip-btn").forEach((b) => (b.onclick = () => ask(b.textContent)));

  // Decide at click time: /status may answer after this panel opens.
  const browserListen = () => {
    const rec = new Recognition();
    rec.lang = "hi-IN";
    rec.interimResults = false;
    mic.classList.add("live");
    rec.onresult = (e) => ask(e.results[0][0].transcript);
    rec.onend = () => mic.classList.remove("live");
    rec.onerror = () => mic.classList.remove("live");
    rec.start();
  };
  if (!Recognition && !(window.PAALA_AWS_TRANSCRIBE && window.MediaRecorder)) {
    mic.hidden = true;
    return;
  }
  mic.onclick = () => {
    if (useTranscribe && window.MediaRecorder) return recordAndTranscribe(mic, input, ask);
    if (Recognition) return browserListen();
    input.placeholder = "Voice input is not available in this browser";
  };
}

let recorder = null;
async function recordAndTranscribe(mic, input, ask) {
  if (recorder) return recorder.stop(); // second click stops recording
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const chunks = [];
  recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
  recorder.ondataavailable = (e) => chunks.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    recorder = null;
    mic.classList.remove("live");
    input.placeholder = "Amazon Transcribe सुन रहा है…";
    const buf = await new Blob(chunks, { type: "audio/webm" }).arrayBuffer();
    let bin = "";
    new Uint8Array(buf).forEach((b) => (bin += String.fromCharCode(b)));
    try {
      const res = await fetch(`${API}/transcribe`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ audio_b64: btoa(bin), format: "webm" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error);
      ask(data.text);
    } catch (e) {
      input.placeholder = `Could not transcribe: ${e.message}`;
    }
  };
  mic.classList.add("live");
  recorder.start();
  setTimeout(() => recorder && recorder.stop(), 8000); // max 8 s question
}

// Centre the field in the part of the map not covered by the detail panel.
function focusField(r, panel, animate) {
  const z = 9, ll = L.latLng(r.farmer.lat, r.farmer.lon);
  const shift = window.innerWidth > 860 ? panel.offsetWidth / 2 : 0;
  const center = map.unproject(map.project(ll, z).add([shift, 0]), z);
  if (animate) map.flyTo(center, z, { duration: 0.6 });
  else map.setView(center, z, { animate: false });
}

function chart(k) {
  const W = 400, H = 150, P = { l: 30, r: 8, t: 10, b: 20 };
  const pts = k.timeline;
  if (!pts || pts.length < 2) return "";
  const vals = pts.flatMap((p) => [p.air_c, p.canopy_c]).concat(k.critical_c);
  const lo = Math.floor(Math.min(...vals) - 1), hi = Math.ceil(Math.max(...vals) + 1);
  const x = (i) => P.l + (i / (pts.length - 1)) * (W - P.l - P.r);
  const y = (v) => P.t + ((hi - v) / (hi - lo)) * (H - P.t - P.b);
  const line = (key) => pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
  const yc = y(k.critical_c);
  const ticks = [];
  for (let v = lo; v <= hi; v += Math.max(1, Math.round((hi - lo) / 4))) ticks.push(v);
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Overnight temperature chart">
    <rect x="${P.l}" y="${yc}" width="${W - P.l - P.r}" height="${Math.max(0, H - P.b - yc)}" fill="rgba(255,90,78,.10)"/>
    ${ticks.map((v) => `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="#22355a"/>
      <text x="${P.l - 6}" y="${y(v) + 3}" text-anchor="end">${v}°</text>`).join("")}
    <line x1="${P.l}" x2="${W - P.r}" y1="${yc}" y2="${yc}" stroke="#a5d8ff" stroke-dasharray="4 4" stroke-width="1.5"/>
    <path d="${line("air_c")}" fill="none" stroke="#93a4c0" stroke-width="2"/>
    <path d="${line("canopy_c")}" fill="none" stroke="${COLORS[k.level]}" stroke-width="2.5"/>
    ${pts.map((p, i) => (i % 3 === 0 ? `<text x="${x(i)}" y="${H - 5}" text-anchor="middle">${hhmm(p.time)}</text>` : "")).join("")}
  </svg>`;
}

function speak(r) {
  if (r.audio_url) return new Audio(r.audio_url).play();
  // Local demo: browser speech. Deployed alerts use Amazon Polly (Kajal, hi-IN).
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(r.advice.text);
  u.lang = "hi-IN";
  u.rate = 0.95;
  const v = speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("hi"));
  if (v) u.voice = v;
  speechSynthesis.speak(u);
}

// ---------- night toggle ----------
document.querySelectorAll(".night-toggle button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".night-toggle button").forEach((x) => x.setAttribute("aria-selected", x === b));
  load(b.dataset.night);
}));

// ---------- register a field ----------
const STAGE_EN = (k) => k.replace("_", " ");
let crops = null, newPin = null, newLatLng = null;

async function openAdd() {
  const dlg = $("#addDialog"), form = $("#addForm");
  if (!crops) crops = await (await fetch(`${API}/crops`)).json();
  form.elements.crop.innerHTML = Object.entries(crops).map(([k, c]) =>
    `<option value="${k}">${esc(c.name_en)} · ${esc(c.name_hi)}</option>`).join("");
  const fillStages = () => {
    form.elements.stage.innerHTML = Object.entries(crops[form.elements.crop.value].stages).map(([k, st]) =>
      `<option value="${k}">${esc(STAGE_EN(k))} · ${esc(st.label_hi)}</option>`).join("");
  };
  form.elements.crop.onchange = fillStages;
  fillStages();
  $("#addError").textContent = "";
  dlg.showModal();
}

function setLocation(latlng) {
  newLatLng = latlng;
  if (newPin) newPin.setLatLng(latlng); else newPin = L.marker(latlng).addTo(map);
  const t = $("#locText");
  t.textContent = `${latlng.lat.toFixed(4)}, ${latlng.lng.toFixed(4)}`;
  t.classList.add("set");
}

function closeAdd() {
  $("#addDialog").close();
  if (newPin) { newPin.remove(); newPin = null; }
  newLatLng = null;
  $("#locText").textContent = "Not set yet";
  $("#locText").classList.remove("set");
}

$("#addBtn").onclick = openAdd;
$("#addCancel").onclick = closeAdd;
$("#useLoc").onclick = () => navigator.geolocation.getCurrentPosition(
  (p) => { setLocation(L.latLng(p.coords.latitude, p.coords.longitude)); map.setView(newLatLng, 10); },
  () => ($("#addError").textContent = "Could not get your location. Click the map instead."));

// Let the officer click the map while the form is open: dim the form, take one click, bring it back.
$("#pickMap").onclick = startPlacing;
function startPlacing() {
  $("#addDialog").classList.add("placing");
  const hint = document.createElement("div");
  hint.className = "place-hint"; hint.textContent = "Click the field's location on the map";
  $(".stage").appendChild(hint);
  $("#addDialog").close();
  map.once("click", (e) => {
    hint.remove();
    setLocation(e.latlng);
    $("#addDialog").classList.remove("placing");
    $("#addDialog").showModal();
  });
}

$("#addForm").onsubmit = async (e) => {
  e.preventDefault();
  const form = e.target, err = $("#addError");
  if (!newLatLng) { err.textContent = "Please set the field's location."; return; }
  $("#addSave").disabled = true;
  try {
    const res = await fetch(`${API}/fields`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: form.elements.name.value, village: form.elements.village.value,
        crop: form.elements.crop.value, stage: form.elements.stage.value, lat: newLatLng.lat, lon: newLatLng.lng }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || res.status);
    form.reset();
    closeAdd();
    await load(currentNight);
    select(data.farmer_id);
  } catch (ex) {
    err.textContent = `Could not save: ${ex.message}`;
  } finally {
    $("#addSave").disabled = false;
  }
};

// Deep links for demos: ?night=demo&field=f006&ask=धुआं कब करना है?
(async () => {
  const p = new URLSearchParams(location.search);
  const night = p.get("night") === "demo" ? "demo" : "tonight";
  document.querySelectorAll(".night-toggle button").forEach((x) =>
    x.setAttribute("aria-selected", x.dataset.night === night));
  await load(night);
  if (p.get("field")) {
    select(p.get("field"), false);
    if (p.get("ask")) {
      const d = $("#detail");
      d.querySelector(".ask-form input").value = p.get("ask");
      d.querySelector(".ask-form").requestSubmit();
    }
  }
})();
