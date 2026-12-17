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

// ---------- data ----------
async function load(night) {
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

  $("#list").innerHTML = results.map((r) => {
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
  if (results.length) map.fitBounds(results.map((r) => [r.farmer.lat, r.farmer.lon]), { padding: [60, 60] });
}

function select(id) {
  activeId = id;
  const r = results.find((x) => x.farmer_id === id);
  if (!r) return;
  document.querySelectorAll(".card").forEach((el) => el.classList.toggle("active", el.dataset.id === id));
  map.flyTo([r.farmer.lat, r.farmer.lon], 9, { duration: 0.6 });

  const f = r.farmer, k = r.risk, c = k.coldest;
  const d = $("#detail");
  d.hidden = false;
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
      · voiced by Amazon Polly when deployed</div>`;
  d.querySelector(".close").onclick = () => { d.hidden = true; activeId = null; speechSynthesis.cancel(); };
  d.querySelector(".play").onclick = () => speak(r);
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

load("tonight");
