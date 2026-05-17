Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $projectRoot

if (-not (Test-Path ".venv")) {
  throw ".venv not found. Run .\scripts\bootstrap.ps1 first."
}

& ".\.venv\Scripts\python.exe" -m supply_chain_circuit_finder.dashboard
