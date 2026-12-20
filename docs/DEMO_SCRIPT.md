# Demo video script: 2:55, in the form's four sections

The submission form asks the video to cover, in at most 3 minutes:
**About the project · Tech stack and architecture · How you have used AWS · Learning and growth.**
This script follows those four headings in that order. Put a 2-second title card at the
start of each section (e.g. "2 · Tech stack and architecture") so judges can tick them off.

Record at 1920×1080 with OBS or the Windows Game Bar (Win + Alt + R), browser at 100% zoom.
Speak slowly. Only claim what the screen shows. Add English subtitles over the Hindi voice
clips (YouTube Studio → Subtitles). Don't say "Bedrock" or "Transcribe": they aren't enabled
on the account. Upload as **Unlisted**, then open the link in an incognito window to check.

Live site: https://main.d1atticl6qewds.amplifyapp.com/index.html

---

## 1 · About the project (0:00–1:15)

### 0:00–0:15 · The problem
**Screen:** title card "Paala (पाला) – frost alerts for farmers", then the dashboard masthead.

> "Every winter in North India, ground frost, *paala*, can destroy a flowering mustard or
> chickpea crop in one clear, still night. A light irrigation in the evening saves it, but
> only if the farmer knows by 5 PM. A weather app says 3 degrees; at crop level, on a clear
> calm night, it can be below zero."

### 0:15–0:45 · Why this crop, why tonight
**Screen:** click *Replay · 11 Jan 2026 frost*. Fields turn red. Click **Rameshwar, Hisar**:
the stamp, then the chart.

> "This is the real weather of 11 January 2026. The dotted line is air temperature: it never
> drops below 3 degrees. The red line is Paala's crop-level estimate, colder because the sky
> is clear and the air is calm. It crosses Rameshwar's damage line at 4 AM, so SEVERE.
> Paala knows his crop is filling pods because it works out the growth stage from the sowing
> date he gave once. Wheat nearby tolerates minus 6, so no false alarm there."

### 0:45–1:15 · It reaches the farmer, and he can ask back
**Phone (the strongest shot, give it time):** in the Paala Telegram bot, the alert arrives as
Hindi text and a **voice note**; play 5 seconds of it. Tap **❄️ कल रात पाला?** and the
spoken answer comes back. Flash the alert email for 2 seconds.

> "At 5 PM he gets this on Telegram, in Hindi, in his name, as a voice note, because many
> farmers don't read comfortably. He can tap or type a question about his own field and
> hears the answer. On safe nights he still gets one short line, so he knows Paala is
> watching. Alerts also go by email."

## 2 · Tech stack and architecture (1:15–1:45)

**Screen:** `docs/architecture.svg` full screen (open it from the GitHub repo). Point at
each part as you say it.

> "The stack: a Python 3.13 backend with no external libraries, a plain HTML and JavaScript
> dashboard with a Leaflet map, free Open-Meteo forecasts, and the Telegram Bot API.
> Two flows. Every evening a scheduled job reads each field's forecast, estimates crop-level
> temperature from cloud, wind and humidity, compares it with that crop's limit at today's
> growth stage, then voices and sends the alert. The second flow is the dashboard and the
> farmer's questions, served through an API."

## 3 · How I used AWS (1:45–2:30)

**Screen:** quick cuts, about 4 seconds each, in the AWS console, region **ap-south-1**:
1. **EventBridge** rule `cron(30 11 * * ? *)`, "5 PM IST"
2. **Lambda** `NightlyScanFunction` → Monitor → a CloudWatch log line like
   `"alerts_sent": …, "daily_sent": …`
3. **Amazon Polly** → the S3 bucket with `alerts/…mp3` voice files
4. **DynamoDB** fields table (a farmer with `sowing_date`) and the alerts table
5. **SNS** topic with an email subscription
6. **API Gateway** HTTP API routes (`/scan`, `/ask`, `/telegram`)
7. **Amplify** app with the live URL
8. **Systems Manager Parameter Store**: the Telegram and WhatsApp keys, stored encrypted
9. (If shown in the app) **Cognito** user pool for officer sign-in

> "Everything runs serverless on AWS in Mumbai. EventBridge triggers Lambda at 5 PM.
> Lambda scores every field, Amazon Polly speaks the Hindi advice, S3 stores the voice
> notes, SNS emails the alerts, and DynamoDB keeps every field and every alert as an audit
> trail. API Gateway and Lambda serve the dashboard and the Telegram bot, Amplify hosts the
> site, and secrets live encrypted in Parameter Store. One SAM template deploys all of it."

## 4 · Learning and growth (2:30–2:55)

**Screen:** the map with red pins, then the GitHub URL and "Aryan Kataria".

> "What I learned: the useful number isn't the air temperature, it's the crop's temperature
> and the crop's stage, and that's what makes an alert worth trusting. I learned to build
> serverless on AWS end to end with SAM. And I learned to design for delivery: WhatsApp
> voice alerts are built and connected, but Meta has to verify the business first, so I
> made delivery pluggable and shipped Telegram, which works today.
> Paala: a frost warning that reaches the farmer before the frost does."

---

**Before recording (5 minutes):**
1. On your phone, open https://t.me/Paala_frost_bot?start=f003 and tap **Start**, so the bot
   is linked to Rameshwar's field.
2. Open https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003
3. Open the AWS console in Mumbai (ap-south-1) with the tabs above ready, in order.
4. Just before the phone shot, send `/demo` to the bot so the voice note arrives on camera.
5. Optional: `powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1` for a fresh
   alert email.

**Easiest way to record:** record the screen parts and the phone part separately (phone:
its built-in screen recorder), then join them in CapCut. Add the four section title cards
and the Hindi subtitles there.
