# Demo video script: under 3:00

Record at 1920×1080 with OBS or the Windows Game Bar (Win + Alt + R). Use the browser at
100% zoom with the dashboard full screen. Speak slowly. **Every AWS claim must be visible
on screen, and only say what the screen shows.** Upload to YouTube as *Unlisted*, then
open the link in a signed-out (incognito) window to check it.

**Add English subtitles over every Hindi voice clip** (YouTube Studio → Subtitles, or burn
them in). Most judges don't speak Hindi, and Polly reading Hindi means nothing to them
without them. Don't say "Bedrock" or "Transcribe" unless they actually run on the account
by the time you record.

Live site: https://main.d1atticl6qewds.amplifyapp.com/index.html

---

### 0:00–0:20 · The problem (one farmer, one night)
**Screen:** a photo of a mustard field in flower, then a frost-damaged one (photos you have
the rights to, such as Wikimedia Commons with credit), then the Paala masthead.

> "Every December and January, on clear and still nights, ground frost, *paala*, can
> wipe out a flowering crop in one night. Farmers *can* save it with a light irrigation
> in the evening, but only if they know **by evening**. A weather app says '3 degrees'.
> On a clear, calm night the crop itself can be below zero."

### 0:20–0:45 · Register once
**Screen:** click *Officer sign-in* (top left) and sign in (Amazon Cognito). Sign in once
before recording if you want to skip this; the bar then shows *Officer: your email*.
**Screen:** *+ Register a field*. Type a name and a WhatsApp number. Choose **Punjab**, type
"Raik" and pick **Raikot, Ludhiana district** from the dropdown (the map jumps there).
Crop: Mustard. Sowing date: about six weeks ago. Point at the line under it: *"Today:
flowering (day 46)…"*. Save.

> "An FPO or KVK officer signs in, and registers a farmer once: name, WhatsApp number, the village from
> this list, the crop and the day it was sown. Paala never asks for the growth stage. It
> works it out every night from the sowing date."

### 0:45–1:15 · Why this crop, why tonight
**Screen:** click *Replay · 11 Jan 2026 frost*. Three fields turn red. Click **रामेश्वर,
Hisar**: the stamp, the season ruler, then the chart.

> "This is the real weather of 11 January 2026, last winter's coldest night. Rameshwar's
> mustard is filling its pods, and it is damaged below zero. The dotted line is the air
> temperature: it never goes below 3 degrees, so a weather app would say 'cold, but no
> frost'. The red line is Paala's estimate at crop level, colder because the sky is clear
> and the air is calm. It crosses the damage line at 4 AM, so SEVERE.
> Sukhwinder's wheat in Bathinda saw the same cold, but tillering wheat tolerates minus 6,
> so no false alarm."

Optional, 5 seconds: on the *Tonight* tab, Hardev's chickpea at Sri Ganganagar says
**vegetative, flowering in about 6 days**: "From that night, his frost limit rises by 4
degrees on its own."

### 1:15–1:40 · The alert reaches the farmer
**Screen:** the *Next five nights* strip, then the Hindi message (with subtitles). Press
**▶ Listen**: the label under the message says *voice by Amazon Polly*. Then cut to your
**phone**: in the Paala Telegram bot, the alert arrives as text and a **voice note**; play it
(click *Send Telegram voice alert* on the dashboard, or send `/demo` to the bot, just
before). Give this shot about 20 seconds: it is the strongest moment. Briefly show the
**alert email** too.

> "At 5 PM Rameshwar gets this in Hindi, in his name: water the field this evening, and
> what to do before 4 AM, read aloud by Amazon Polly. It arrives on his phone as a
> Telegram voice note, and by email through Amazon SNS, linking to his own page."

### 1:40–2:10 · The farmer asks back (Telegram + the farmer's page)
**Phone first:** in the bot, tap **❄️ कल रात पाला?**; a spoken answer comes back. Then:
**Screen:** click *Farmer's page ↗* (or open it on your phone). Show the big status, then
tap the mic and say *"कल रात पाला पड़ेगा?"* (Will there be frost tomorrow night?). The
answer appears and is spoken. Then tap *"फसल की अवस्था क्या है?"*.

> "This page is for Rameshwar, on his phone, in Hindi. He can ask by voice about his own
> field: tomorrow night, his crop's stage, whether to water. Paala answers and speaks the
> reply. For anything else, the free Kisan Call Centre is one tap away."

**If Bedrock and Transcribe are enabled by then** (the chat label says *Amazon Bedrock*),
add: *"Amazon Transcribe understands his Hindi and Bedrock writes the answer."*

### 2:10–2:40 · Built on AWS (show it, don't just say it)
**Screen:** the architecture diagram for 5 seconds, then quick cuts (about 3 seconds each)
in the AWS console, region ap-south-1:
1. **EventBridge** rule `cron(30 11 * * ? *)`, "5 PM IST"
2. **Lambda** `NightlyScanFunction`, Monitor tab, then CloudWatch logs from a run
3. **DynamoDB** fields table (a farmer with `sowing_date`) and alerts table
4. **S3** bucket, `alerts/…mp3` voice files
5. **SNS** topic with subscriptions, one with a `farmer_id` filter policy
6. **Amplify** app with its live URL
7. **Cognito** user pool `paala-officers` (one officer account)

> "Everything is serverless on AWS. EventBridge triggers Lambda every evening. Lambda scores
> every field, Polly voices the advice, S3 stores it, SNS delivers it to each farmer, and
> DynamoDB keeps the fields and every alert. The dashboard and the farmer's page run on
> API Gateway and Amplify. One SAM template deploys it all."

### 2:40–2:55 · Close
**Screen:** the map with red pins, then the repo URL and "Aryan Kataria".

> "Paala: a frost warning that reaches the farmer before the frost does.
> Built for Winter Hacks on AWS."

---

**Before recording:**
1. `powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1` so fresh alert emails
   arrive.
2. Open https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003 for the replay,
   and https://main.d1atticl6qewds.amplifyapp.com/farmer.html?id=f003&night=demo for the farmer's page.
3. Allow the microphone in the browser once before recording the voice question.
4. On your phone, open https://t.me/Paala_frost_bot?start=f003 and tap Start, so the bot is
   linked to Rameshwar's field (it moves your chat off any other field).
