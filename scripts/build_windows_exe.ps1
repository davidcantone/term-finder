$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ScriptDir

$VenvPy = Join-Path $ScriptDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating virtual environment .venv..."
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv (Join-Path $ScriptDir ".venv")
    } else {
        python -m venv (Join-Path $ScriptDir ".venv")
    }
}

Write-Host "Installing dependencies and PyInstaller..."
& $VenvPy -m pip install --upgrade pip --quiet
& $VenvPy -m pip install -r (Join-Path $ScriptDir "requirements-dev.txt")

Write-Host "Building standalone Windows executable..."
& $VenvPy -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onefile `
    --name "Term Finder" `
    --paths (Join-Path $ScriptDir "src") `
    --collect-submodules pymupdf `
    --collect-submodules openpyxl `
    --collect-submodules docx `
    (Join-Path $ScriptDir "scripts\pyinstaller_entry.py")

$ExePath = Join-Path $ScriptDir "dist\Term Finder.exe"
$ZipPath = Join-Path $ScriptDir "dist\Term-Finder-Windows-x64.zip"
if (Test-Path $ZipPath) {
    Remove-Item $ZipPath -Force
}

Write-Host "Packaging executable into $ZipPath..."
Compress-Archive -Path $ExePath -DestinationPath $ZipPath

Write-Host ""
Write-Host "Done:"
Write-Host "  EXE: $ExePath"
Write-Host "  ZIP: $ZipPath"
