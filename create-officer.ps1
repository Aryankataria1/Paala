<#
  Paala: create an FPO / KVK officer account (Amazon Cognito) for the dashboard.

    .\create-officer.ps1 -Email officer@example.com

  Officers sign in to register, edit or remove fields, change contacts and send alerts.
  Everyone else can still view the bulletin and the farmers' pages.
  The password is typed here (hidden) and never stored in a file or shown on screen.
#>
param(
  [Parameter(Mandatory = $true)][string]$Email,
  [string]$Stack = "paala",
  [string]$Region = "ap-south-1"
)
$ErrorActionPreference = "Stop"

$pool = aws cloudformation describe-stacks --stack-name $Stack --region $Region `
  --query "Stacks[0].Outputs[?OutputKey=='OfficerPoolId'].OutputValue" --output text
if ($LASTEXITCODE -ne 0 -or -not $pool -or $pool -eq "None") { throw "No officer pool found. Run deploy.ps1 first." }

$secure = Read-Host "Password for $Email (at least 10 characters, with a number)" -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

# The password goes to the AWS CLI in a temporary file, not on the command line.
$tmp = New-TemporaryFile
try {
  aws cognito-idp admin-create-user --user-pool-id $pool --region $Region --username $Email `
    --user-attributes Name=email,Value=$Email Name=email_verified,Value=true --message-action SUPPRESS | Out-Null
  if ($LASTEXITCODE -ne 0) { Write-Host "(account may already exist; setting its password)" }
  @{ UserPoolId = $pool; Username = $Email; Password = $password; Permanent = $true } |
    ConvertTo-Json | Set-Content -Encoding ascii $tmp
  aws cognito-idp admin-set-user-password --region $Region --cli-input-json "file://$tmp"
  if ($LASTEXITCODE -ne 0) { throw "Could not set the password (it needs 10+ characters and a number)." }
} finally {
  Remove-Item -Force $tmp
  $password = $null
}
Write-Host "Officer $Email can now sign in on the dashboard (Officer sign-in, top left)." -ForegroundColor Green
