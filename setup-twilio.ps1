<#
.SYNOPSIS
  Switch Paala's WhatsApp alerts to Twilio (sandbox or a Twilio WhatsApp sender).

  Run it yourself from the paala folder; it asks for your Twilio Account SID and
  Auth Token (typed hidden) and stores them encrypted in AWS Systems Manager:
    powershell -ExecutionPolicy Bypass -File .\setup-twilio.ps1
  Switch back to Meta later with:  -Provider meta
#>
param([string]$Region = "ap-south-1", [ValidateSet("twilio", "meta")][string]$Provider = "twilio")
$ErrorActionPreference = "Stop"
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')

function Set-Param([string]$name, [string]$value, [string]$type) {
  $f = Join-Path $env:TEMP "paala-ssm-$([guid]::NewGuid()).json"
  $json = @{ Name = "/paala/whatsapp/$name"; Value = $value; Type = $type; Overwrite = $true } | ConvertTo-Json
  [IO.File]::WriteAllText($f, $json, (New-Object Text.UTF8Encoding($false)))
  try { & aws.exe ssm put-parameter --cli-input-json "file://$f" --region $Region --output text | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "could not save /paala/whatsapp/$name" } }
  finally { Remove-Item $f -Force -ErrorAction SilentlyContinue }
}

if ($Provider -eq "meta") { Set-Param "provider" "meta" "String"; Write-Host "WhatsApp provider set to Meta." -ForegroundColor Green; return }

Write-Host "`nPaala x Twilio WhatsApp (values from console.twilio.com > Account Info)`n" -ForegroundColor Cyan
$sid = (Read-Host "Account SID (starts with AC)").Trim()
$s = Read-Host "Auth Token (input hidden)" -AsSecureString
$token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)).Trim()
$from = (Read-Host "WhatsApp sender [Enter = sandbox +14155238886]").Trim()
if (-not $from) { $from = "+14155238886" }
$from = "whatsapp:+" + ($from -replace '[^0-9]', '')
if ($sid -notmatch '^AC[0-9a-fA-F]{32}$' -or -not $token) { throw "Account SID (AC + 32 characters) and Auth Token are required." }

Write-Host "`n==> Checking the keys with Twilio" -ForegroundColor Cyan
$basic = "Basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("$sid`:$token"))
try { $acct = Invoke-RestMethod "https://api.twilio.com/2010-04-01/Accounts/$sid.json" -Headers @{ Authorization = $basic }
      Write-Host "  Account: $($acct.friendly_name) ($($acct.status), $($acct.type))" }
catch { throw "Twilio rejected the Account SID or Auth Token." }

$api = (& aws.exe cloudformation describe-stacks --stack-name paala --region $Region --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text).Trim()
$hook = "$api/whatsapp/twilio"

Write-Host "`n==> Saving keys in AWS Systems Manager (encrypted)" -ForegroundColor Cyan
Set-Param "twilio_sid" $sid "String"
Set-Param "twilio_token" $token "SecureString"
Set-Param "twilio_from" $from "String"
Set-Param "twilio_status_url" $hook "String"
Set-Param "provider" "twilio" "String"
Write-Host "  done (Paala picks this up within 5 minutes; no redeploy needed)"

Write-Host "`n==> Last step, in the Twilio console:" -ForegroundColor Yellow
Write-Host "  Messaging > Try it out > Send a WhatsApp message > Sandbox settings"
Write-Host "  'When a message comes in' : $hook   (method POST)  > Save"
Write-Host "`nThen from your phone send the sandbox's 'join <two-words>' message to +1 415 523 8886," -ForegroundColor Green
Write-Host "wait for Twilio's reply, and send 'hi'. Paala answers with the Hindi alert and a voice note." -ForegroundColor Green
