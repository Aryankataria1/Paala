# Paala (पाला) – frost warnings for North Indian farmers

> Built by **Aryan Kataria** (team leader), **Sameer** and **Om** for **WeMakeDevs Winter Hacks 2026** (Bharat Builds Tour, with AWS Builder Center).
>
> **Live dashboard:** https://main.d1atticl6qewds.amplifyapp.com/index.html · **Frost-night demo:** [https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003](https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003) · **Demo video:** https://youtu.be/Ewpw2KwZOAI

Every December and January, ground frost (*paala*) damages mustard, potato,
chickpea, wheat and vegetable crops across Punjab, Haryana, UP and Rajasthan. The
damage is preventable: a light evening irrigation, a little smoke after midnight
or covering a nursery can save the crop. But a farmer has to know **by 5 PM that
tonight is the night**, and general weather apps show air temperature, not frost
risk for *their* crop at *its* growth stage.

![Paala dashboard replaying the frost night of 11–12 Jan 2026](docs/screenshots/dashboard-frost-replay.png)

**Paala** checks tonight's forecast for every registered field at 5 PM. It
estimates how cold the crop itself will get and compares that with the crop
stage's frost limit. If the crop is at risk, it sends the farmer a short **Hindi
voice message** saying what to do and when.

## How it works

![Paala architecture on AWS](docs/architecture.svg)

| AWS service | Role |
|---|---|
| EventBridge (schedule rule) | Daily 5 PM IST scan |
| Lambda | Scan pipeline + dashboard API |
| Bedrock (Amazon Nova Lite) | Rephrases the Hindi advice and answers questions from the field's facts and allowed actions. *Wired in; waiting for AWS to enable it on this account, so the live site uses the fixed Hindi templates.* |
| Polly | Hindi neural voice for alerts and answers |
| Transcribe | Farmer's spoken Hindi question → text. *Wired in; waiting for AWS to enable it, so the live site uses the browser's speech recognition.* |
| S3 | Voice notes (14-day lifecycle) |
| SNS | Alert delivery |
| DynamoDB | Registered fields, alert history |
| Cognito | Officer sign-in: only FPO/KVK officers can register, edit or remove fields, change contacts and send alerts |
| API Gateway (HTTP API) | `/scan`, `/fields`, `/alerts`, `/risk`, `/ask`, `/transcribe`; a Cognito JWT authorizer guards every route that changes data |
| Amplify | Hosts the dashboard |

### The frost model

Radiation frost forms on **clear, calm, dry** nights, when the crop canopy can be
3–5 °C colder than the 2 m air temperature that forecasts report. For each
hour from 6 PM to 9 AM we estimate:

```
canopy ≈ air_temp − (1 + 2·clear_sky + 1·calm_wind + 0.5·dry_air)
```

Under an overcast sky or fog (cloud cover above 80 %) the clouds send heat back
down, so the estimate stays within 0.3 °C of the air temperature.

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

### Register a field once: the stage takes care of itself

