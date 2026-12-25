# cd "$HOME\Documents\Script\Local_AI_Agent"
# Unblock-File .\start.ps1
# .\start.ps1 -Rvc              # Hu Tao voice, pitch +8
# .\start.ps1 -Rvc -Pitch 4     # try a different pitch
# .\start.ps1                   # plain Piper, no voice server

param([switch]$Tests, [switch]$Cli, [switch]$Rvc, [int]$Pitch = 8)

$backend = Join-Path $PSScriptRoot "backend"
$client  = Join-Path $PSScriptRoot "client"
$python  = Join-Path $backend ".venv\Scripts\python.exe"

# --- Node/npm check: reload PATH, then try the default install folder ---
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path","User") + ";" + $env:Path
}
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and (Test-Path "$env:ProgramFiles\nodejs\npm.cmd")) {
    $env:Path += ";$env:ProgramFiles\nodejs"
}
# fnm only adds Node to PATH after "fnm env" has run in the window
if (-not (Get-Command node -ErrorAction SilentlyContinue) -and (Get-Command fnm -ErrorAction SilentlyContinue)) {
    fnm env --shell powershell | Out-String | Invoke-Expression
    fnm use default
}
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw "Node.js/npm not found. Install with: winget install OpenJS.NodeJS.LTS  then open a new PowerShell."
}
if ([int]((node -v).TrimStart("v").Split(".")[0]) -lt 22) {
    throw "Node 22 or newer is required (found $(node -v))."
}
if (-not (Test-Path (Join-Path $client "node_modules"))) {
    Push-Location $client
    try { npm.cmd install; if ($LASTEXITCODE -ne 0) { throw "npm install failed." } }
    finally { Pop-Location }
}

if (-not (Test-Path $python)) { throw "Missing backend\.venv. Create it and install requirements first." }
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
    throw "Port 8000 is already in use. Close the old backend first."
}

# --- Optional: .\start.ps1 -Tests also starts Docker Desktop for run_tests ---
if ($Tests) {
    docker info *> $null
    if ($LASTEXITCODE -ne 0) {
        $exe = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
        if (Test-Path $exe) { Start-Process $exe }
        Write-Host "Waiting for Docker..."
        foreach ($i in 1..60) {
            Start-Sleep -Seconds 2
            docker info *> $null
            if ($LASTEXITCODE -eq 0) { break }
        }
        if ($LASTEXITCODE -ne 0) { Write-Warning "Docker is not ready; tests will fail until it is." }
    }
}

# --- Optional voice conversion: .\start.ps1 -Rvc [-Pitch 4] ---
Remove-Item Env:RVC_URL -ErrorAction SilentlyContinue
if ($Rvc) {
    $rvcDir = Join-Path (Split-Path $PSScriptRoot) "rvc"
    $rvcPython = Join-Path $rvcDir "venv\Scripts\python.exe"
    try {
        if (-not (Get-NetTCPConnection -LocalPort 5050 -State Listen -ErrorAction SilentlyContinue)) {
            Start-Process $rvcPython -ArgumentList "start_rvc.py" -WorkingDirectory $rvcDir -WindowStyle Minimized
        }
        Write-Host "Waiting for the voice server..."
        foreach ($i in 1..90) {
            if (Get-NetTCPConnection -LocalPort 5050 -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Seconds 1
        }
        Invoke-RestMethod -Method Post http://127.0.0.1:5050/models/hutao | Out-Null
        Invoke-RestMethod -Method Post http://127.0.0.1:5050/params -ContentType "application/json" `
            -Body (@{ params = @{ f0up_key = $Pitch } } | ConvertTo-Json) | Out-Null
        $env:RVC_URL = "http://127.0.0.1:5050"
        Write-Host "Voice conversion on (pitch $Pitch)."
    } catch {
        Write-Warning "Voice server not ready, using Piper only: $_"
    }
}

# Child processes inherit these, so no copying the token
$env:LLM_URL = "http://127.0.0.1:11434/v1"
if (-not $env:AGENT_TOKEN) { $env:AGENT_TOKEN = [guid]::NewGuid().ToString("N") }

$server = Start-Process -FilePath $python -WorkingDirectory $backend -PassThru `
    -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000"

try {
    $ready = $false
    foreach ($i in 1..60) {
        if ($server.HasExited) { break }
        if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) {
            $ready = $true
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) {
        throw "Backend did not start. Run it by hand in the backend folder to see the error."
    }
    if ($Cli) {
        Push-Location $client
        try { npm.cmd start } finally { Pop-Location }
    } else {
        $web = Join-Path $PSScriptRoot "web"
        Push-Location $web
        try {
            if (-not (Test-Path "node_modules")) { npm.cmd install; if ($LASTEXITCODE -ne 0) { throw "npm install failed." } }
            if (-not (Test-Path "public\models\Mao\Mao.model3.json")) { npm.cmd run assets }
        } finally { Pop-Location }
        $vite = Start-Process npm.cmd -ArgumentList "run dev" -WorkingDirectory $web -NoNewWindow -PassThru
        foreach ($i in 1..60) {
            if (Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Milliseconds 500
        }
        Start-Process "http://127.0.0.1:5173/#token=$($env:AGENT_TOKEN)"
        Wait-Process -Id $vite.Id
    }
}
finally {
    if (-not $server.HasExited) { Stop-Process -Id $server.Id }
}