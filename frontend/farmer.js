// Farmer's page: opened from the alert (email / WhatsApp). Hindi first, big buttons.
const params = new URLSearchParams(location.search);
const farmerId = params.get("id");
const nightParam = params.get("night") === "demo" ? "demo" : "tonight";
const MONTH_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"];
// 'चना' -> 'चने' before 'की'
const ofHi = (w) => (w.endsWith("ना") ? w.slice(0, -2) + "ने" : w);
const dateHi = (d) => `${d.getDate()} ${MONTH_HI[d.getMonth()]}`;

const HEAD = {
  SEVERE: "आज रात भारी पाला पड़ सकता है",
  WARNING: "आज रात पाला पड़ सकता है",
  WATCH: "आज रात हल्के पाले की संभावना",
  SAFE: "आज रात पाले का खतरा नहीं",
};

async function main() {
  const body = $("#fBody");
  if (!farmerId) {
    body.innerHTML = '<p class="f-loading">यह लिंक अधूरा है। कृपया संदेश में आया पूरा लिंक खोलें।</p>';
    return;
  }
  try {
    const r = await getJSON(`/farmer?id=${encodeURIComponent(farmerId)}&night=${nightParam}`);
    render(r);
    paalaStatus.then((st) => {
      if (!st.telegram) return;
      const a = $("#fTg");
      a.href = `https://t.me/${encodeURIComponent(st.telegram)}?start=${encodeURIComponent(farmerId)}`;
      a.hidden = false;
    });
  } catch (e) {
    body.innerHTML = `<p class="f-loading">अभी जानकारी नहीं मिल पाई (${esc(e.message)})। थोड़ी देर बाद फिर खोलें।</p>`;
  }
}

function render(r) {
  const f = r.farmer, k = r.risk, c = k.coldest, g = k.growth || {};
  const nightDate = nightParam === "demo" ? new Date("2026-01-11T12:00:00") : new Date();
  $("#fDate").textContent = (nightParam === "demo" ? "पुरानी रात का उदाहरण: " : "") + dateHi(nightDate);
  document.title = `पाला · ${f.name} जी का खेत`;

  const stageLine = g.auto
    ? `बुवाई को ${g.days_after_sowing} दिन · अभी ${esc(k.stage_hi)}` +
      (g.next_stage_hi ? ` · लगभग ${g.next_stage_in_days} दिन बाद ${esc(g.next_stage_hi)}` : "")
    : `अभी ${esc(k.stage_hi)}`;

  $("#fBody").innerHTML = `
    <section class="f-hello">
      <h1>${esc(f.name)} जी, नमस्ते</h1>
      <p>${esc(f.village)} · ${esc(ofHi(k.crop_hi))} की फसल · ${stageLine}</p>
    </section>

    <section class="f-status lv-${k.level}">
      <span class="f-stamp">${LEVEL[k.level].hi}</span>
      <h2>${HEAD[k.level]}</h2>
      <p class="f-temp"><b class="mono">${c.canopy_c.toFixed(0)}°C</b>
        <span>फसल के पास सबसे कम तापमान,<br>${hourHi(c.time)} के आसपास</span></p>
      <p class="f-limit">आपकी फसल ${k.critical_c}°C से नीचे खराब होने लगती है</p>
    </section>

    <section class="f-card">
      <h3>क्या करें</h3>
      <p class="f-advice">${esc(r.advice.text)}</p>
      <button class="f-big listen" type="button">▶ सुनें</button>
    </section>

    <section class="f-card">
      <h3>आने वाली रातें</h3>
      ${outlookStrip(r.outlook, true, nightParam !== "demo")}
      <p class="f-small">हर शाम 5 बजे Paala फिर से जांच कर संदेश भेजेगा।</p>
    </section>

    <section class="f-card f-ask">
      <h3>कुछ और पूछना है?</h3>
      <p class="f-small">माइक दबाकर बोलें या नीचे लिखें। जवाब आपके खेत के हिसाब से बोलकर मिलेगा।</p>
      <div class="chat-root"></div>
    </section>`;

  const listen = $(".listen");
  listen.onclick = () => speak(r.advice.text, r.audio_url, { btn: listen, refresh: async () =>
    (r.audio_url = (await getJSON(`/farmer?id=${encodeURIComponent(farmerId)}&night=${nightParam}`)).audio_url) });
  mountChat($(".chat-root"), farmerId, () => nightParam);
}

function hourHi(iso) {
  const h = +iso.slice(11, 13);
  const part = h >= 4 && h < 12 ? "सुबह" : h >= 12 && h < 16 ? "दोपहर" : h >= 16 && h < 20 ? "शाम" : "रात";
  return `${part} ${h % 12 || 12} बजे`;
}

main();
