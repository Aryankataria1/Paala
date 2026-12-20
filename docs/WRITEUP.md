# Paala (पाला): a frost warning that reaches the farmer by 5 PM

**Built by:** Aryan Kataria (team leader), Sameer, Om · **Repo:** https://github.com/Aryankataria1/Paala · **Video:** https://youtu.be/Ewpw2KwZOAI · **Live:** https://main.d1atticl6qewds.amplifyapp.com/index.html

## The problem

Every December and January, clear and still nights bring ground frost (*paala*)
to Punjab, Haryana, Rajasthan and western UP. It hits the rabi crops at
their most delicate stages: mustard while flowering and setting pods, chickpea
flowers, potato leaves and vegetable nurseries.

The damage is largely preventable with cheap, traditional measures: a **light
irrigation in the evening**, a **little smoke on the field bunds after midnight**, or
**covering the nursery with straw**. But they only work if the farmer acts
**that evening**. Weather apps show tomorrow's air temperature, which is not the
same thing. On a clear, calm night the crop canopy can be 3–5 °C colder than the
reported air temperature. A forecast of 4 °C can still mean frost on the crop.
The farmer needs one clear message in their own language: *your crop, tonight,
do this, by this time.*

## What we built

**Paala checks every registered field at 5 PM and warns the farmers whose crop
is at risk tonight, with a Hindi voice message saying exactly what to do.**

1. **Overnight forecast** for each field's location (6 PM to 9 AM, hourly), from Open-Meteo.
2. **Frost risk engine.** It estimates the crop-level temperature from air
   temperature, cloud cover, wind and humidity, because radiation frost forms on
   clear, calm, dry nights. It then compares the night's coldest estimate with the
   **damage limit for that crop at its current growth stage**. Flowering mustard is
   about 0 °C, while tillering wheat tolerates about −6 °C. The result is one of
   SEVERE, WARNING, WATCH or SAFE, plus a 0–100 score.
3. **Personal Hindi advice, safe by design.** The actions come from a fixed list per
   risk level and crop: light irrigation first, smoke only on SEVERE nights and timed to
   the three hours before the coldest hour (never stubble), covers only for nurseries,
   never chemicals. Fixed Hindi templates turn that into the message, so an alert always
   goes out. Amazon Bedrock (Nova Lite) is wired in to rephrase it warmly, and may only use
   those facts and actions.
4. **Voice.** Amazon Polly (Kajal, Hindi neural) reads the message aloud. Many
   farmers prefer listening to reading.
5. **Delivery and history.** Amazon SNS sends the alert. DynamoDB keeps the fields and
   every alert sent.
6. **Ask Paala, on the farmer's own page.** Every alert links to a Hindi page made for a
   phone: tonight's risk, what to do, a Listen button, the **next five nights**, and a chat.
   The farmer taps the mic and asks, for example *"कल रात पाला पड़ेगा?"* (Will there be
   frost tomorrow night?) or *"फसल की अवस्था क्या है?"* (What stage is my crop at?).
   Answers are about **their own field** and are spoken back in Hindi. Other questions go
   to the free Kisan Call Centre (1800-180-1551), one tap away on the page.
7. **Register once; the stage updates itself.** A farmer-producer organisation (FPO) or KVK
   officer signs in (Amazon Cognito) and registers a farmer in under a minute: name, phone number and email, the
   village picked from a searchable dropdown (state, then village, with district), the crop
   and its **sowing date**. Paala never asks for the growth stage again: a crop calendar
   works it out every night from the days since sowing. Chickpea sown on 25 October is
   vegetative on 18 December (frost-damaged below −2 °C) and starts flowering six days later
   (damaged below +2 °C). From that night, Paala warns at a temperature it ignored the day before.
