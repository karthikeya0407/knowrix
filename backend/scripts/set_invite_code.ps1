# Saves the invite code that sign-up needs (invite-only) into .env.production, without showing
# it. Share the code only with the people you want to invite. Run from the repository root:
#     pwsh -NoProfile -File backend\scripts\set_invite_code.ps1
$envFile = Join-Path $PSScriptRoot '..\..\.env.production'
if (-not (Test-Path $envFile)) {
    Write-Host '.env.production does not exist yet: run "python deploy/make_env.py" first. Nothing was changed.'
    exit 1
}
$envFile = (Resolve-Path $envFile).Path
$secure = Read-Host 'Type the invite code people will need to sign up (it will not be shown)' -AsSecureString
$code = [System.Net.NetworkCredential]::new('', $secure).Password.Trim()
if ($code.Length -lt 8) {
    Write-Host 'Use at least 8 characters, for example three words and a number. Nothing was changed.'
    exit 1
}
$name = 'PROD_REGISTRATION_INVITE_CODE'
$lines = @(Get-Content -Path $envFile | Where-Object { $_ -notmatch "^$name=" })
$lines += "$name=$code"
Set-Content -Path $envFile -Value $lines -Encoding utf8NoBOM
Write-Host "Saved as $name (length $($code.Length) characters). Restart the stack to use it:"
Write-Host '  docker compose -f docker-compose.prod.yml --env-file .env.production up -d --wait'
