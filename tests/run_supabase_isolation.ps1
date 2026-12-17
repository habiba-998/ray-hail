# Runs tests/supabase_isolation.py against a Supabase TEST project. The keys are typed here, held only in this process
# for the run, never written to a file and never printed. Do not paste them into a chat.
# Find them in the Supabase dashboard of the test project: Project Settings -> API Keys (legacy anon and service_role) and
# Project Settings -> JWT Keys (legacy JWT secret).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Read-Secret([string]$label) {
    $secure = Read-Host $label -AsSecureString
    return (New-Object System.Net.NetworkCredential("", $secure)).Password.Trim()
}

$names = "SATRA_TEST_SUPABASE_URL", "SATRA_TEST_SERVICE_KEY", "SATRA_TEST_ANON_KEY", "SATRA_TEST_JWT_SECRET", "SATRA_TEST_CONFIRM"
try {
    $env:SATRA_TEST_SUPABASE_URL = (Read-Host "project URL (https://<ref>.supabase.co)").Trim()
    $env:SATRA_TEST_ANON_KEY = Read-Secret "anon key (legacy, starts with eyJ)"
    $env:SATRA_TEST_SERVICE_KEY = Read-Secret "service_role key (legacy, starts with eyJ)"
    $env:SATRA_TEST_JWT_SECRET = Read-Secret "legacy JWT secret"
    $env:SATRA_TEST_CONFIRM = "this-is-a-test-project"
    $env:PYTHONPATH = "."
    $env:PYTHONUTF8 = "1"
    $python = "C:\rw\venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { $python = "python" }
    & $python -W ignore -m tests.supabase_isolation
}
finally {
    foreach ($n in $names) { Remove-Item "Env:$n" -ErrorAction SilentlyContinue }
}
