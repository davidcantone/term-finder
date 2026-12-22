$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $ScriptDir

$VenvPy = Join-Path $ScriptDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating virtual environment .venv..."
    if (Get-Command python -ErrorAction SilentlyContinue) {
        python -m venv (Join-Path $ScriptDir ".venv")
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv (Join-Path $ScriptDir ".venv")
    } else {
        throw "Python 3 was not found on PATH."
    }
    if ($LASTEXITCODE -ne 0) { throw "Failed to create virtual environment." }
}

Write-Host "Installing dependencies and PyInstaller..."
& $VenvPy -m pip install --upgrade pip --quiet
if ($LASTEXITCODE -ne 0) { throw "Failed to upgrade pip." }
& $VenvPy -m pip install -r (Join-Path $ScriptDir "requirements-dev.txt")
if ($LASTEXITCODE -ne 0) { throw "Failed to install build dependencies." }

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
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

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
