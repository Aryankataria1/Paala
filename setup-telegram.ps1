<#
.SYNOPSIS
  One-time setup: connect Paala to a Telegram bot, so frost alerts reach farmers as
  Hindi voice notes and they can ask questions by text, voice or buttons.

  1. In Telegram, open @BotFather, send /newbot, pick a name (e.g. Paala Frost Alerts)
     and a username ending in "bot". BotFather replies with a token.
  2. From the paala folder run (it asks for the token, typed hidden):
       powershell -ExecutionPolicy Bypass -File .\setup-telegram.ps1
  The token is stored encrypted in AWS Systems Manager, never in the repo.
#>
param([string]$Region = "ap-south-1")
$ErrorActionPreference = "Stop"
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')

function Set-Param([string]$name, [string]$value, [string]$type) {
  $f = Join-Path $env:TEMP "paala-ssm-$([guid]::NewGuid()).json"
  $json = @{ Name = "/paala/telegram/$name"; Value = $value; Type = $type; Overwrite = $true } | ConvertTo-Json
  [IO.File]::WriteAllText($f, $json, (New-Object Text.UTF8Encoding($false)))
  try { & aws.exe ssm put-parameter --cli-input-json "file://$f" --region $Region --output text | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "could not save /paala/telegram/$name" } }
  finally { Remove-Item $f -Force -ErrorAction SilentlyContinue }
}

Write-Host "`nPaala x Telegram setup`n" -ForegroundColor Cyan
$s = Read-Host "Bot token from @BotFather (input hidden)" -AsSecureString
$token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)).Trim()
if ($token -notmatch '^\d+:[\w-]{30,}$') { throw "That doesn't look like a bot token (it looks like 123456789:AA...)." }
$tg = "https://api.telegram.org/bot$token"

Write-Host "`n==> Checking the token with Telegram" -ForegroundColor Cyan
try { $me = (Invoke-RestMethod "$tg/getMe").result } catch { throw "Telegram rejected the token." }
Write-Host "  Bot: $($me.first_name) (@$($me.username))"

Write-Host "`n==> Saving the token in AWS Systems Manager (encrypted)" -ForegroundColor Cyan
$secret = [guid]::NewGuid().ToString("N")
Set-Param "token" $token "SecureString"
Set-Param "secret" $secret "SecureString"
Set-Param "username" $me.username "String"
Write-Host "  done"

Write-Host "`n==> Pointing the bot at Paala on AWS" -ForegroundColor Cyan
$api = (& aws.exe cloudformation describe-stacks --stack-name paala --region $Region --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text).Trim()
$hook = @{ url = "$api/telegram"; secret_token = $secret; allowed_updates = @("message", "callback_query"); drop_pending_updates = $true } | ConvertTo-Json
$r = Invoke-RestMethod "$tg/setWebhook" -Method Post -ContentType "application/json" -Body $hook
if (-not $r.ok) { throw "setWebhook failed: $($r.description)" }
$cmds = @{ commands = @(
  @{ command = "status"; description = "Tonight's frost check for my field" },
  @{ command = "demo"; description = "Replay last winter's frost night (11 Jan)" }) } | ConvertTo-Json -Depth 4
Invoke-RestMethod "$tg/setMyCommands" -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($cmds)) | Out-Null
Write-Host "  Webhook: $api/telegram"

Write-Host "`nDone. Paala picks up the bot within 5 minutes (no redeploy needed)." -ForegroundColor Green
Write-Host "Try it: open https://t.me/$($me.username)?start=f006 on your phone and tap Start." -ForegroundColor Green
$token = $null
