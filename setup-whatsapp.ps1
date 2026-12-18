<#
.SYNOPSIS
  One-time setup: connect Paala to the WhatsApp Cloud API (Meta) so frost alerts
  reach farmers on WhatsApp automatically, as Hindi voice notes.

  Run it yourself in PowerShell from the paala folder (it asks for your Meta keys;
  they go straight into AWS Systems Manager Parameter Store, encrypted, and are
  never written to the repo):
    powershell -ExecutionPolicy Bypass -File .\setup-whatsapp.ps1

  See docs/WHATSAPP_SETUP.md for where to find each value in the Meta dashboard.
#>
param([string]$Region = "ap-south-1")
$ErrorActionPreference = "Stop"
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"; $env:AWS_CLI_FILE_ENCODING = "UTF-8"
$Root = $PSScriptRoot

function Read-Secret([string]$prompt) {
  $s = Read-Host $prompt -AsSecureString
  [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}
function Set-Param([string]$name, [string]$value, [string]$type) {
  # value goes through a temp file, not the command line
  $f = Join-Path $env:TEMP "paala-ssm-$([guid]::NewGuid()).json"
  $json = @{ Name = "/paala/whatsapp/$name"; Value = $value; Type = $type; Overwrite = $true } | ConvertTo-Json
  # UTF-8 without a BOM: Windows PowerShell's "-Encoding utf8" adds one, and the AWS CLI rejects it
  [IO.File]::WriteAllText($f, $json, (New-Object Text.UTF8Encoding($false)))
  try { & aws.exe ssm put-parameter --cli-input-json "file://$f" --region $Region --output text | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "could not save /paala/whatsapp/$name" } }
  finally { Remove-Item $f -Force -ErrorAction SilentlyContinue }
}

Write-Host "`nPaala x WhatsApp setup (values from developers.facebook.com > your app > WhatsApp > API Setup)`n" -ForegroundColor Cyan
$phoneId = (Read-Host "Phone number ID").Trim()
$wabaId  = (Read-Host "WhatsApp Business Account ID").Trim()
$token   = (Read-Secret "Access token (input hidden)").Trim()
$secret  = (Read-Secret "App secret, from App settings > Basic (input hidden; Enter to skip)").Trim()
if (-not $phoneId -or -not $wabaId -or -not $token) { throw "Phone number ID, WABA ID and token are required." }

Write-Host "`n==> Checking the token with Meta" -ForegroundColor Cyan
try {
  $me = Invoke-RestMethod "https://graph.facebook.com/v22.0/$phoneId`?fields=display_phone_number,verified_name" -Headers @{ Authorization = "Bearer $token" }
  Write-Host "  Sending from $($me.display_phone_number) ($($me.verified_name))"
} catch { throw "Meta rejected the token or phone number ID: $($_.Exception.Message)" }

Write-Host "`n==> Saving keys in AWS Systems Manager (encrypted)" -ForegroundColor Cyan
$verify = "paala-" + ([guid]::NewGuid().ToString("N").Substring(0, 16))
Set-Param "token" $token "SecureString"
if ($secret) { Set-Param "app_secret" $secret "SecureString" }
Set-Param "verify_token" $verify "String"
Set-Param "phone_number_id" $phoneId "String"
Set-Param "waba_id" $wabaId "String"
Write-Host "  done"

Write-Host "`n==> Creating the Hindi alert template (Meta reviews it, usually within minutes)" -ForegroundColor Cyan
$env:WA_TOKEN = $token; $env:WA_WABA_ID = $wabaId
try { python (Join-Path $Root "backend\scripts\wa_template.py") } finally { Remove-Item Env:WA_TOKEN, Env:WA_WABA_ID -ErrorAction SilentlyContinue }

Write-Host "`n==> Redeploying Paala with WhatsApp switched on" -ForegroundColor Cyan
& (Join-Path $Root "deploy.ps1") -SkipScan -WhatsApp -Region $Region

$hook = (& aws.exe cloudformation describe-stacks --stack-name paala --region $Region --query "Stacks[0].Outputs[?OutputKey=='WhatsAppWebhookUrl'].OutputValue" --output text).Trim()
Write-Host "`n==> Last step, in the Meta dashboard (WhatsApp > Configuration > Webhook > Edit):" -ForegroundColor Yellow
Write-Host "  Callback URL : $hook"
Write-Host "  Verify token : $verify"
Write-Host "  Then click 'Manage' and subscribe to the 'messages' field."
Write-Host "`nTest: send 'hi' (or namaste) from a recipient phone to the Paala WhatsApp number. It replies with a voice note." -ForegroundColor Green
