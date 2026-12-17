# Demo video script: under 3:00

Record at 1920×1080 with OBS or the Windows Game Bar. Use the browser at 100% zoom
with the dashboard full screen. Speak slowly. **Every AWS claim must be visible on
screen.** Upload to YouTube as *Unlisted*, then open the link in a signed-out
(incognito) window to check it.

---

### 0:00–0:25 · The problem (one farmer, one night)
**Screen:** a photo of a mustard field in flower, then a frost-damaged one (use photos
you have the rights to, such as Wikimedia Commons with credit), then the Paala logo.

> "This is Gurpreet's mustard field in Ludhiana. Every December and January, on
> clear and still nights, ground frost, *paala*, can wipe out the flowers in a
> single night. Farmers *can* save the crop with a light irrigation in the evening
> or a little smoke at night. But only if they know **by evening** that tonight is
> the night. A weather app says '4 degrees'. On a clear night, the crop itself can
> be below zero."

### 0:25–0:50 · What Paala does
**Screen:** the dashboard on the *Tonight* tab, then a click on *Replay: 11 Jan 2026 frost*.

> "Paala checks every registered field at 5 PM. Tonight is mild, so everything is
> safe. Here's the real weather of 11 January 2026, last winter's coldest night.
> Three fields turn red."

### 0:50–1:20 · Why this crop, why tonight
**Screen:** click Sri Ganganagar (chickpea) and point at the chart, then click Bathinda (wheat).

> "Hardev's chickpea is flowering. Flowers are damaged below 2 degrees. The grey
> line is the forecast air temperature. The red line is Paala's estimate at crop
> level: clear sky and calm air make it about 2 degrees colder. It crosses the
> damage line before dawn, so SEVERE. Meanwhile Sukhwinder's wheat in Bathinda saw
> the same cold, but tillering wheat tolerates minus 6, so Paala doesn't send a
> false alarm."

### 1:20–1:45 · The message and the voice
**Screen:** the Hindi message bubble, then press *▶ सुनें* (play the **Polly mp3 from the
deployed app**). Then show the **SNS alert email** arriving.

> "This is what Hardev receives at 5 PM, in Hindi, in his name, with exactly
> what to do and when. And because many farmers prefer to listen, it's also a voice
> message from Amazon Polly."

### 1:45–2:10 · Ask Paala
**Screen:** click the mic and ask out loud *"धुआं कब करना है?"* (When should I make
smoke?). The transcript appears, the answer appears and is spoken.

> "He can ask back by voice. Paala answers about *his* field tonight, and Amazon
> Polly speaks the reply."

**If Bedrock and Transcribe are on by then** (the chat label says *Amazon Bedrock*), say
instead: *"Amazon Transcribe understands his Hindi, Bedrock answers about his field
tonight, and Polly speaks the reply."* Only say what the screen shows.

### 2:10–2:40 · Built on AWS (show it, don't just say it)
**Screen:** the architecture diagram for 5 seconds, then quick cuts (about 4 seconds each)
in the AWS console, region ap-south-1:
1. **EventBridge** rule `cron(30 11 * * ? *)`, labelled "5 PM IST"
2. **Lambda** `NightlyScanFunction`, Monitor tab, then CloudWatch logs from a run
3. **DynamoDB** alerts table with today's items
4. **S3** bucket, `alerts/…mp3` files
5. **SNS** topic `paala-AlertTopic-…` with your confirmed email subscription
6. **Polly** (optional): the Lambda log line `polly` / the mp3 playing from S3
7. **Amplify** app with its live URL
8. Only if they're enabled by then: **Bedrock** (Lambda log with Bedrock output) and
   **Transcribe** jobs list (`paala-…`, COMPLETED, hi-IN)

> "Everything is serverless on AWS. EventBridge triggers Lambda every evening.
> Lambda scores every field, Polly voices the advice, S3 stores it, SNS delivers it
> and DynamoDB keeps the history. The dashboard runs on API Gateway and Amplify.
> One SAM template deploys it all, and Bedrock is wired in to write the advice."

### 2:40–2:55 · Close
**Screen:** the map with red pins, then the repo URL and "Aryan Kataria".

> "Paala: a frost warning that reaches the farmer before the frost does.
> Built for Winter Hacks on AWS."

---

**Before recording** (deployed and email confirmed already): run
`powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1` so fresh alert emails
arrive with working voice links, then open
https://main.d1atticl6qewds.amplifyapp.com/?night=demo&field=f006 to start on the frost replay.

**If you have 10 spare seconds:** show **Register a farmer's field**. Type a name, pick
mustard at flowering, click the map, and save. The new field appears with tonight's risk
straight away.
