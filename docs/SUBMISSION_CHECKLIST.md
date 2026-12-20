# Winter Hacks 2026: submission checklist for Paala

Deadline: **Sunday 20 Dec 2026, midnight IST.** Target: submit by **Sunday 6 PM**.
Source: wemakedevs.org/aws/winter and its Rules page (last updated 16 Dec 2026).

## Eligibility (team: Aryan Kataria (lead), Sameer, Om)

- [ ] Registered on WeMakeDevs and **checked in** to Winter Hacks
- [ ] AWS Builder Center profile created (free, no card needed)
- [ ] **Student enrollment verified on Builder Center**. This is mandatory, and the fast-track interview checks it. Upload a student ID, fee receipt or enrollment letter.
- [ ] Profile picture and bio added on Builder Center (asked for, and earns badges)
- [ ] Optional: joined the WeMakeDevs space on Builder Center and introduced yourself

> Builder Center is your **identity and verification**. It is **not** an AWS account:
> it can't run Lambda, Bedrock, etc. Deploying needs a separate AWS account
> (new accounts get up to $200 in credits; more can be requested from the organisers).

## Judging criteria → where Paala covers each one

| # | Criterion | How Paala covers it | Show it in the video at |
|---|---|---|---|
| 01 | Idea and impact | Frost damages rabi crops across North India every Dec–Jan; acting by evening (light irrigation, then smoke on SEVERE nights, covers for nurseries) protects the crop. A specific person (a mustard or chickpea farmer), a specific decision, Hindi voice delivery. | 0:00–0:25 |
| 02 | Built on AWS | EventBridge → Lambda → Polly → S3 → SNS, DynamoDB, API Gateway, Amplify (Bedrock and Transcribe wired in, pending account enablement: don't claim them in the video unless they run). **Must be visible in the video**, not just the writeup. | 1:45–2:35 |
| 03 | Design and usability | Map dashboard, risk list, overnight chart against the crop's damage limit, Hindi message bubble, Ask Paala chat with suggested questions, mobile layout | 0:25–1:45 |
| 04 | Execution | One complete flow works end to end: forecast → risk → Hindi advice → voice → alert. Real weather, including a replay of a real frost night. 79 unit tests. | throughout |
| 05 | Demo video | Under 3 minutes, YouTube public or unlisted, link checked in a signed-out browser | — |

## Hard rules

- [x] Repo created during the event (first commit 17 Dec 2026). Keep committing daily.
- [x] Repo is **public** on GitHub: https://github.com/Aryankataria1/Paala
- [ ] Video shows AWS in use: console screens and live calls, not just logos
- [ ] Every feature mentioned in the writeup appears in the video
- [x] Writeup lists the AI coding tools used (see WRITEUP.md)
- [x] Third-party code and data credited with licences (Open-Meteo, Leaflet, Esri tiles)
- [ ] One submission per team, on the Winter Hacks form

## Build status

- [x] Frost risk engine with crop-stage limits
- [x] Hindi advice (Bedrock + template fallback)
- [x] Replay of the real frost night of 11–12 Jan 2026
- [x] Map dashboard
- [x] Ask Paala (voice and text questions)
- [x] Field registration: village dropdown, sowing date (stage auto-updates), WhatsApp + email contacts
- [x] Farmer page (farmer.html): Hindi status, voice, 5-night outlook, Ask Paala by voice
- [x] One-command deploy script (deploy.ps1)
- [x] Deployed to AWS (ap-south-1): Lambda, EventBridge, DynamoDB, S3, Polly, SNS, API Gateway, Amplify
- [x] Polly voice tested live (S3 link HTTP 200, audio/mpeg)
- [ ] Bedrock + Transcribe: waiting for AWS to enable them on the new account (site falls back automatically; writeup says so)
- [x] SNS email subscription confirmed; demo scan sent 5 alert emails
- [x] Dashboard live on Amplify: https://main.d1atticl6qewds.amplifyapp.com/index.html
- [x] Officer sign-in (Cognito): register, edit, remove fields; viewing stays public
- [ ] Create your officer account: `.\create-officer.ps1 -Email you@example.com`
- [ ] If the form has a notes field, give judges a demo officer login there (not in the repo)
- [x] Architecture diagram (docs/architecture.svg) and README screenshots
- [ ] Video recorded, uploaded, link checked
