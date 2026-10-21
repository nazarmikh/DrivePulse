[CmdletBinding()]
param(
    [ValidateSet('start', 'status', 'stop')][string]$Command = 'start',
    [string]$Config = '',
    [string]$Python = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
if (-not $Config) { $Config = Join-Path $root '.env.local-demo.json' }
if (-not $Python) { $Python = Join-Path $root 'backend/.venv/Scripts/python.exe' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Backend Python is missing. Follow docs/local-demo.md first-run setup, or pass -Python with your prepared Python 3.11/3.12 executable.'
}
& $Python (Join-Path $PSScriptRoot 'local_demo.py') $Command --config $Config
exit $LASTEXITCODE
