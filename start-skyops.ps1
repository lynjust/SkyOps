<#
SkyOps one-click launcher. Builds the dashboard and starts one FastAPI process that serves both the UI and /api routes from a single port.
#>
param(
    [switch]$NoBrowser,
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$ConfigPath = Join-Path $Root "config\config.ini"
$BackendPython = Join-Path $BackendDir "py14env\Scripts\python.exe"
$NpmCmd = "C:\Program Files\nodejs\npm.cmd"
$LogDir = Join-Path $Root "logs"
$BackendLog = Join-Path $LogDir "skyops-backend.log"
$PidFile = Join-Path $LogDir "skyops-backend.pid"

function Require-File {
    param([string]$Path, [string]$Message)
    if (-not (Test-Path -LiteralPath $Path)) { throw $Message }
}

function Stop-OldSkyOpsProcesses {
    try {
        $targets = Get-CimInstance Win32_Process | Where-Object {
            $cmd = $_.CommandLine
            if (-not $cmd) { return $false }
            (($cmd.Contains("D:\skyops\backend\py14env\Scripts\python.exe") -and ($cmd.Contains("-m uvicorn app.main:app") -or $cmd.Contains("-m app.infer"))) -or
             ($cmd.Contains("D:\skyops\frontend\node_modules") -and $cmd.Contains("vite")))
        }
    }
    catch {
        Write-Warning "Cannot inspect old SkyOps processes in this shell. Skipping cleanup and using the first available port."
        return
    }
    foreach ($target in $targets) {
        Write-Host "Stopping old SkyOps process PID $($target.ProcessId)"
        Stop-Process -Id $target.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

function Get-AvailablePort {
    param([int]$PreferredPort)
    for ($candidate = $PreferredPort; $candidate -lt ($PreferredPort + 20); $candidate++) {
        $listeners = Get-NetTCPConnection -LocalPort $candidate -State Listen -ErrorAction SilentlyContinue
        if (-not $listeners) { return $candidate }
    }
    throw "No free port found from $PreferredPort to $($PreferredPort + 19)."
}

function Test-DashboardHtml {
    param([int]$Port)
    $healthUrl = "http://127.0.0.1:$Port/health"
    $url = "http://127.0.0.1:$Port/"
    $deadline = (Get-Date).AddSeconds(20)
    $lastStatus = "no response"
    $lastSnippet = ""

    Write-Host "[3/4] Waiting for backend health: $healthUrl"
    do {
        try {
            $health = Invoke-WebRequest -Uri $healthUrl -UseBasicParsing -TimeoutSec 2
            if ($health.StatusCode -ne 200) {
                $lastStatus = "health status $($health.StatusCode)"
                Start-Sleep -Milliseconds 500
                continue
            }

            Write-Host "[4/4] Verifying dashboard HTML: $url"
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
            $lastStatus = "dashboard status $($response.StatusCode)"
            $lastSnippet = ($response.Content | Out-String).Trim()
            if ($lastSnippet.Length -gt 200) { $lastSnippet = $lastSnippet.Substring(0, 200) }
            if ($response.StatusCode -eq 200 -and $response.Content -match '<div id="root"') {
                Write-Host "Dashboard HTML verified."
                return
            }
        }
        catch {
            $lastStatus = $_.Exception.Message
            Start-Sleep -Milliseconds 500
        }
    } while ((Get-Date) -lt $deadline)

    if (Test-Path -LiteralPath $BackendLog) {
        Write-Host ""
        Write-Host "Backend log tail:"
        Get-Content -LiteralPath $BackendLog -Tail 80
    }
    throw "SkyOps backend started, but dashboard verification failed at $url. Last status: $lastStatus. Last response: $lastSnippet"
}

Require-File $BackendPython "Backend Python environment not found: $BackendPython"
Require-File $NpmCmd "npm not found: $NpmCmd. Install Node.js and ensure npm is available."
Require-File $ConfigPath "Config file not found: $ConfigPath"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
if (Test-Path -LiteralPath $BackendLog) {
    try {
        Remove-Item -LiteralPath $BackendLog -Force
    }
    catch {
        Write-Warning "Existing backend log is locked by another process; continuing with a new timestamped log file."
        $timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
        $BackendLog = Join-Path $LogDir "skyops-backend-$timestamp.log"
    }
}

$Ini = @{}
$CurrentSection = ""
foreach ($Line in Get-Content -LiteralPath $ConfigPath -Encoding UTF8) {
    $Trimmed = $Line.Trim()
    if (-not $Trimmed -or $Trimmed.StartsWith("#") -or $Trimmed.StartsWith(";")) { continue }
    if ($Trimmed.StartsWith("[") -and $Trimmed.EndsWith("]")) {
        $CurrentSection = $Trimmed.Trim("[", "]")
        if (-not $Ini.ContainsKey($CurrentSection)) { $Ini[$CurrentSection] = @{} }
        continue
    }
    $Pair = $Trimmed.Split("=", 2)
    if ($Pair.Count -eq 2 -and $CurrentSection) { $Ini[$CurrentSection][$Pair[0].Trim()] = $Pair[1].Trim() }
}

# Some shells expose both Path and PATH. Start-Process treats them as duplicate keys,
# so keep the Windows-standard Path entry before launching uvicorn.
if ((Test-Path Env:Path) -and (Test-Path Env:PATH)) {
    Remove-Item Env:PATH -ErrorAction SilentlyContinue
}
$env:SKYOPS_CONFIG = $ConfigPath
if ($Ini.ContainsKey("llm") -and $Ini["llm"].ContainsKey("api_key") -and $Ini["llm"]["api_key"]) {
    $env:LLM_PROVIDER = [string]$Ini["llm"]["provider"]
    $env:LLM_API_KEY = [string]$Ini["llm"]["api_key"]
    $env:LLM_BASE_URL = [string]$Ini["llm"]["base_url"]
    $env:LLM_MODEL = [string]$Ini["llm"]["model_id"]
    $env:OPENAI_API_KEY = [string]$Ini["llm"]["api_key"]
}
else {
    Write-Warning "config\config.ini has an empty api_key. SkyOps can still run with deterministic fallback responses."
}

$env:Path = "C:\Program Files\nodejs;" + $env:Path

Stop-OldSkyOpsProcesses
$ActualPort = Get-AvailablePort -PreferredPort $Port
if ($ActualPort -ne $Port) {
    Write-Warning "Port $Port is already in use. SkyOps will start on http://127.0.0.1:$ActualPort instead."
}

Write-Host "[1/4] Building SkyOps dashboard assets"
& $NpmCmd run build --prefix $FrontendDir

Write-Host "[2/4] Starting SkyOps backend on http://127.0.0.1:$ActualPort"
$SkyOpsProcess = Start-Process `
    -FilePath $BackendPython `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", [string]$ActualPort) `
    -WorkingDirectory $BackendDir `
    -RedirectStandardOutput $BackendLog `
    -RedirectStandardError (Join-Path $LogDir "skyops-backend.err.log") `
    -PassThru `
    -WindowStyle Hidden

Set-Content -LiteralPath $PidFile -Value $SkyOpsProcess.Id -Encoding ASCII
Test-DashboardHtml -Port $ActualPort

Write-Host ""
Write-Host "SkyOps is ready."
Write-Host "PID: $($SkyOpsProcess.Id)"
Write-Host "URL: http://127.0.0.1:$ActualPort"
Write-Host "Log: $BackendLog"
Write-Host "PID file: $PidFile"
Write-Host ""
Write-Host "To stop SkyOps later, run one of these commands:"
Write-Host "  Stop-Process -Id $($SkyOpsProcess.Id)"
Write-Host "  Stop-Process -Id (Get-Content -LiteralPath `"$PidFile`")"

if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$ActualPort" }
