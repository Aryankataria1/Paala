# Ready-to-paste text for the submission and YouTube

## Submission form

**Project name:** Paala (पाला)

**Tagline (one line):**
Hindi frost warnings, with a voice note, that reach North Indian farmers by 5 PM, before the frost does.

**Short description (2–3 sentences):**
Paala checks every registered field each evening at 5 PM, estimates how cold the crop itself
will get overnight, and compares it with the damage limit for that crop at its current growth
stage. Farmers at risk get a Hindi alert with a voice note saying exactly what to do tonight
(light irrigation, smoke, covers), and can ask follow-up questions about their own field. It
runs serverless on AWS: EventBridge, Lambda, Polly, S3, SNS, DynamoDB, API Gateway and Amplify,
with Bedrock and Transcribe wired in.

**Links:**
- Repo: https://github.com/Aryankataria1/Paala
- Live dashboard: https://main.d1atticl6qewds.amplifyapp.com
- Frost-night demo: https://main.d1atticl6qewds.amplifyapp.com/?night=demo&field=f006
- Video: _paste the YouTube link_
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
0:25 Replay of the real frost night of 11–12 January 2026
0:50 Why this crop, why tonight: crop temperature vs the crop-stage damage limit
1:20 The Hindi message, the Amazon Polly voice note and the alert email
1:45 Ask Paala: questions about your own field
2:10 Built on AWS: EventBridge, Lambda, DynamoDB, S3, Polly, SNS, API Gateway, Amplify

Live: https://main.d1atticl6qewds.amplifyapp.com
Code: https://github.com/Aryankataria1/Paala

Built by Aryan Kataria for WeMakeDevs Winter Hacks 2026 (Bharat Builds Tour, with AWS Builder Center).
Weather data: Open-Meteo (CC BY 4.0). Demo farmers are fictional.
