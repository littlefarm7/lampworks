# Instalador do LampWorks para Windows 10/11.
# Uso (PowerShell): powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
$RepoUrl = if ($env:LAMPWORKS_REPO) { $env:LAMPWORKS_REPO } else { "https://github.com/littlefarm7/lampworks.git" }
$Dados = Join-Path $env:APPDATA "LampWorks"
$Codigo = Join-Path $Dados "codigo"

function Passo($t) { Write-Host "`n==> $t" -ForegroundColor Cyan }

Passo "1/4 Instalando FFmpeg e Git"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
  winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
  winget install --id Git.Git -e --accept-source-agreements --accept-package-agreements
}

Passo "2/4 Instalando o uv (gerencia o Python 3.12 sozinho)"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  powershell -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
# Recarrega o PATH para achar o que o winget instalou.
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User") + ";$env:USERPROFILE\.local\bin"

Passo "3/4 Baixando o LampWorks"
$Origem = $PSScriptRoot
if (-not ($Origem -and (Test-Path (Join-Path $Origem "pyproject.toml")))) {
  New-Item -ItemType Directory -Force -Path $Dados | Out-Null
  if (Test-Path (Join-Path $Codigo ".git")) { git -C $Codigo pull --ff-only } else { git clone $RepoUrl $Codigo }
  $Origem = $Codigo
}

Passo "4/4 Instalando o comando 'lampworks'"
uv tool install --python 3.12 --force "$Origem[janela]"
uv tool update-shell

Write-Host "`nPronto! Abra um PowerShell novo e rode:`n`n  lampworks iniciar`n" -ForegroundColor Green
