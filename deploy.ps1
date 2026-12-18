<#
  Paala: one-command deploy to AWS.

    .\deploy.ps1 -AlertEmail you@example.com

  1. Builds and deploys the SAM stack (Lambda, EventBridge, DynamoDB, S3, SNS, API Gateway)
  2. Loads the demo farmers into DynamoDB
  3. Publishes the dashboard to AWS Amplify Hosting, pointed at the live API
  4. Runs the frost scan for the 11-12 Jan 2026 replay night (Bedrock + Polly + SNS)
  5. Smoke-tests the live API and prints the links

  Needs: AWS CLI (signed in: `aws login`), SAM CLI, Python 3.13.
  Re-running is safe: it updates the same stack and Amplify app.
#>
param(
  [string]$AlertEmail = "",
  [string]$Region = "ap-south-1",
  [string]$Stack = "paala",
  [string]$AmplifyAppName = "paala",
  [switch]$SkipScan,  # update code/dashboard without sending alert emails
  [switch]$WhatsApp   # send WhatsApp through the Cloud API (needs Meta business verification)
)
$ErrorActionPreference = "Stop"
$env:AWS_CLI_FILE_ENCODING = "UTF-8"   # seed data contains Hindi names
$env:PYTHONUTF8 = "1"
$Root = $PSScriptRoot
$Work = Join-Path $env:TEMP "paala-deploy"
New-Item -ItemType Directory -Force $Work | Out-Null

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Invoke-Aws { $out = & aws.exe @args --region $Region --output json; if ($LASTEXITCODE -ne 0) { throw "aws $($args -join ' ') failed" }; if ($out) { $out | Out-String | ConvertFrom-Json } }

Step "Checking AWS sign-in"
$who = Invoke-Aws sts get-caller-identity
Write-Host "Account $($who.Account)"
cmd /c "aws lambda list-functions --max-items 1 --region $Region >nul 2>&1"
if ($LASTEXITCODE -ne 0) { throw "AWS services are not enabled on this account yet (activation pending). Try again once it is active." }

Step "Finding the Amplify app (its URL goes into the alert messages)"
$app = (Invoke-Aws amplify list-apps).apps | Where-Object { $_.name -eq $AmplifyAppName } | Select-Object -First 1
if (-not $app) { $app = (Invoke-Aws amplify create-app --name $AmplifyAppName --platform WEB).app }
$Site = "https://main.$($app.defaultDomain)"
Write-Host "Site: $Site"

Step "Building and deploying the SAM stack '$Stack'"
Push-Location (Join-Path $Root "backend")
try {
  sam build
  if ($LASTEXITCODE -ne 0) { throw "sam build failed" }
  $samArgs = @("deploy", "--stack-name", $Stack, "--resolve-s3", "--capabilities", "CAPABILITY_IAM",
    "--region", $Region, "--no-confirm-changeset", "--no-fail-on-empty-changeset")
  $overrides = @("SiteUrl=$Site")
  if ($AlertEmail) { $overrides += "AlertEmail=$AlertEmail" }
  # WhatsApp Cloud API: setup-whatsapp.ps1 stores the phone number ID in SSM; -WhatsApp turns it on
  # Without -WhatsApp the dashboard opens WhatsApp with the alert ready to send (wa.me link).
  $waId = $null
  if ($WhatsApp) { $waId = (& cmd /c "aws ssm get-parameter --name /paala/whatsapp/phone_number_id --region $Region --query Parameter.Value --output text 2>nul") }
  if ($WhatsApp -and $LASTEXITCODE -eq 0 -and $waId) { $overrides += "WhatsAppPhoneNumberId=$($waId.Trim())"; Write-Host "WhatsApp: on (phone number ID $($waId.Trim()))" }
  else { $overrides += "WhatsAppPhoneNumberId=off"; Write-Host "WhatsApp: click-to-send links (add -WhatsApp for the Cloud API)" }
  $samArgs += @("--parameter-overrides") + $overrides
  sam @samArgs
  if ($LASTEXITCODE -ne 0) { throw "sam deploy failed" }
} finally { Pop-Location }

$outputs = @{}
(Invoke-Aws cloudformation describe-stacks --stack-name $Stack).Stacks[0].Outputs | ForEach-Object { $outputs[$_.OutputKey] = $_.OutputValue }
$Api = $outputs["ApiUrl"]
Write-Host "API: $Api"

Step "Loading demo farmers into DynamoDB"
$seedDir = Join-Path $Work "seed"
python (Join-Path $Root "backend\scripts\ddb_seed_request.py") $outputs["FieldsTableName"] $seedDir
Get-ChildItem $seedDir -Filter *.json | ForEach-Object {
  Invoke-Aws dynamodb update-item --cli-input-json "file://$($_.FullName)" | Out-Null
}

