# Saves your Anthropic API key in backend/.env as KNOWRIX_ANTHROPIC_API_KEY, without showing it.
# The key is typed (or pasted) at a hidden prompt; only its length is printed. backend/.env is
# ignored by Git, so the key is never committed. Run with PowerShell 7:
#     pwsh -NoProfile -File backend\scripts\set_anthropic_key.ps1

$envFile = (Resolve-Path (Join-Path $PSScriptRoot '..\.env')).Path
$secure = Read-Host 'Paste your Anthropic API key and press Enter (it will not be shown)' -AsSecureString
$key = [System.Net.NetworkCredential]::new('', $secure).Password.Trim()

if (-not $key.StartsWith('sk-ant-')) {
    Write-Host 'That does not look like an Anthropic API key (it should start with sk-ant-). Nothing was changed.'
    exit 1
}

# Replace an earlier key line if there is one; keep every other line as it is.
$lines = @(Get-Content -Path $envFile | Where-Object { $_ -notmatch '^KNOWRIX_ANTHROPIC_API_KEY=' })
$lines += "KNOWRIX_ANTHROPIC_API_KEY=$key"
Set-Content -Path $envFile -Value $lines -Encoding utf8NoBOM
Write-Host "Saved to $envFile (key length $($key.Length) characters). You can close this tab."
