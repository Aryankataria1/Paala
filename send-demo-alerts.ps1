<#
  Paala: send fresh frost alerts for the demo night (11-12 Jan 2026).

  Runs the deployed nightly Lambda once, exactly as the 5 PM EventBridge
  schedule does, so the alert emails arrive with new Polly voice links.
  Use it just before recording the email part of the demo video.

  Usage (from the repo root):
    powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1
    powershell -ExecutionPolicy Bypass -File .\send-demo-alerts.ps1 -Night tonight
#>
param(
  [string]$Night = "demo",
  [string]$Stack = "paala",
  [string]$Region = "ap-south-1"
)
$ErrorActionPreference = "Stop"

$fn = aws cloudformation describe-stacks --stack-name $Stack --region $Region `
  --query "Stacks[0].Outputs[?OutputKey=='NightlyScanFunctionName'].OutputValue" --output text
if ($LASTEXITCODE -ne 0 -or -not $fn) { throw "Could not find the '$Stack' stack. Run deploy.ps1 first." }

$work = Join-Path $env:TEMP "paala-deploy"
New-Item -ItemType Directory -Force $work | Out-Null
$payload = Join-Path $work "payload.json"
$out = Join-Path $work "out.json"
Set-Content -Encoding ascii $payload "{`"night`":`"$Night`"}"

Write-Host "Running $fn for night '$Night'..."
aws lambda invoke --function-name $fn --payload "fileb://$payload" --region $Region `
  --cli-read-timeout 600 $out --query StatusCode --output text | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Lambda invoke failed" }
$r = Get-Content $out -Raw | ConvertFrom-Json
Write-Host "Night $($r.night): $($r.scanned) fields checked, $($r.alerts_sent) alerts sent, $($r.errors) errors."
Write-Host "Check your inbox for 'Paala: ... frost alert' emails (each links to the farmer's page, which plays the Polly voice)."
