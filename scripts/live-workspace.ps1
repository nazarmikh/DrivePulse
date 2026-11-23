[CmdletBinding()]
param(
    [ValidateSet('prepare','check','backend','frontend','budget')][string]$Command = 'check',
    [string]$EnvFile = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
if (-not $EnvFile) { $EnvFile = Join-Path $root 'backend/.env' }
if (-not (Test-Path -LiteralPath $python)) { throw 'Install locked backend dependencies; see docs/live-workspace.md.' }
$env:PYTHONPATH = Join-Path $root 'backend/src'
if ($Command -eq 'frontend') {
    $settings = & $python -m drivepulse.chat.workspace frontend --env-file $EnvFile
    if ($LASTEXITCODE -ne 0) { throw 'Invalid private workspace configuration' }
    $settings = $settings | ConvertFrom-Json
    foreach($name in @('NEXT_PUBLIC_DRIVEPULSE_API_URL','NEXT_PUBLIC_DRIVEPULSE_PROVIDER','NEXT_PUBLIC_DRIVEPULSE_FIXTURES')) {
        [Environment]::SetEnvironmentVariable($name, $settings.$name, 'Process')
    }
    # No key or database settings enter the frontend child process. Restore caller values afterward.
    $savedKey = [Environment]::GetEnvironmentVariable('ANTHROPIC_API_KEY','Process')
    $savedDatabase = [Environment]::GetEnvironmentVariable('DRIVEPULSE_DATABASE_URL','Process')
    Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:DRIVEPULSE_DATABASE_URL -ErrorAction SilentlyContinue
    Push-Location (Join-Path $root 'frontend')
    try { & pnpm dev --hostname 127.0.0.1 --port $settings.PORT }
    finally {
        Pop-Location
        [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY',$savedKey,'Process')
        [Environment]::SetEnvironmentVariable('DRIVEPULSE_DATABASE_URL',$savedDatabase,'Process')
    }
} elseif ($Command -eq 'backend') {
    & $python -m drivepulse.chat.workspace serve --live --env-file $EnvFile
} else {
    & $python -m drivepulse.chat.workspace $Command --env-file $EnvFile
}
exit $LASTEXITCODE
