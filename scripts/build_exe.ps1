# Build standalone Windows executable with PyInstaller
# Prerequisite: pip install -e ".[ui]" pyinstaller

$ErrorActionPreference = "Stop"

pyinstaller `
    --name troubleshoot `
    --onefile `
    --paths src `
    src/troubleshoot/__main__.py

Write-Host "Build complete: dist/troubleshoot.exe"
