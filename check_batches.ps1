# Run from Local_AI_Agent: powershell -ExecutionPolicy Bypass -File .\check_batches.ps1
$checks = @(
  @("1   guarded agent",        "backend\app\approval.py",    "class Session"),
  @("2   search, edit, tests",  "backend\app\tools.py",       "def search_files"),
  @("2b  context memory",       "backend\app\context.py",     "class Memory"),
  @("3   web app and avatar",   "web\src\main.ts",            "ServerEvent"),
  @("4   speech",               "backend\app\tts.py",         "def synthesize"),
  @("4+  gestures",             "backend\app\tools.py",       "def gesture"),
  @("5   character",            "backend\app\persona.py",     "def character"),
  @("H1  hotfix",               "backend\app\tts.py",         "unicodedata"),
  @("6/7 tool packs, moods",    "backend\app\packs.py",       "def pc_tools"),
  @("R   keyword routing",      "backend\app\router.py",      "def keyword_route"),
  @("8   scraping, RAG",        "backend\app\research.py",    "def web_tools"),
  @("9   compact RAG",          "backend\app\compact_rag.py", "def answer"),
  @("9f  retrieval fix",        "backend\app\compact_rag.py", "knowledge.hits"),
  @("10  meaning search",       "backend\app\semantic.py",    "def embed"),
  @("11a MIDI composer",        "backend\app\music.py",       "def compose_midi"),
  @("11b styles",               "backend\app\music.py",       "pentatonic"),
  @("12  REAPER",               "backend\app\reaper.py",      "def open_in_reaper"),
  @("12f chord names",          "backend\app\music.py",       "def clean_key"),
  @("13  layers (composer)",    "backend\app\music.py",       "def load_pattern"),
  @("13  layers (REAPER)",      "backend\app\reaper.py",      'info.get("tracks"'),
  @("14  hooks and genres",     "backend\app\music.py",       "brazilphonk")
)
foreach ($c in $checks) {
    $path = Join-Path $PSScriptRoot $c[1]
    $ok = (Test-Path $path) -and (Select-String -Path $path -SimpleMatch -Pattern $c[2] -Quiet)
    $state = if ($ok) { "OK     " } else { "MISSING" }
    Write-Host "$state  batch $($c[0])  ($($c[1]))" -ForegroundColor $(if ($ok) { "Green" } else { "Red" })
}
