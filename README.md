# Batch 1: guarded tool-calling agent

Assumes an 8 GB GPU, 32 GB system RAM and an NVMe SSD.

## 1. Model server (llama.cpp b12969 or newer, CUDA build)
    llama-server -hf ggml-org/Qwen4-35B-A3B-GGUF:Q4_K_M --jinja -c 16384 -ngl 99 -ot "\.ffn_.*_exps\.=CPU" --cache-type-k q8_0 --cache-type-v q8_0 --host 127.0.0.1 --port 8080
The download is large (tens of GB). Watch RAM and VRAM on first load.

## 2. Backend (PowerShell)
    cd backend
    python -m venv .venv; .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    $env:AGENT_TOKEN = python -c "import secrets; print(secrets.token_hex(24))"
    echo $env:AGENT_TOKEN
    python -m pytest
    uvicorn app.main:app --host 127.0.0.1 --port 8000

## 3. Client (second terminal, Node 22+)
    cd client
    npm install (first run)
    $env:AGENT_TOKEN = "<same token>"
    npm start

The workspace defaults to backend/workspace. Keep the agent's own source and audit log outside it.


start :
.venv\Scripts\Activate.ps1

## 4. replace your model 
    (Get-Content app\agent.py) -replace 'model_id="qwen4"', 'model_id="qwen-agent"' | Set-Content app\agent.py
    Select-String model_id app\agent.py     # should show qwen-agent
    .\start.ps1