An FPO or KVK officer signs in (**Officer sign-in**, Amazon Cognito), clicks **Register a field** and enters:
- the farmer's name, **WhatsApp number** and (optionally) **email**
- the **village**: choose the state, start typing, and pick it from the dropdown
  (GeoNames villages via Open-Meteo's place search, with district shown). *Pick on map*
  and *Use my location* are there for fields outside a named village.
- the crop and its **sowing date**

Paala never asks for the growth stage. Each crop has a growth calendar
(`CALENDAR` in `backend/src/paala/crops.py`), so every night the stage is worked out from
the days since sowing. Chickpea sown on 25 Oct is *vegetative* on 18 Dec and turns
*flowering* six days later, and from that night its frost limit rises from −2 °C to
+2 °C automatically. The dashboard shows this as a season ruler with today's position.

### Where alerts go

- **Email:** each farmer's email gets its own SNS subscription with a filter policy on
  `farmer_id`, so they receive only their own alerts (after confirming once).
- **Telegram, automatically, as a voice note (live):** the farmer opens their Paala link
  (`t.me/Paala_frost_bot?start=<field id>`) once and taps Start. From then on, every evening
  at 5 PM an at-risk field's farmer gets the Hindi alert as text **and a Polly voice note**,
  with buttons for the common follow-ups (❄️ कल रात पाला? · 💧 सिंचाई करूं? · 🌡️ कितनी ठंड होगी? ·
  🌱 फसल की अवस्था). They can also type or speak a question and get a spoken answer about their
  own field. On nights without a frost warning they still get one short line at 5 PM
  (🟢 no frost tonight, with the expected low), so they know Paala is watching.
  `/demo` replays the 11 Jan 2026 frost night. Try it: **[@Paala_frost_bot](https://t.me/Paala_frost_bot)**.
- **WhatsApp (built, awaiting Meta business verification):** the same alerts through the
  WhatsApp Cloud API: the text and voice note inside WhatsApp's 24-hour window, otherwise an
  approved Hindi template with a **सुनें** button, and answers to the farmer's WhatsApp
  messages. Meta delivers business messages only after it verifies the business, so it is
  switched off on the live demo (`deploy.ps1 -WhatsApp` turns it on) and for
  now *Send on WhatsApp* opens WhatsApp with the message ready to send. See
  [docs/WHATSAPP_SETUP.md](docs/WHATSAPP_SETUP.md).
- Contacts can be added or changed later from the field's panel, and the field itself can be
  edited (name, village, crop, sowing date) or removed. The public API only returns contacts
  masked (`+91 ••••• •3210`).

### Who can change what

Anyone with the link can view the bulletin, replay the frost night, open a farmer's page and
ask Paala. Everything that changes data or reveals a phone number (registering, editing or
removing a field, changing contacts, sending an alert) needs an **officer sign-in**. API
Gateway checks the Amazon Cognito token itself before the Lambda runs, so the rule holds
even for someone calling the API directly. The seven demo farms are locked (no edit or
remove), so a judge with a login can't break the walkthrough for the next one; register a
field of your own to try editing. Officer accounts are created by an admin only:

```powershell
powershell -ExecutionPolicy Bypass -File .\create-officer.ps1 -Email officer@example.com
```

### Follow-up questions: the farmer's own page

Every alert links to `farmer.html?id=…`, a Hindi-first page made for a phone:
tonight's risk in large type, what to do and a **सुनें** (Listen) button, the
**next five nights**, and **Ask Paala**. The farmer can tap a question or press the mic
and speak, for example *"कल रात पाला पड़ेगा?"* ("Will there be frost tomorrow night?"),
*"फसल की अवस्था क्या है?"* ("What stage is my crop at?") or
*"क्या आज रात सिंचाई करूं?"* ("Should I water tonight?"). Answers are about **their
own field**: tonight, the coming nights and the crop's stage, spoken back in Hindi.
Anything else is directed to the free Kisan Call Centre (1800-180-1551), which the page
can also call with one tap. The same chat sits in the officer's dashboard.

Bedrock answers when the account has it enabled. Otherwise a rule-based Hindi
responder answers from the same facts, and the browser's speech recognition stands in
for Transcribe.

### Screenshots

| Farmer's page (phone) | Tonight: live forecast |
|---|---|
| ![Farmer's page](docs/screenshots/farmer-page.png) | ![Tonight view](docs/screenshots/dashboard-tonight.png) |

## Run locally (no AWS account needed)

```bash
cd backend
python -m unittest discover -s tests -v   # unit tests
python scripts/run_local.py               # tonight's live scan for the seed farmers
python scripts/run_local.py --night demo  # replay last winter's frost night (11-12 Jan 2026)
python scripts/serve_local.py             # dashboard at http://localhost:8787
```

Demo deep links: `http://localhost:8787/?night=demo&field=f003` opens the frost replay
on the Hisar mustard field. Add `&ask=कल रात पाला पड़ेगा?` to ask a question.

The dashboard's **Replay** tab runs the same pipeline on the real weather of
11–12 January 2026 (Open-Meteo historical archive), last winter's coldest night
across the demo farms. That is how the demo shows real alerts on a mild night.

Without `PAALA_USE_BEDROCK=1`, advice comes from built-in Hindi templates.

## Deploy to AWS (one command)

Requires the AWS CLI (signed in with `aws login`), the SAM CLI and Python 3.13.

```powershell
powershell -ExecutionPolicy Bypass -File .\deploy.ps1 -AlertEmail you@example.com
```

The script:
1. deploys the SAM stack to `ap-south-1` (Mumbai)
2. loads the demo farmers into DynamoDB (updates only the demo fields, so contacts you add are kept)
3. publishes the dashboard to AWS Amplify Hosting, pointed at the live API
4. runs the frost scan for the 11–12 Jan 2026 replay night (Bedrock, Polly and SNS)
5. smoke-tests the live API and prints the dashboard link

Confirm the SNS subscription email to receive alerts. Add `-SkipScan` to update the code or dashboard without sending alert emails. WhatsApp alerts through the Cloud API are off unless you add `-WhatsApp`; without it the dashboard opens WhatsApp with the alert ready to send. Bedrock is called on demand in
`us-east-1` (Amazon Nova Lite). Re-running the script updates the same stack and app.

### Send fresh demo alerts

```powershell
powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1
```

Runs the deployed nightly Lambda for the 11–12 Jan 2026 frost night, so the alert emails
arrive with new Polly voice links. Add `-Night tonight` for tonight's real forecast.

## Repository layout

```
backend/
  src/paala/       forecast, risk engine, crop table, advice, scan pipeline
  src/handlers.py  Lambda entry points
  template.yaml    SAM / CloudFormation stack
  data/            seed farmers (demo data)
  scripts/         local runner, DynamoDB seeder
  tests/           unit tests
frontend/          index.html: officer dashboard (map, risk list, season ruler, contacts, registration)
                   farmer.html: the farmer's Hindi page (risk, voice, 5-night outlook, Ask Paala)
deploy.ps1         one-command deploy to AWS (SAM + data + Amplify + smoke test)
send-demo-alerts.ps1  re-run the nightly scan on AWS to send fresh alert emails
setup-telegram.ps1    one-time Telegram bot setup (token into SSM, webhook)
setup-whatsapp.ps1    one-time WhatsApp Cloud API setup (keys into SSM, template, redeploy)
create-officer.ps1    add an FPO/KVK officer account (Amazon Cognito)
```

## Roadmap

- A verified WhatsApp Business number (beyond Meta's 5-recipient test number), and IVR calls
  for basic phones
- Officers scoped to their own FPO/KVK (today any officer can manage every field)
- Punjabi and Rajasthani voices
- Calibrate the canopy model against field sensor data

## License

MIT, see [LICENSE](LICENSE). Weather data: Open-Meteo (CC BY 4.0).
