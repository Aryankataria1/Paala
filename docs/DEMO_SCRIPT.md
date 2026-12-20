# Demo video script: about 2:55, clip by clip

The form asks the video (max 3:00) to cover: **About the project · Tech stack and
architecture · How you have used AWS · Learning and growth (optional).** The four title
cards below follow those headings in order.

**How it's made:** record silent screen clips (C1–C6) with Win + Alt + R, record the phone
with its own screen recorder (P1), then in CapCut put P1 **on top of C3** as a
picture-in-picture, and record the voice-over clip by clip with CapCut's mic button.
Only say what the screen shows. Don't mention Bedrock or Transcribe (not enabled).

---

## Before recording (10 min)

1. **Phone:** open https://t.me/Paala_frost_bot?start=f003 and tap **Start**. The bot now
   follows Rameshwar's field (Hisar). Turn on Do Not Disturb.
2. **Laptop:** open https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003
   and click **Officer sign-in** (top left) and sign in, because the *Send Telegram voice
   alert* button needs it. Reload the page once: the button only appears after the phone is
   connected.
3. Open the other tabs in order: the diagram
   (https://github.com/Aryankataria1/Paala/blob/main/docs/architecture.svg), the AWS console
   tabs for C5, and https://github.com/Aryankataria1/Paala.
4. Do Not Disturb on the laptop, browser zoom 100%.

---

## The clips and what to say

Lines in **[brackets]** are what's on screen while you say the line under it.

### 🟦 Title card "1 · About the project" (2 s, no voice)

### C1 · Dashboard (8 s)
**Record:** the masthead and map, then slowly scroll the farm list.
> **[map and farm list]**
> Every winter in North India, ground frost, called *paala*, can destroy a farmer's crop in
> just one night.

### C2 · Frost replay (30 s)
**Record:** click *Replay · 11 Jan 2026 frost*, wait for red pins, click **Rameshwar, Hisar**,
hover the SEVERE stamp, then move the mouse slowly along the chart.
> **[click Replay]**
> This is the real weather from the night of 11 January 2026.
>
> **[click Rameshwar]**
> Rameshwar grows mustard in Hisar.
>
> **[dotted line]**
> The dotted line is the air temperature. It stays above 3 degrees, so a normal weather app
> says: no frost.
>
> **[red line]**
> The red line is Paala's estimate at the crop. It's colder, because the sky is clear and
> there's no wind.
>
> **[where it crosses, about 4 AM]**
> At 4 AM, it crosses the damage line. Severe frost.
>
> Paala knows his mustard is at its weakest stage, because it tracks the crop from its
> sowing date.

### C3 + P1 · The alert reaches his phone (40 s): the phone video sits on top of the dashboard
**Record on the laptop (C3):** in Rameshwar's panel, scroll to the Hindi message, then click
**Send Telegram voice alert** and keep recording about 35 seconds while the status line says
it was sent.
**Record on the phone at the same moment (P1):** start the phone's screen recorder (with
**media sounds** on) *before* you click the button. The alert arrives as text and a voice
note. Play the voice note for about 6 seconds, then tap **❄️ कल रात पाला?** and play a few
seconds of the answer. Stop.
**In CapCut:** put P1 on a track above C3, shrink it to the right side of the screen
(about 40% height, rounded corners), and line it up so the message arrives just after the
click. Keep P1's sound on (the Hindi voice); mute C3.
> **[Hindi message on the dashboard]**
> Paala writes the advice in Hindi, in the farmer's own name.
>
> **[click Send Telegram voice alert, phone appears]**
> At 5 PM, it goes straight to the farmer's phone on Telegram, as a voice note made by
> Amazon Polly.
>
> **[voice note plays: stay quiet for about 5 seconds]**
>
> **[tap ❄️ कल रात पाला?]**
> He can tap a question, like "Will there be frost tomorrow night?", and hear the answer for
> his own field.
>
> **[answer plays: stay quiet for about 4 seconds]**
>
> On safe nights, he still gets a short message, so he knows Paala is watching. Alerts also
> go out by email.

**Subtitles:** add an English line over the Hindi voice, e.g. *"Severe frost tonight. Water
your field lightly between 5 and 7 PM."*

### 🟦 Title card "2 · Tech stack and architecture" (2 s)

### C4 · Diagram (25 s)
**Record:** the architecture diagram full screen; point at the top flow, then the bottom.
> **[top flow]**
> Here's how it works. Every evening at 5 PM, Paala checks the weather forecast for every
> field, works out the frost risk for that crop, and sends the alert.
>
> **[bottom flow]**
> The second part is the website and the Telegram bot, where people can ask questions.
>
> The code is Python, the website is HTML and JavaScript, and the forecasts come from
> Open-Meteo.

### 🟦 Title card "3 · How I used AWS" (2 s)

### C5 · AWS console, Mumbai region (45 s, about 5 s per tab)
Tabs, in order: CloudFormation stack *paala* → Resources · EventBridge rule
(`cron(30 11 * * ? *)`) · Lambda NightlyScanFunction → Monitor → newest CloudWatch log ·
S3 bucket `alerts/` mp3 files · DynamoDB Fields table → one item with `sowing_date` · SNS
topic · API Gateway routes · Amplify app · Parameter Store list (**never** click a value).
Blur your email (SNS) and account ID (top right) in CapCut.
> **[CloudFormation]** Everything runs on AWS, in the Mumbai region, deployed with one
> template.
>
> **[EventBridge]** EventBridge starts the frost check every day at 5 PM.
>
> **[Lambda logs]** AWS Lambda runs the check for every field.
>
> **[S3]** Amazon Polly creates the Hindi voice notes, and S3 stores them.
>
> **[DynamoDB]** DynamoDB saves every farmer, their crop, their sowing date, and every alert
> sent.
>
> **[SNS]** Amazon SNS sends the email alerts.
>
> **[API Gateway]** API Gateway connects the website and the Telegram bot.
>
> **[Amplify]** Amplify hosts the website.
>
> **[Parameter Store]** And all secret keys are stored safely, encrypted, in Parameter
> Store.

### 🟦 Title card "4 · Learning and growth" (2 s)

### C6 · Ending (20 s)
**Record:** the map with red pins, then the GitHub page.
> **[map]**
> What I learned: the air temperature is not enough. What really matters is the crop's own
> temperature, and its growth stage.
>
> I also learned to build a complete serverless app on AWS.
>
> And when WhatsApp needed business verification from Meta, I built Telegram delivery
> instead, and it works today.
>
> **[GitHub page]**
> This is Paala: a frost warning that reaches the farmer before the frost does. Thank you.

---

**Total ≈ 2:55.** Over 3:00? Cut, in this order: "On safe nights…" (C3+P1), the Open-Meteo
line (C4), the Amplify line (C5).

**Export:** CapCut → Export → 1080p, 30 fps, MP4. Upload to YouTube as **Unlisted** with the
title and description from `docs/SUBMISSION_TEXT.md`, then check the link in an incognito
window.