Step "Publishing the dashboard to AWS Amplify"
$site = Join-Path $Work "site"
if (Test-Path $site) { Remove-Item -Recurse -Force $site }
Copy-Item -Recurse (Join-Path $Root "frontend") $site
Set-Content -Encoding utf8 (Join-Path $site "config.js") @"
window.PAALA_API = "$Api";
window.PAALA_AWS_TRANSCRIBE = true;
window.PAALA_COGNITO = { region: "$Region", clientId: "$($outputs["OfficerPoolClientId"])" };
"@
python (Join-Path $Root "backend\scripts\fingerprint.py") $site
if ($LASTEXITCODE -ne 0) { throw "fingerprinting the dashboard files failed" }
# Pages change with every deploy and are shared as links with ?night=demo&field=…, which the
# CDN would otherwise keep for a long time: let it keep any file for at most a minute.
$headers = Join-Path $site "customHttp.yml"   # read by Amplify from the deployed files
@"
customHeaders:
  - pattern: '**'
    headers:
      - key: Cache-Control
        value: 'public, max-age=0, s-maxage=60, must-revalidate'
"@ | Set-Content -Encoding ascii $headers
Invoke-Aws amplify update-app --app-id $app.appId --custom-headers "file://$headers" | Out-Null
# "/" goes to /index.html (query string kept), which is never served from an old cache entry.
$rules = Join-Path $Work "amplify-rules.json"
'[{"source":"/","target":"/index.html","status":"302"}]' | Set-Content -Encoding ascii $rules
Invoke-Aws amplify update-app --app-id $app.appId --custom-rules "file://$rules" | Out-Null

$zip = Join-Path $Work "site.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path (Join-Path $site "*") -DestinationPath $zip


$branches = (Invoke-Aws amplify list-branches --app-id $app.appId).branches
if (-not ($branches | Where-Object { $_.branchName -eq "main" })) { Invoke-Aws amplify create-branch --app-id $app.appId --branch-name main | Out-Null }
$dep = Invoke-Aws amplify create-deployment --app-id $app.appId --branch-name main
Invoke-WebRequest -Uri $dep.zipUploadUrl -Method Put -InFile $zip -ContentType "application/zip" -UseBasicParsing | Out-Null
Invoke-Aws amplify start-deployment --app-id $app.appId --branch-name main --job-id $dep.jobId | Out-Null
do {
  Start-Sleep -Seconds 5
  $status = (Invoke-Aws amplify get-job --app-id $app.appId --branch-name main --job-id $dep.jobId).job.summary.status
  Write-Host "  Amplify: $status"
} while ($status -in @("PENDING", "PROVISIONING", "RUNNING"))
if ($status -ne "SUCCEED") { throw "Amplify deployment $status" }
$Site = "https://main.$($app.defaultDomain)"

if (-not $SkipScan) {
  Step "Running the frost scan for the replay night (Bedrock + Polly + SNS)"
  $payload = Join-Path $Work "payload.json"
  Set-Content -Encoding ascii $payload '{"night": "demo"}'
  $scanOut = Join-Path $Work "scan-out.json"
  Invoke-Aws lambda invoke --function-name $outputs["NightlyScanFunctionName"] --payload "fileb://$payload" $scanOut | Out-Null
  Write-Host (Get-Content $scanOut -Raw)
}

Step "Smoke-testing the live API"
$scan = Invoke-RestMethod "$Api/scan?night=demo"
$ok = @($scan.results | Where-Object { -not $_.error }).Count
$voiced = @($scan.results | Where-Object { $_.audio_url }).Count
Write-Host "  /scan: $ok of $(@($scan.results).Count) fields checked, $voiced with Polly voice"
$firstVoice = @($scan.results | Where-Object { $_.audio_url })[0]
if ($firstVoice) {
  $audio = Invoke-WebRequest $firstVoice.audio_url -Method Get -UseBasicParsing
  Write-Host "  Polly voice link: HTTP $($audio.StatusCode) $($audio.Headers['Content-Type'])"
}
$ask = Invoke-RestMethod "$Api/ask" -Method Post -ContentType "application/json; charset=utf-8" `
  -Body ([Text.Encoding]::UTF8.GetBytes('{"farmer_id":"f006","night":"demo","question":"Should I irrigate tonight?"}'))
Write-Host "  /ask answered by: $($ask.answer.source)$(if ($ask.answer.audio_url) { ' + Polly voice' })"

Step "Done"
Write-Host "Dashboard : $Site/index.html" -ForegroundColor Green
Write-Host "Frost demo: $Site/index.html?night=demo&field=f003" -ForegroundColor Green
Write-Host "API       : $Api"
Write-Host "Officers sign in to register or edit fields. Add one with: .\create-officer.ps1 -Email you@example.com" -ForegroundColor Yellow
if ($AlertEmail) { Write-Host "Check $AlertEmail for the SNS 'Subscription Confirmation' email and click Confirm, then re-run the scan." -ForegroundColor Yellow }
