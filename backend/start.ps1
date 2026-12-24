.venv\Scripts\Activate.ps1
$env:LLM_URL = "http://127.0.0.1:11434/v1"
if (-not $env:AGENT_TOKEN) { $env:AGENT_TOKEN = [guid]::NewGuid().ToString("N") }
Write-Host "Token: $env:AGENT_TOKEN"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
