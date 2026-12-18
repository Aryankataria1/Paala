// Officer dashboard: map, risk list, field detail, contacts, registration.
const FACTOR_TEXT = {
  clear_sky: "Clear sky", partly_clear: "Partly clear sky", calm_wind: "Calm air",
  light_wind: "Light wind", dry_air: "Dry air", cold_surface: "Cold ground surface",
  overcast: "Overcast: crop stays near air temperature",
};
const FACTOR_HI = {
  clear_sky: "साफ आसमान", partly_clear: "आंशिक साफ", calm_wind: "शांत हवा",
  light_wind: "हल्की हवा", dry_air: "सूखी हवा", cold_surface: "ठंडी ज़मीन",
  overcast: "बादल छाए",
};
const INK = { SEVERE: "#a3271f", WARNING: "#c2611a", WATCH: "#a07a00", SAFE: "#3d6b46" };

// ---------- map ----------
const map = L.map("map", { zoomControl: false, minZoom: 5 }).setView([28.9, 76.4], 7);
L.control.zoom({ position: "bottomleft" }).addTo(map);
L.control.scale({ position: "bottomleft", imperial: false }).addTo(map);
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services";
const ATTR = "Map &copy; Esri, HERE, Garmin, FAO, NOAA, USGS, &copy; OpenStreetMap contributors";
const layers = {
  topo: L.tileLayer(`${ESRI}/World_Topo_Map/MapServer/tile/{z}/{y}/{x}`, { attribution: ATTR, maxZoom: 18 }),
  sat: L.layerGroup([
    L.tileLayer(`${ESRI}/World_Imagery/MapServer/tile/{z}/{y}/{x}`, { attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics", maxZoom: 18 }),
    L.tileLayer(`${ESRI}/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 18 }),
  ]),
};
layers.topo.addTo(map);
document.querySelectorAll(".map-switch button").forEach((b) => (b.onclick = () => {
  Object.values(layers).forEach((l) => map.removeLayer(l));
  layers[b.dataset.layer].addTo(map);
  document.body.classList.toggle("sat", b.dataset.layer === "sat");
  document.querySelectorAll(".map-switch button").forEach((x) => x.setAttribute("aria-pressed", x === b));
}));
const markers = L.layerGroup().addTo(map);

let results = [], failed = [], crops = null, currentNight = "tonight";
const night = () => currentNight;

const today = new Date();
$("#mastDate").textContent = today.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
$("#tonightDate").textContent = today.toLocaleDateString("en-IN", { day: "numeric", month: "short" });

async function loadCrops() {
  if (!crops) crops = await getJSON("/crops");
  return crops;
}

// ---------- data ----------
async function load(n) {
  currentNight = n;
  $("#list").innerHTML = '<div class="loading">Reading the forecast for every field…</div>';
  $("#summary").innerHTML = "";
  closeDetail();
  $("#nightLabel").textContent = n === "demo"
    ? "Real weather of 11–12 January 2026, last winter's coldest night across these farms."
    : "Live forecast, 6 PM tonight to 9 AM tomorrow (IST).";
  try {
    const data = await getJSON(`/scan?night=${n}`);
    results = data.results.filter((r) => !r.error)
      .sort((a, b) => ORDER[a.risk.level] - ORDER[b.risk.level] || b.risk.score - a.risk.score);
    failed = data.results.filter((r) => r.error);
    render();
  } catch (e) {
    $("#list").innerHTML = `<div class="error">Could not check the fields: ${esc(e.message)}</div>`;
  }
}

// ---------- list + map ----------
function render() {
  const counts = { SEVERE: 0, WARNING: 0, WATCH: 0, SAFE: 0 };
  results.forEach((r) => counts[r.risk.level]++);
  $("#summary").innerHTML = Object.keys(counts).map((lvl) =>
    `<div class="t lv-${lvl}"><b>${counts[lvl]}</b><span>${LEVEL[lvl].short}</span></div>`).join("");
  // A mild night shows nothing to act on: point first-time visitors at the frost-night replay.
  $("#replayCta")?.remove();
  if (currentNight === "tonight" && !counts.SEVERE && !counts.WARNING) {
    $("#nightLabel").insertAdjacentHTML("afterend",
      `<button class="replay-cta" id="replayCta">No frost warning tonight. See what Paala does on a real frost night →</button>`);
    $("#replayCta").onclick = () => document.querySelector('.nights [data-night="demo"]').click();
  }

  const notice = failed.length
    ? `<div class="error">${failed.length} field(s) could not be checked: ${esc(failed[0].error)}
        <button class="link-btn retry">Retry</button></div>` : "";
  $("#list").innerHTML = notice + results.map((r) => {
    const f = r.farmer, k = r.risk, g = k.growth || {};
    const stage = g.auto ? `${STAGE_EN(k.stage)}, day ${g.days_after_sowing}` : STAGE_EN(k.stage);
    return `<button class="row lv-${k.level}" data-id="${esc(r.farmer_id)}">
      <span class="r-mark" aria-hidden="true"></span>
      <span class="r-main">
        <span class="r-who"><span lang="hi">${esc(f.name)}</span><span class="r-place" lang="hi">${esc(f.village)}</span></span>
        <span class="r-crop">${esc(k.crop_en)} · ${esc(stage)}</span>
      </span>
      <span class="r-read"><b>${k.coldest.canopy_c.toFixed(1)}°</b><small>${LEVEL[k.level].short} · ${hhmm(k.coldest.time)}</small></span>
    </button>`;
  }).join("") || '<div class="loading">No fields registered yet.</div>';
  document.querySelectorAll(".list .row").forEach((el) => (el.onclick = () => select(el.dataset.id)));
  const retry = $(".retry");
  if (retry) retry.onclick = () => load(currentNight);

  markers.clearLayers();
  results.forEach((r) => {
    const icon = L.divIcon({
      className: "", iconSize: [22, 22], iconAnchor: [11, 11],
      html: `<div class="pin lv-${r.risk.level}"><i></i></div>`,
    });
    L.marker([r.farmer.lat, r.farmer.lon], { icon, riseOnHover: true })
      .bindTooltip(`<b lang="hi">${esc(r.farmer.village)}</b> ${r.risk.coldest.canopy_c.toFixed(1)}°`,
        { permanent: true, className: `pin-label lv-${r.risk.level}`, direction: "right", offset: [12, 0] })
      .on("click", () => select(r.farmer_id))
      .addTo(markers);
  });
  if (results.length) map.fitBounds(results.map((r) => [r.farmer.lat, r.farmer.lon]), { padding: [70, 70], animate: false });
}

// ---------- detail ----------
function closeDetail() {
  $("#detail").hidden = true;
  document.body.classList.remove("detail-open");
  document.querySelectorAll(".list .row").forEach((el) => el.classList.remove("active"));
  stopSpeaking();
}

async function select(id, animate = true) {
  const r = results.find((x) => x.farmer_id === id);
  if (!r) return;
  document.querySelectorAll(".list .row").forEach((el) => el.classList.toggle("active", el.dataset.id === id));
  const f = r.farmer, k = r.risk, c = k.coldest, g = k.growth || {};
  const d = $("#detail");
  d.hidden = false;
  document.body.classList.add("detail-open");
  focusField(r, d, animate);
  const cal = (await loadCrops())[f.crop];

  d.innerHTML = `
    <header class="d-head lv-${k.level}">
      <button class="x" aria-label="Close">×</button>
      <span class="stamp">${LEVEL[k.level].en}<span lang="hi">${LEVEL[k.level].hi}</span></span>
      <h2><span lang="hi">${esc(f.name)}</span></h2>
      <p class="d-place"><span lang="hi">${esc(f.village)}</span>${f.district ? `, ${esc(f.district)}` : ""}${f.state ? `, ${esc(f.state)}` : ""}
        · <span class="mono">${(+f.lat).toFixed(3)}°N ${(+f.lon).toFixed(3)}°E</span></p>
      ${f.demo
        ? '<p class="manage muted small">Demo farm: kept as is for the walkthrough. Register your own field to try editing.</p>'
        : `<p class="manage"><button class="link-btn edit-field">Edit field</button>
        <button class="link-btn danger del-field">Remove field</button></p>`}
    </header>

    <section class="d-sec">
      <h3>Crop</h3>
      <p class="crop-line"><b>${esc(k.crop_en)}</b> <span lang="hi">${esc(k.crop_hi)}</span> ·
        ${esc(STAGE_EN(k.stage))} <span lang="hi">(${esc(k.stage_hi)})</span> · damaged below <b class="mono">${k.critical_c}°C</b></p>
      ${growthBar(g, cal, k)}
    </section>

    <section class="d-sec">
      <h3>${currentNight === "demo" ? "That night" : "Tonight"} at the crop</h3>
      <div class="readings">
        <div><b class="mono" style="color:${INK[k.level]}">${c.canopy_c.toFixed(1)}°</b><span>coldest at crop<br>around ${hhmm(c.time)}</span></div>
        <div><b class="mono">${c.air_c.toFixed(1)}°</b><span>air temperature<br>(forecast, 2 m)</span></div>
        <div><b class="mono">${k.critical_c}°</b><span>damage limit<br>for this stage</span></div>
      </div>
      ${chart(k)}
      <p class="legend"><span><i class="l-air"></i>Air</span><span><i style="background:${INK[k.level]}"></i>At crop (estimated)</span><span><i class="l-lim"></i>Damage limit</span></p>
      <p class="why">${c.factors.map((x) => `<span>${esc(FACTOR_TEXT[x] || x)} <span lang="hi">${esc(FACTOR_HI[x] || "")}</span></span>`).join("")}</p>
    </section>

    <section class="d-sec">
      <h3>${currentNight === "demo" ? "That night and the four after" : "Next five nights"}</h3>
      <div class="outlook-slot"><p class="muted">Loading the outlook…</p></div>
    </section>

    <section class="d-sec">
      <h3>Message to the farmer <span class="muted">${r.sent_at ? `sent ${sentTime(r.sent_at)}` : "at 5 PM"}</span></h3>
      <blockquote class="slip" lang="hi">${esc(r.advice.text)}</blockquote>
      <p class="src">${r.advice.source === "bedrock" ? "Written by Amazon Bedrock" : "Written from Paala's Hindi templates"}
        · ${r.audio_url || window.PAALA_AWS_TRANSCRIBE ? "voice by Amazon Polly" : "browser voice (local preview)"}</p>
      <div class="btns">
        <button class="btn primary play">▶ Listen <span lang="hi">सुनें</span></button>
        <button class="btn wa">Send on WhatsApp</button>
        <button class="btn tg" hidden>Send Telegram voice alert</button>
        <a class="btn ghost" href="farmer.html?id=${encodeURIComponent(f.farmer_id)}${currentNight === "demo" ? "&night=demo" : ""}" target="_blank" rel="noopener">Farmer's page ↗</a>
      </div>
      <p class="wa-status muted" aria-live="polite"></p>
    </section>

    <section class="d-sec contacts">
      <h3>Where alerts go</h3>
      <div class="contact-view"></div>
    </section>

    <section class="d-sec">
      <h3>Ask Paala <span lang="hi" class="muted">पाला से पूछें</span></h3>
      <p class="muted small">Questions are answered in Hindi about this field: tonight, the coming nights and the crop's stage.</p>
      <div class="chat-root"></div>
    </section>`;

  $(".x", d).onclick = closeDetail;
  if (!f.demo) {
    $(".edit-field", d).onclick = asOfficer(() => openAdd(f));
    $(".del-field", d).onclick = () => removeField(f);
  }
  const play = $(".play", d);
  play.onclick = () => speak(r.advice.text, r.audio_url, { btn: play, refresh: async () =>
    (r.audio_url = (await getJSON(`/farmer?id=${encodeURIComponent(f.farmer_id)}&night=${currentNight}`)).audio_url) });
  const waBtn = $(".wa", d);
  waBtn.onclick = asOfficer(() => sendWhatsApp(f, waBtn));
  paalaStatus.then((st) => { if (st.whatsapp) waBtn.textContent = "Send WhatsApp voice alert"; });
  const tgBtn = $(".tg", d);
  tgBtn.onclick = asOfficer(() => sendTelegram(f, tgBtn));
  paalaStatus.then((st) => { tgBtn.hidden = !st.telegram || !f.telegram_connected; });
  renderContacts(d, r);
  mountChat($(".chat-root", d), f.farmer_id, night);
  d.scrollTop = 0;

  getJSON(`/farmer?id=${encodeURIComponent(id)}&night=${currentNight}`)
    .then((x) => { if (!d.hidden) $(".outlook-slot", d).innerHTML = outlookStrip(x.outlook, false, currentNight !== "demo"); })
    .catch(() => { $(".outlook-slot", d).innerHTML = '<p class="muted">Outlook unavailable right now.</p>'; });
}

const sentTime = (ts) => new Date(ts * 1000).toLocaleString("en-IN",
  { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

// A season ruler: stages as segments, a marker at today's day after sowing.
function growthBar(g, cal, k) {
  if (!g.auto || !cal) {
    return '<p class="muted small">Stage was entered by hand. Add a sowing date to let Paala track it automatically.</p>';
  }
  const total = cal.calendar.season_days, st = cal.calendar.stages;
  const segs = st.map(([name, start], i) => {
    const end = i + 1 < st.length ? st[i + 1][1] : total;
    return `<span class="seg ${name === k.stage ? "on" : ""}" style="flex:${end - start}">${esc(STAGE_EN(name))}</span>`;
  }).join("");
  const pos = Math.min(100, (g.days_after_sowing / total) * 100);
  const next = g.next_stage ? `${STAGE_EN(g.next_stage)} in about ${g.next_stage_in_days} days` : "last stage before harvest";
  return `<div class="season">
      <div class="segs">${segs}</div>
      <span class="now" style="left:${pos}%"><i></i></span>
    </div>
    <p class="small">Day <b class="mono">${g.days_after_sowing}</b> after sowing · ${esc(next)} · updates itself every night</p>`;
}

function renderContacts(d, r) {
  const f = r.farmer, view = $(".contact-view", d);
  const show = () => {
    view.innerHTML = `
      <dl class="contact-list">
        <dt>WhatsApp</dt><dd>${f.phone_masked ? `<span class="mono">${esc(f.phone_masked)}</span>` : '<span class="muted">not added</span>'}</dd>
        <dt>Telegram</dt><dd class="tg-row"><span class="muted">checking…</span></dd>
        <dt>Email</dt><dd>${f.email_masked ? `<span class="mono">${esc(f.email_masked)}</span> <span class="muted small">each alert by email (after they confirm once)</span>` : '<span class="muted">not added</span>'}</dd>
      </dl>
      <button class="link-btn edit">${f.phone_masked || f.email_masked ? "Change contacts" : "+ Add WhatsApp number or email"}</button>`;
    $(".edit", view).onclick = asOfficer(edit);
    paalaStatus.then((st) => {
      const row = $(".tg-row", view);
      if (!row) return;
      if (!st.telegram) { row.innerHTML = '<span class="muted">not set up</span>'; return; }
      const link = `https://t.me/${encodeURIComponent(st.telegram)}?start=${encodeURIComponent(f.farmer_id)}`;
      row.innerHTML = (f.telegram_connected
        ? `<span class="mono">connected</span> <span class="muted small">voice alert every evening at 5 PM</span><br>`
        : '<span class="muted">not connected</span> · ') +
        `<a href="${link}" target="_blank" rel="noopener">${f.telegram_connected ? "Connect another phone" : "Connect on Telegram"} ↗</a>
         <button type="button" class="link-btn copy-tg">copy link for the farmer</button>`;
      $(".copy-tg", row).onclick = (e) => {
        navigator.clipboard.writeText(link).then(() => (e.target.textContent = "copied ✓")).catch(() => prompt("Link:", link));
      };
    });
  };
  const edit = () => {
    view.innerHTML = `
      <form class="contact-form">
        <label>WhatsApp number <input name="phone" inputmode="tel" maxlength="16" placeholder="${f.phone_masked ? "leave empty to keep" : "98765 43210"}"></label>
        <label>Email <input name="email" type="email" maxlength="120" placeholder="${f.email_masked ? "leave empty to keep" : "name@gmail.com"}"></label>
        <p class="form-error"></p>
        <div class="btns"><button type="button" class="btn ghost cancel">Cancel</button><button class="btn primary">Save</button></div>
      </form>`;
    const form = $("form", view);
    $(".cancel", form).onclick = show;
    form.onsubmit = async (e) => {
      e.preventDefault();
      const body = { farmer_id: f.farmer_id };
      if (form.phone.value.trim()) body.phone = form.phone.value.trim();
      if (form.email.value.trim()) body.email = form.email.value.trim();
      if (Object.keys(body).length === 1) return show();
      try {
        const saved = await postJSON("/contact", body);
        Object.assign(f, { phone_masked: saved.phone_masked, email_masked: saved.email_masked });
        show();
        if (body.email) view.insertAdjacentHTML("beforeend",
          '<p class="note">AWS has emailed the farmer a one-time "Confirm subscription" link. Alerts start once they click it.</p>');
      } catch (ex) {
        if (!authFailed(ex)) $(".form-error", form).textContent = ex.message.replace("bad request: ", "");
      }
    };
  };
  show();
}

// WhatsApp: when the Cloud API is set up, Paala sends the alert itself (voice note inside the
// 24-hour window, otherwise the approved template whose "सुनें" button brings the voice note).
// Without it, open WhatsApp with the message ready to send.
async function sendWhatsApp(f, btn) {
  const st = await paalaStatus;
  if (st.whatsapp) {
    const out = btn.closest(".d-sec").querySelector(".wa-status");
    if (!f.phone_masked) { out.textContent = "Add the farmer's WhatsApp number below first."; return; }
    btn.disabled = true; out.textContent = "Sending on WhatsApp…";
    try {
      const r = await postJSON("/whatsapp/send", { farmer_id: f.farmer_id, night: currentNight });
      out.textContent = r.whatsapp === "voice"
        ? `Sent to ${f.phone_masked}: Hindi voice note + text.`
        : `Alert sent to ${f.phone_masked}. The voice note plays when they tap “सुनें”.`;
    } catch (e) {
      out.textContent = authFailed(e) ? "" : `Not sent: ${e.message}`;
    } finally { btn.disabled = false; }
    return;
  }
  const w = window.open("", "_blank");
  try {
    const s = await getJSON(`/share?id=${encodeURIComponent(f.farmer_id)}&night=${currentNight}`);
    if (w) w.location = s.whatsapp_url; else location.href = s.whatsapp_url;
  } catch (e) {
    if (w) w.close();
    if (!authFailed(e)) alert(`Could not prepare the WhatsApp message: ${e.message}`);
  }
}

async function sendTelegram(f, btn) {
  const out = btn.closest(".d-sec").querySelector(".wa-status");
  btn.disabled = true; out.textContent = "Sending on Telegram…";
  try {
    const r = await postJSON("/telegram/send", { farmer_id: f.farmer_id, night: currentNight });
    out.textContent = `Telegram: Hindi text + Polly voice note ${r.telegram}.`;
  } catch (e) {
    out.textContent = authFailed(e) ? "" : `Not sent: ${e.message}${/connected/.test(e.message) ? " (use “Connect on Telegram” below)" : ""}`;
  } finally { btn.disabled = false; }
}

// Centre the field in the part of the map not covered by the detail sheet.
function focusField(r, panel, animate) {
  const z = Math.max(map.getZoom(), 10), ll = L.latLng(r.farmer.lat, r.farmer.lon);
  const shift = window.innerWidth > 900 ? panel.offsetWidth / 2 : 0;
  const center = map.unproject(map.project(ll, z).add([shift, 0]), z);
  if (animate) map.flyTo(center, z, { duration: 0.6 });
  else map.setView(center, z, { animate: false });
}

function chart(k) {
  const W = 420, H = 150, P = { l: 28, r: 6, t: 8, b: 20 };
  const pts = k.timeline;
  if (!pts || pts.length < 2) return "";
  const vals = pts.flatMap((p) => [p.air_c, p.canopy_c]).concat(k.critical_c);
  const lo = Math.floor(Math.min(...vals) - 1), hi = Math.ceil(Math.max(...vals) + 1);
  const x = (i) => P.l + (i / (pts.length - 1)) * (W - P.l - P.r);
  const y = (v) => P.t + ((hi - v) / (hi - lo)) * (H - P.t - P.b);
  const line = (key) => pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
  const yc = y(k.critical_c);
  const step = Math.max(1, Math.round((hi - lo) / 4));
  const ticks = [];
  for (let v = lo; v <= hi; v += step) ticks.push(v);
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Overnight temperature at the crop against the damage limit">
    <defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <line x1="0" y1="0" x2="0" y2="6" stroke="#a3271f" stroke-opacity=".18" stroke-width="3"/></pattern></defs>
    <rect x="${P.l}" y="${yc}" width="${W - P.l - P.r}" height="${Math.max(0, H - P.b - yc)}" fill="url(#hatch)"/>
    ${ticks.map((v) => `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" class="grid"/>
      <text x="${P.l - 5}" y="${y(v) + 3}" text-anchor="end">${v}°</text>`).join("")}
    <line x1="${P.l}" x2="${W - P.r}" y1="${yc}" y2="${yc}" class="limit"/>
    <path d="${line("air_c")}" class="air"/>
    <path d="${line("canopy_c")}" fill="none" stroke="${INK[k.level]}" stroke-width="2.4"/>
    ${pts.map((p, i) => (i % 3 === 0 ? `<text x="${x(i)}" y="${H - 5}" text-anchor="middle">${hhmm(p.time)}</text>` : "")).join("")}
  </svg>`;
}

// ---------- night switch ----------
document.querySelectorAll(".nights button").forEach((b) => (b.onclick = () => {
  document.querySelectorAll(".nights button").forEach((x) => x.setAttribute("aria-selected", x === b));
  load(b.dataset.night);
}));

// ---------- register a field ----------
let newPin = null, newPlace = null;
let editing = null;  // the field being edited, or null while registering a new one
const form = $("#addForm");

async function openAdd(field = null) {
  editing = field;
  const c = await loadCrops();
  form.elements.crop.innerHTML = Object.entries(c).map(([k, v]) =>
    `<option value="${k}">${esc(v.name_en)} · ${esc(v.name_hi)}</option>`).join("");
  $("#addTitle").textContent = field ? "Edit field" : "Register a field";
  $("#addSave").textContent = field ? "Save changes" : "Save and check tonight";
  $("#contactRow").hidden = !!field;  // contacts are changed in the field's own panel
  if (field) {
    const els = form.elements;
    els.name.value = field.name;
    els.village.value = field.village;
    if (field.state) els.state.value = field.state;
    els.crop.value = field.crop;
    els.sowing_date.value = field.sowing_date || "";
    setLocation(L.latLng(+field.lat, +field.lon), { district: field.district || "", state: field.state || "" });
  }
  const iso = (d) => d.toISOString().slice(0, 10);
  form.elements.sowing_date.max = iso(today);
  form.elements.sowing_date.min = iso(new Date(today.getTime() - 300 * 864e5));
  if (!form.elements.sowing_date.value) form.elements.sowing_date.value = iso(new Date(today.getTime() - 45 * 864e5));
  form.elements.crop.onchange = form.elements.sowing_date.oninput = previewStage;
  previewStage();
  $("#addError").textContent = "";
  $("#addDialog").showModal();
}

function previewStage() {
  const c = crops[form.elements.crop.value], v = form.elements.sowing_date.value;
  if (!c || !v) return ($("#stagePreview").textContent = "");
  const days = Math.floor((today - new Date(v + "T00:00:00")) / 864e5);
  const st = c.calendar.stages;
  let cur = st[0], next = null;
  st.forEach((s, i) => { if (days >= s[1]) { cur = s; next = st[i + 1] || null; } });
  $("#stagePreview").innerHTML = `Today: <b>${esc(STAGE_EN(cur[0]))}</b> (day ${days})` +
    (next ? ` · ${esc(STAGE_EN(next[0]))} from about day ${next[1]}` : "") +
    `. Paala moves it forward on its own.`;
}

function setLocation(latlng, label) {
  newPlace = { lat: latlng.lat, lon: latlng.lng, ...(label || {}) };
  if (newPin) newPin.setLatLng(latlng); else newPin = L.marker(latlng).addTo(map);
  $("#locText").innerHTML = `<span class="mono">${latlng.lat.toFixed(4)}°N, ${latlng.lng.toFixed(4)}°E</span>` +
    (label && label.district ? ` · ${esc(label.district)}, ${esc(label.state)}` : "");
  $("#locText").classList.add("set");
}

function closeAdd() {
  $("#addDialog").close();
  if (editing) { form.reset(); editing = null; }
  if (newPin) { newPin.remove(); newPin = null; }
  newPlace = null;
  $("#locText").textContent = "No location yet.";
  $("#locText").classList.remove("set");
  hideCombo();
}

$("#addBtn").onclick = asOfficer(() => openAdd());
$("#addCancel").onclick = $("#addCancelX").onclick = closeAdd;
$("#useLoc").onclick = () => navigator.geolocation.getCurrentPosition(
  (p) => { const ll = L.latLng(p.coords.latitude, p.coords.longitude); setLocation(ll); map.setView(ll, 12); },
  () => ($("#addError").textContent = "Could not get your location. Search the village or pick it on the map."));

$("#pickMap").onclick = () => {
  const hint = document.createElement("div");
  hint.className = "place-hint";
  hint.textContent = "Click the field on the map. Zoom in and use Satellite to find the exact plot.";
  $(".stage").appendChild(hint);
  $("#addDialog").close();
  map.once("click", (e) => {
    hint.remove();
    setLocation(e.latlng);
    $("#addDialog").showModal();
  });
};

// Village search: Open-Meteo geocoding (GeoNames), filtered to the chosen state.
const vin = $("#villageInput"), vlist = $("#villageList");
let vTimer = null, vResults = [], vActive = -1;
const plain = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "");

vin.addEventListener("input", () => {
  clearTimeout(vTimer);
  newPlace = null;
  const q = vin.value.trim();
  if (q.length < 2) return hideCombo();
  vTimer = setTimeout(() => searchVillages(q), 250);
});
vin.addEventListener("keydown", (e) => {
  if (vlist.hidden) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    vActive = (vActive + (e.key === "ArrowDown" ? 1 : -1) + vResults.length) % vResults.length;
    paintCombo();
  } else if (e.key === "Enter" && vActive >= 0) {
    e.preventDefault();
    chooseVillage(vResults[vActive]);
  } else if (e.key === "Escape") hideCombo();
});
vin.addEventListener("blur", () => setTimeout(hideCombo, 150));
$("#stateSel").onchange = () => vin.value.trim().length >= 2 && searchVillages(vin.value.trim());

async function searchVillages(q) {
  const state = $("#stateSel").value;
  try {
    const url = `https://geocoding-api.open-meteo.com/v1/search?name=${encodeURIComponent(q)}&count=100&countryCode=IN&language=en&format=json`;
    const data = await (await fetch(url)).json();
    const all = data.results || [];
    vResults = all.filter((r) => r.admin1 === state).slice(0, 8);
    vActive = vResults.length ? 0 : -1;
    paintCombo(all.length && !vResults.length ? `No “${q}” in ${state}. Check the state, or pick on the map.` : "");
  } catch {
    paintCombo("Village search is offline. Pick the field on the map instead.");
  }
}

function paintCombo(emptyText = "") {
  vlist.hidden = false;
  vin.setAttribute("aria-expanded", "true");
  vlist.innerHTML = vResults.length
    ? vResults.map((r, i) => `<li role="option" data-i="${i}" aria-selected="${i === vActive}">
        <b>${esc(plain(r.name))}</b><span>${esc(plain(r.admin2 || ""))}${r.admin3 ? ` · ${esc(plain(r.admin3))}` : ""}</span></li>`).join("")
    : `<li class="empty">${esc(emptyText || "No matches yet, keep typing")}</li>`;
  vlist.querySelectorAll("li[data-i]").forEach((li) =>
    li.addEventListener("mousedown", (e) => { e.preventDefault(); chooseVillage(vResults[+li.dataset.i]); }));
}

function hideCombo() {
  vlist.hidden = true;
  vin.setAttribute("aria-expanded", "false");
}

function chooseVillage(r) {
  vin.value = plain(r.name);
  hideCombo();
  const ll = L.latLng(r.latitude, r.longitude);
  setLocation(ll, { district: plain(r.admin2 || ""), state: r.admin1 });
  map.setView(ll, 12);
}

form.onsubmit = async (e) => {
  e.preventDefault();
  const err = $("#addError");
  if (!newPlace) { err.textContent = "Choose the village from the list, or pick the field on the map."; return; }
  $("#addSave").disabled = true;
  try {
    const els = form.elements;
    const details = {
      name: els.name.value, village: els.village.value, crop: els.crop.value,
      sowing_date: els.sowing_date.value,
      lat: newPlace.lat, lon: newPlace.lon, district: newPlace.district,
      // a re-picked village brings its own state; otherwise keep what the field had
      state: newPlace.state || (editing ? editing.state : els.state.value),
    };
    const data = editing
      ? await postJSON("/fields/edit", { ...details, farmer_id: editing.farmer_id })
      : await postJSON("/fields", { ...details, phone: els.phone.value, email: els.email.value });
    form.reset();
    closeAdd();
    await load(currentNight);
    select(data.farmer_id);
  } catch (ex) {
    if (!authFailed(ex)) err.textContent = `Could not save: ${ex.message.replace("bad request: ", "")}`;
  } finally {
    $("#addSave").disabled = false;
  }
};

// ---------- remove a field ----------
const removeField = asOfficer(async (f) => {
  if (!confirm(`Remove ${f.name}'s field (${f.village}) from Paala?\n\nIts evening alerts stop. This cannot be undone.`)) return;
  try {
    await postJSON("/fields/delete", { farmer_id: f.farmer_id });
    closeDetail();
    await load(currentNight);
  } catch (e) {
    if (!authFailed(e)) alert(`Could not remove the field: ${e.message}`);
  }
});

// ---------- officer sign-in (Amazon Cognito) ----------
// Viewing is open to everyone. Changing data needs an officer: API Gateway checks the
// Cognito token itself, so these checks in the page are only for a friendly flow.
const COGNITO = window.PAALA_COGNITO;  // not set locally, where no sign-in is needed
let afterSignIn = null;

function isOfficer() { return !COGNITO || !!officer.get(); }

// Run `action` now if an officer is signed in, otherwise right after they sign in.
function asOfficer(action) {
  return (...args) => (isOfficer() ? action(...args) : askSignIn(() => action(...args)));
}

function askSignIn(then = null, why = "") {
  afterSignIn = then;
  $("#signError").textContent = why;
  $("#signDialog").showModal();
  $("#signForm").email.focus();
}

// The API said 401 (session over): ask again. Returns true when it handled the error.
function authFailed(e) {
  if (!e || !e.needsSignIn) return false;
  paintOfficer();
  askSignIn(null, "Your session has ended. Please sign in again, then repeat the action.");
  return true;
}

function paintOfficer() {
  const bar = $("#officerBar");
  if (!COGNITO) { bar.hidden = true; return; }
  const t = officer.get();
  bar.classList.toggle("signed-in", !!t);
  $("#officerText").textContent = t ? `Officer: ${t.email}` : "Viewing as guest · officers sign in to register or change fields";
  $("#officerBtn").textContent = t ? "Sign out" : "Officer sign-in";
}

$("#officerBtn").onclick = () => {
  if (officer.get()) { officer.clear(); paintOfficer(); } else askSignIn();
};
$("#signCancel").onclick = $("#signCancelX").onclick = () => { afterSignIn = null; $("#signDialog").close(); };

$("#signForm").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target, err = $("#signError");
  $("#signSave").disabled = true;
  err.textContent = "";
  try {
    const res = await fetch(`https://cognito-idp.${COGNITO.region}.amazonaws.com/`, {
      method: "POST",
      headers: { "Content-Type": "application/x-amz-json-1.1",
                 "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth" },
      body: JSON.stringify({ AuthFlow: "USER_PASSWORD_AUTH", ClientId: COGNITO.clientId,
                             AuthParameters: { USERNAME: f.email.value.trim(), PASSWORD: f.password.value } }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(/NotAuthorized|UserNotFound/.test(data.__type || "")
        ? "Email or password is not right." : (data.message || "Sign-in failed. Please try again."));
    }
    if (!data.AuthenticationResult) throw new Error("This account needs a new password. Ask the admin to run create-officer.ps1 again.");
    const { IdToken, ExpiresIn } = data.AuthenticationResult;
    const claims = JSON.parse(atob(IdToken.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    officer.set({ idToken: IdToken, exp: Date.now() + ExpiresIn * 1000, email: claims.email });
    f.reset();
    $("#signDialog").close();
    paintOfficer();
    const next = afterSignIn;
    afterSignIn = null;
    if (next) next();
  } catch (ex) {
    err.textContent = ex.message;
  } finally {
    $("#signSave").disabled = false;
  }
};
paintOfficer();

// Deep links for demos: ?night=demo&field=f003&ask=कल रात पाला पड़ेगा?
(async () => {
  const p = new URLSearchParams(location.search);
  const n = p.get("night") === "demo" ? "demo" : "tonight";
  document.querySelectorAll(".nights button").forEach((x) => x.setAttribute("aria-selected", x.dataset.night === n));
  await load(n);
  if (p.get("field")) {
    await select(p.get("field"), false);
    if (p.get("ask")) {
      const input = $("#detail .ask-form input");
      input.value = p.get("ask");
      $("#detail .ask-form").requestSubmit();
    }
  }
})();
