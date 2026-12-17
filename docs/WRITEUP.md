# Paala (पाला): a frost warning that reaches the farmer by 5 PM

**Built by:** Aryan Kataria (solo) · **Repo:** https://github.com/Aryankataria1/Paala · **Video:** _<YouTube link>_ · **Live:** https://main.d1atticl6qewds.amplifyapp.com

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
3. **Personal Hindi advice.** Amazon Bedrock (Nova Lite) writes a short message
   from that field's facts. It may only recommend the safe actions for that risk
   level, never chemicals. Fixed Hindi templates take over if the model fails, so an
   alert always goes out.
4. **Voice.** Amazon Polly (Kajal, Hindi neural) reads the message aloud. Many
   farmers prefer listening to reading.
5. **Delivery and history.** Amazon SNS sends the alert. DynamoDB keeps the fields and
   every alert sent.
6. **Ask Paala.** The farmer can ask a follow-up by voice, such as *"क्या आज रात
   सिंचाई करूं?"* (Should I water tonight?). Amazon Transcribe converts the Hindi
   speech to text, Bedrock answers about **their own field tonight**, and Polly
   speaks the reply. Off-topic questions are sent to the local Krishi Vigyan Kendra.
7. **Field registration.** A farmer-producer organisation (FPO) or KVK officer registers
   a farmer in under a minute: name, village, crop, growth stage, and the field's location
   picked on the map. Paala checks that field from the very next evening.
8. **Dashboard** for the FPO or KVK officer. It shows every
   field on a map, a list sorted by risk, the night's temperature curve against
   the crop's damage limit, the reasons for the risk (clear sky, calm air), and the
   exact message each farmer received.

**Replay of a real frost night.** The same pipeline can run on any past night
from the historical weather archive. Our demo replays **11–12 January 2026**, last
winter's coldest night across our demo farms. Paala flags flowering chickpea at
Sri Ganganagar (crop about −1.9 °C against a 2 °C limit) and pod-filling mustard at
Hisar as SEVERE, and tillering wheat at Bathinda as SAFE. That is the crop-stage
logic at work.

## Where AWS fits

| Service | What it does in Paala |
|---|---|
| **Amazon EventBridge** | Starts the frost scan every day at 5 PM IST |
| **AWS Lambda** | Runs the scan (forecast → risk → advice → voice → alert) and the dashboard API |
| **Amazon Bedrock (Nova Lite)** | Writes each farmer's Hindi advice and answers their questions, using only facts about their field |
| **Amazon Polly** | Hindi neural voice for alerts and answers |
| **Amazon Transcribe** | Turns the farmer's spoken Hindi question into text |
| **Amazon S3** | Stores voice notes and question audio (deleted after 14 days) |
| **Amazon SNS** | Delivers the alert |
| **Amazon DynamoDB** | Registered fields and alert history (the exact message and voice note each farmer got) |
| **Amazon API Gateway** | HTTP API for the dashboard (`/scan`, `/ask`, `/transcribe`, …) |
| **AWS Amplify** | Hosts the dashboard |
| **AWS SAM** | The whole stack is one `template.yaml`; `deploy.ps1` deploys it, loads data and publishes the dashboard in one command |

The architecture is serverless and event-driven. It costs nothing while idle,
and one scan per evening covers every registered field.

## Honest limits and next steps

- **Bedrock and Transcribe on the live demo.** Both are fully wired in (code, IAM
  permissions, API routes), but my brand-new AWS account is still waiting for AWS to
  enable them ("Operation not allowed" / "subscription required"). Until then the live
  site uses Paala's fixed Hindi templates and rule-based answers, and the browser's
  speech recognition for voice questions. The dashboard labels which one answered
  ("Paala rules" or "Amazon Bedrock"). Every other service in the table runs live.
- Crop damage limits are prototype values from agronomy guidance. They should be checked
  against KVK and ICAR advisories, and the crop-temperature model calibrated with field
  sensors.
- SMS to Indian numbers needs DLT sender registration, so the demo delivers by email.
  The next channels are WhatsApp and an automated voice call (Amazon Connect) for
  basic phones.
- Next: Punjabi and Rajasthani voices, sign-up by missed call, and alerts at village level
  shared through the farmer-producer organisation.

## Data and credits

Weather data from [Open-Meteo](https://open-meteo.com) (CC BY 4.0), including its
historical archive. Map by [Leaflet](https://leafletjs.com) (BSD-2) with Esri
World Dark Gray tiles. Demo farmers are fictional.

## AI tools used

I used **Claude Code** (Anthropic) as an AI coding assistant for parts of the code
and documentation. I reviewed, ran and tested the project myself.