8. **Alerts as a voice note on Telegram, and by email.** The farmer opens their Paala link
   once and taps Start. Every evening at 5 PM, Lambda sends each connected at-risk farmer the
   Hindi alert and an Amazon Polly **voice note** through a Telegram bot
   ([@Paala_frost_bot](https://t.me/Paala_frost_bot)), with one-tap follow-up questions. The
   farmer can also type or speak a question and gets a spoken answer about their own field.
   On safe nights every connected farmer still gets one short line at 5 PM (no frost tonight,
   the expected low), so the channel never goes silent and the voice alert stands out.
   Each farmer's email gets its own SNS subscription filtered to their `farmer_id`. The bot
   token and webhook secret are kept encrypted in AWS Systems Manager Parameter Store, and the
   public API never shows contacts or chat IDs.
   **WhatsApp** is built and tested too (WhatsApp Cloud API: voice note inside the 24-hour
   window, an approved Hindi template with a **सुनें** button outside it, and answers to the
   farmer's WhatsApp messages). Meta delivers business messages only after it verifies the
   business, which needs a registered-business document, so it is switched off on the live
   demo. Until then, *Send on WhatsApp* opens WhatsApp with the alert ready to send.
9. **Dashboard** for the FPO or KVK officer: a topographic or satellite map with every
   field, a list sorted by risk, a season ruler showing each crop's stage, the night's
   temperature curve against the crop's damage limit, the reasons for the risk, the
   five-night outlook, and the exact message each farmer received.

**Replay of a real frost night.** The same pipeline can run on any past night
from the historical weather archive. Our demo replays **11–12 January 2026**, last
winter's coldest night across our demo farms. At Hisar the forecast air
temperature never went below 3.2 °C, but under a clear, calm sky Paala estimates the
pod-filling mustard at about −0.8 °C by 4 AM, below its 0 °C limit: SEVERE. A weather
app would have shown 3 °C. Tillering wheat at Bathinda, which tolerates about −6 °C, stays
SAFE on the same night. That is the crop-stage logic at work.

## Where AWS fits

| Service | What it does in Paala |
|---|---|
| **Amazon EventBridge** (schedule rule) | Starts the frost scan every day at 5 PM IST |
| **AWS Lambda** | Runs the scan (forecast → risk → advice → voice → alert) and the dashboard API |
| **Amazon Bedrock (Nova Lite)** | Rephrases each farmer's Hindi advice and answers their questions, using only facts about their field (wired in; pending account enablement, see below) |
| **Amazon Polly** | Hindi neural voice for alerts and answers |
| **Amazon Transcribe** | Turns the farmer's spoken Hindi question into text (wired in; pending account enablement, see below) |
| **Amazon S3** | Stores voice notes and question audio (deleted after 14 days) |
| **AWS Systems Manager Parameter Store** | Keeps the Telegram bot token and the WhatsApp Cloud API keys encrypted |
| **Amazon SNS** | Delivers the alert by email; each farmer's subscription has a filter policy so they only get their own |
| **Amazon DynamoDB** | Registered fields and alert history (the exact message and voice note each farmer got) |
| **Amazon Cognito** | Officer sign-in. Only FPO/KVK officers can register, edit or remove fields, change contacts and send alerts; accounts are created by an admin |
| **Amazon API Gateway** | HTTP API for the dashboard and farmer page (`/scan`, `/farmer`, `/ask`, `/contact`, `/share`, `/transcribe`, …); a Cognito JWT authorizer guards every route that changes data |
| **AWS Amplify** | Hosts the officer dashboard and the farmer's page |
| **AWS SAM** | The whole stack is one `template.yaml`; `deploy.ps1` deploys it, loads data and publishes the dashboard in one command |

The architecture is serverless and event-driven. It costs nothing while idle,
and one scan per evening covers every registered field.

## Honest limits and next steps

- **Bedrock and Transcribe on the live demo.** Both are fully wired in (code, IAM
  permissions, API routes), but our brand-new AWS account is still waiting for AWS to
  enable them ("Operation not allowed" / "subscription required"). Until then the live
  site uses Paala's fixed Hindi templates and rule-based answers, and the browser's
  speech recognition for voice questions. The dashboard labels which one answered
  ("Paala rules" or "Amazon Bedrock"). Every other service in the table runs live.
- Crop damage limits are prototype values from agronomy guidance. They should be checked
  against KVK and ICAR advisories, and the crop-temperature model calibrated with field
  sensors.
- WhatsApp delivery is waiting on Meta's business verification; Telegram is the live voice
  channel meanwhile. SMS needs DLT sender registration. Next: an automated voice call
  (Amazon Connect) for farmers with basic phones.
- Viewing is public on purpose (farmers' pages and the bulletin need no login); changing data
  needs a Cognito officer sign-in. Next: officers scoped to their own FPO/KVK, and an audit log
  of who changed what.
- Growth calendars are typical North Indian timings; varieties differ by a week or two.
- Next: Punjabi and Rajasthani voices, sign-up by missed call, and alerts at village level
  shared through the farmer-producer organisation.

## Data and credits

Weather data from [Open-Meteo](https://open-meteo.com) (CC BY 4.0), including its
historical archive. Village search: Open-Meteo geocoding (GeoNames, CC BY 4.0). Map by
[Leaflet](https://leafletjs.com) (BSD-2) with Esri World Topographic and World Imagery
basemaps. Fonts: Fraunces, IBM Plex, Tiro Devanagari Hindi and Noto Sans Devanagari (SIL OFL).
Demo farmers are fictional.

## AI tools used

We used **Claude Code** (Anthropic) as an AI coding assistant for parts of the code
and documentation. We reviewed, ran and tested the project ourselves.
