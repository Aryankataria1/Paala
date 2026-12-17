# Paala (पाला) – frost warnings for North Indian farmers

> Built for **WeMakeDevs Winter Hacks 2026** (Bharat Builds Tour, with AWS Builder Center).

Every December and January, ground frost (*paala*) damages mustard, potato,
chickpea, wheat and vegetable crops across Punjab, Haryana, UP and Rajasthan. The
damage is preventable: a light evening irrigation, a little smoke after midnight
or covering a nursery can save the crop. But a farmer has to know **by 5 PM that
tonight is the night**, and general weather apps show air temperature, not frost
risk for *their* crop at *its* growth stage.

**Paala** checks tonight's forecast for every registered field at 5 PM. It
estimates how cold the crop itself will get and compares that with the crop
stage's frost limit. If the crop is at risk, it sends the farmer a short **Hindi
voice message** saying what to do and when.

## How it works

```
EventBridge (5 PM IST daily)
        │
        ▼
Lambda: nightly_scan ──► Open-Meteo hourly forecast (free)
        │                 temp, dew point, cloud, wind, surface temp
        ├─► Frost risk engine: canopy temp ≈ air − radiative cooling
        │   (clear sky, calm wind, dry air) vs. crop-stage critical temp
        ├─► Amazon Bedrock (Nova): personalised Hindi advice
        ├─► Amazon Polly (Kajal, hi-IN neural): voice note → S3
        ├─► Amazon SNS: alert with text + voice link
        └─► DynamoDB: fields + alert history
                              ▲
API Gateway + Lambda: api ────┘──► Dashboard (Amplify)
        │
        └─ Ask Paala: farmer's voice question ─► Amazon Transcribe (hi-IN)
             ─► Bedrock answers from that field's facts ─► Polly reply
```

| AWS service | Role |
|---|---|
| EventBridge Scheduler | Daily 5 PM IST scan |
| Lambda | Scan pipeline + dashboard API |
| Bedrock (Amazon Nova Lite) | Writes the farmer's Hindi advice from facts and allowed actions |
| Polly | Hindi neural voice for alerts and answers |
| Transcribe | Farmer's spoken Hindi question → text |
| S3 | Voice notes (14-day lifecycle) |
| SNS | Alert delivery |
| DynamoDB | Registered fields, alert history |
| API Gateway (HTTP API) | `/scan`, `/fields`, `/alerts`, `/risk`, `/ask`, `/transcribe` |
| Amplify | Hosts the dashboard |

### The frost model

Radiation frost forms on **clear, calm, dry** nights, when the crop canopy can be
3–5 °C colder than the 2 m air temperature that forecasts report. For each
hour from 6 PM to 9 AM we estimate:

```
canopy ≈ air_temp − (1 + 2·clear_sky + 1·calm_wind + 0.5·dry_air)
```

We also take the model's surface temperature if it is colder. The night's
coldest canopy estimate is then compared with the **critical temperature for that
crop and growth stage**. For example, mustard at flowering is about 0 °C, while
wheat at tillering is about −6 °C.

| Margin (canopy − critical) | Level |
|---|---|
| ≤ 0 °C | SEVERE |
| ≤ 1.5 °C | WARNING |
| ≤ 3 °C | WATCH |
| otherwise | SAFE |

Critical temperatures in `backend/src/paala/crops.py` are prototype guideline
values. They should be checked against KVK / ICAR advisories before real use.

### Ask Paala

A farmer can ask a follow-up by voice, such as *"क्या आज रात सिंचाई करूं?"*
("Should I irrigate tonight?"). The answer is about **their own field tonight**:
Bedrock gets that field's risk facts and the allowed actions, and must answer in
simple Hindi without suggesting chemicals. Off-topic questions are redirected to
the local Krishi Vigyan Kendra. Locally, a rule-based Hindi responder answers the
common questions, and the browser's speech recognition stands in for Transcribe.

## Run locally (no AWS account needed)

```bash
cd backend
python -m unittest discover -s tests -v   # unit tests
python scripts/run_local.py               # tonight's live scan for the seed farmers
python scripts/run_local.py --night demo  # replay last winter's frost night (11-12 Jan 2026)
python scripts/serve_local.py             # dashboard at http://localhost:8787
```

The dashboard's **Replay** tab runs the same pipeline on the real weather of
11–12 January 2026 (Open-Meteo historical archive), last winter's coldest night
across the demo farms. That is how the demo shows real alerts on a mild night.

Without `PAALA_USE_BEDROCK=1`, advice comes from built-in Hindi templates.

## Deploy to AWS

Requires the AWS CLI and SAM CLI with credentials configured. Region `ap-south-1`
(Mumbai) is recommended. Enable access to Amazon Nova Lite in the Bedrock console first.

```bash
cd backend
sam build
sam deploy --guided            # set AlertEmail to receive demo alerts
python scripts/seed_dynamodb.py <FieldsTableName from outputs>
aws lambda invoke --function-name <NightlyScanFunctionName> out.json
```

## Repository layout

```
backend/
  src/paala/       forecast, risk engine, crop table, advice, scan pipeline
  src/handlers.py  Lambda entry points
  template.yaml    SAM / CloudFormation stack
  data/            seed farmers (demo data)
  scripts/         local runner, DynamoDB seeder
  tests/           unit tests
frontend/          dashboard: map, overnight chart, Hindi message + voice (static, Amplify-hostable)
```

## Roadmap

- WhatsApp or IVR call delivery
- Punjabi and Rajasthani voices
- Calibrate the canopy model against field sensor data
