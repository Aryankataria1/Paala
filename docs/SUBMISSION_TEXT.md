# Ready-to-paste text for the submission and YouTube

## Submission form

**Project name:** Paala (पाला)

**Tagline (one line):**
Hindi frost warnings, with a voice note, that reach North Indian farmers by 5 PM, before the frost does.

**Short description (2–3 sentences):**
Paala checks every registered field each evening at 5 PM, estimates how cold the crop itself
will get overnight, and compares it with the damage limit for that crop at its current growth
stage, which it works out every night from the sowing date. Farmers at risk get a Hindi alert
with a voice note (on Telegram, and by email) saying exactly what to do tonight, and a link
to their own page where they can ask follow-up questions by voice and see the next five nights.
It runs serverless on AWS: EventBridge, Lambda, Polly, S3, SNS, DynamoDB, API Gateway, Cognito
and Amplify, with Bedrock and Transcribe wired in.

**Links:**
- Repo: https://github.com/Aryankataria1/Paala
- Live dashboard: https://main.d1atticl6qewds.amplifyapp.com/index.html
- Frost-night demo: https://main.d1atticl6qewds.amplifyapp.com/index.html?night=demo&field=f003
- Video: _paste the YouTube link_
- Telegram bot (try it): https://t.me/Paala_frost_bot?start=f003
- Writeup: https://github.com/Aryankataria1/Paala/blob/main/docs/WRITEUP.md

**Team:** Aryan Kataria (solo)

**AI tools used:** Claude Code (AI coding assistant).

## YouTube

**Title:**
Paala – Hindi frost alerts for farmers, built on AWS | Winter Hacks 2026

**Visibility:** Unlisted (or Public). Check the link in a signed-out window before submitting.

**Description:**
Paala (पाला = ground frost) warns North Indian farmers by 5 PM when tonight's frost will damage
their crop, in Hindi, with a voice note, and tells them exactly what to do.

In this demo:
0:00 The problem: one clear night can destroy a flowering mustard or chickpea crop
0:20 Register once: village from a list, sowing date, phone number
0:45 Replay of the real frost night of 11–12 January 2026: why this crop, why tonight
1:15 The Hindi alert: Amazon Polly voice note on Telegram, email via Amazon SNS
1:40 The farmer's own page: ask by voice about tomorrow night and the crop's stage
2:10 Built on AWS: EventBridge, Lambda, DynamoDB, S3, Polly, SNS, API Gateway, Cognito, Amplify

Live: https://main.d1atticl6qewds.amplifyapp.com/index.html
Code: https://github.com/Aryankataria1/Paala

Built by Aryan Kataria for WeMakeDevs Winter Hacks 2026 (Bharat Builds Tour, with AWS Builder Center).
Weather data: Open-Meteo (CC BY 4.0). Demo farmers are fictional.
