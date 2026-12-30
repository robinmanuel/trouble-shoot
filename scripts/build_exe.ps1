# Build standalone Windows desktop executable with PyInstaller
# Prerequisite: pip install PySide6 pyinstaller

$ErrorActionPreference = "Stop"

pyinstaller `
    --name troubleshoot `
    --onefile `
    --windowed `
    --paths backend/src `
    frontend/app.py

Write-Host "Build complete: dist/troubleshoot.exe"
