param([string]$Python = '', [switch]$Verify, [switch]$RunTests)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
if (-not $env:UV_HTTP_TIMEOUT) { $env:UV_HTTP_TIMEOUT = '180' }
$venv = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$cache = Join-Path $PSScriptRoot 'data\downloads'
New-Item -ItemType Directory -Force -Path $cache | Out-Null
$guard = [IO.File]::Open((Join-Path $cache 'setup.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
try {
    if (-not (Test-Path -LiteralPath $venv)) {
        if ($Python) {
            & $Python -m venv .venv
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            & py -3.12 -m venv .venv
        } elseif (Get-Command uv -ErrorAction SilentlyContinue) {
            & uv venv --seed --python 3.12 .venv
        } else {
            & python -m venv .venv
        }
        if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 x64 or uv, then run setup again.' }
    }
    & $venv -c "import sys; sys.exit(0 if sys.version_info[:2]==(3,12) and sys.maxsize>2**32 else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'This lock needs Python 3.12 x64. Move the old .venv aside and rerun setup.' }
    $uv = Join-Path $PSScriptRoot '.venv\Scripts\uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) {
        & $venv -m pip install --disable-pip-version-check uv==0.14.0
        if ($LASTEXITCODE -ne 0) { throw 'Installing uv in the local environment failed.' }
    }
    & $uv pip install --python $venv -r requirements-lock.txt -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Close running BIO-GEN processes and retry.' }
    & $uv pip check --python $venv
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency verification failed.' }
    $options = @()
    if ($Verify) { $options += '--verify' }
    & $venv -u scripts/restore_assets.py @options
    if ($LASTEXITCODE -ne 0) { throw 'Asset setup failed. Rerun setup to resume.' }
    if ($RunTests) {
        & $venv -m pytest -q
        if ($LASTEXITCODE -ne 0) { throw 'BIO-GEN verification failed.' }
    }
    Write-Host 'Setup complete.'
} finally {
    $guard.Dispose()
}
