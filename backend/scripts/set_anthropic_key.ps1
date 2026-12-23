# Saves your Anthropic API key without showing it. The key is typed (or pasted) at a hidden
# prompt; only its length is printed. Both files are ignored by Git, so the key is never
# committed. Run with PowerShell 7, from the repository root:
#     pwsh -NoProfile -File backend\scripts\set_anthropic_key.ps1               # development: backend/.env
#     pwsh -NoProfile -File backend\scripts\set_anthropic_key.ps1 -Production   # production: .env.production
param([switch]$Production)

if ($Production) {
    $envFile = Join-Path $PSScriptRoot '..\..\.env.production'
    $name = 'PROD_ANTHROPIC_API_KEY'
    if (-not (Test-Path $envFile)) {
        Write-Host '.env.production does not exist yet: run "python deploy/make_env.py" first. Nothing was changed.'
        exit 1
    }
} else {
    $envFile = Join-Path $PSScriptRoot '..\.env'
    $name = 'KNOWRIX_ANTHROPIC_API_KEY'
}
$envFile = (Resolve-Path $envFile).Path

$secure = Read-Host 'Paste your Anthropic API key and press Enter (it will not be shown)' -AsSecureString
$key = [System.Net.NetworkCredential]::new('', $secure).Password.Trim()

if (-not $key.StartsWith('sk-ant-')) {
    Write-Host 'That does not look like an Anthropic API key (it should start with sk-ant-). Nothing was changed.'
    exit 1
}

# Replace an earlier key line if there is one; keep every other line as it is.
$lines = @(Get-Content -Path $envFile | Where-Object { $_ -notmatch "^$name=" })
$lines += "$name=$key"
Set-Content -Path $envFile -Value $lines -Encoding utf8NoBOM
Write-Host "Saved as $name in $envFile (key length $($key.Length) characters)."
if ($Production) {
    Write-Host 'Restart the app to use it: docker compose -f docker-compose.prod.yml --env-file .env.production up -d --wait'
}
