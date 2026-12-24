[CmdletBinding(DefaultParameterSetName='OpenAI')]
param(
    [Parameter(ParameterSetName='OpenAI')][switch]$ConfigureOpenAI,
    [Parameter(ParameterSetName='Groq')][switch]$ConfigureGroq
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskConfigure = $ConfigureOpenAI -or $ConfigureGroq
if ($taskConfigure) {
    $taskProvider = if ($ConfigureGroq) { 'Groq' } else { 'OpenAI' }
    $taskKeyName = if ($ConfigureGroq) { 'GROQ_API_KEY' } else { 'OPENAI_API_KEY' }
    $taskSecret = Read-Host "Paste the $taskProvider API key (input is hidden)" -AsSecureString
    try {
        $taskKey = [Net.NetworkCredential]::new('', $taskSecret).Password.Trim()
    } finally {
        $taskSecret.Dispose()
    }
    if ([string]::IsNullOrWhiteSpace($taskKey) -or $taskKey -match '\s') {
        throw "Enter a single $taskProvider API key at the prompt. BIO-GEN was not restarted."
    }
    Set-Item -LiteralPath "Env:$taskKeyName" -Value $taskKey
    $taskKey = $null
    $env:BIOGEN_LLM_PROVIDER = $taskProvider.ToLowerInvariant()
}
$taskProvider = switch (([string]$env:BIOGEN_LLM_PROVIDER).Trim()) {
    'groq' { 'Groq' }
    'openai' { 'OpenAI' }
    '' {
        if ([string]::IsNullOrWhiteSpace($env:OPENAI_API_KEY) -and
            ![string]::IsNullOrWhiteSpace($env:GROQ_API_KEY)) { 'Groq' } else { 'OpenAI' }
    }
    default { throw 'Set BIOGEN_LLM_PROVIDER to openai or groq.' }
}
$taskKeyName = if ($taskProvider -eq 'Groq') { 'GROQ_API_KEY' } else { 'OPENAI_API_KEY' }
$taskNeedsProvider = -not [string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($taskKeyName))
$pythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& (Join-Path $PSScriptRoot 'setup.ps1')
$taskUrl = 'http://127.0.0.1:8765'
$taskExisting = $null
try {
    $taskExisting = Invoke-RestMethod ($taskUrl + '/api/status') -TimeoutSec 2
} catch { }
if ($taskExisting.application -eq 'BIO-GEN') {
    $taskExistingProvider = if ($taskExisting.llm_review.provider) { $taskExisting.llm_review.provider } else { 'OpenAI' }
    if (!$taskConfigure -and (!$taskNeedsProvider -or
        ($taskExisting.llm_review.enabled -and $taskExistingProvider -eq $taskProvider))) {
        Start-Process $taskUrl
        Write-Host 'Opened the running BIO-GEN application.'
        exit 0
    }
    $taskPidFile = Join-Path $PSScriptRoot 'server.pid'
    if (!(Test-Path -LiteralPath $taskPidFile)) {
        throw 'The running server has no PID file in this checkout. Stop that BIO-GEN instance first.'
    }
    $taskSavedPid = [int](Get-Content -LiteralPath $taskPidFile)
    $taskListener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
    $taskWorker = if ($taskListener) {
        Get-CimInstance Win32_Process -Filter "ProcessId=$($taskListener.OwningProcess)"
    }
    if (!$taskWorker -or $taskWorker.CommandLine -notlike '*uvicorn biogen.app:app*' -or
        ($taskWorker.ProcessId -ne $taskSavedPid -and $taskWorker.ParentProcessId -ne $taskSavedPid)) {
        throw 'The running server could not be matched to this checkout. Stop that BIO-GEN instance first.'
    }
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'stop.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Could not stop the previous BIO-GEN server.' }
    $taskWorkerProcess = Get-Process -Id $taskWorker.ProcessId -ErrorAction SilentlyContinue
    if ($taskWorkerProcess -and !$taskWorkerProcess.WaitForExit(5000)) {
        throw 'The previous BIO-GEN server is still running.'
    }
}
$env:MPLCONFIGDIR = Join-Path $PSScriptRoot 'data\matplotlib-cache'
$taskServer = Start-Process -FilePath $pythonPath -ArgumentList @('-m','uvicorn','biogen.app:app','--host','127.0.0.1','--port','8765') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'server.stdout.log') -RedirectStandardError (Join-Path $PSScriptRoot 'server.stderr.log') -PassThru
$taskServer.Id | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'server.pid')
for ($taskAttempt = 0; $taskAttempt -lt 60; $taskAttempt++) {
    $taskReady = $null
    try {
        $taskReady = Invoke-RestMethod ($taskUrl + '/api/status') -TimeoutSec 5
    } catch { }
    if ($taskReady.application -eq 'BIO-GEN') {
        if ($taskNeedsProvider -and (!$taskReady.llm_review.enabled -or $taskReady.llm_review.provider -ne $taskProvider)) {
            throw "BIO-GEN started, but it did not enable $taskProvider."
        }
        Start-Process $taskUrl
        if ($taskNeedsProvider) { Write-Host "$taskProvider is enabled for this BIO-GEN session." }
        Write-Host 'BIO-GEN is running. Use Stop BIO-GEN.cmd when finished.'
        exit 0
    }
    if ($taskServer.HasExited) { break }
    Start-Sleep -Milliseconds 500
}
throw 'BIO-GEN did not start. See server.stderr.log in this folder.'
