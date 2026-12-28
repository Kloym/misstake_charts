param(
    [string]$Python = "python",
    [string]$BuildRoot = "build",
    [string]$OutputDir = "dist\Kartoteka"
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $assets = @("--add-data", "$PSScriptRoot\ui;operator_app\ui")
    $link = Join-Path $PSScriptRoot "settings.path"
    if (Test-Path -LiteralPath $link -PathType Leaf) {
        $assets += @("--add-data", "$link;operator_app\defaults")
    }
    & $Python -B -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name Kartoteka `
        --specpath $BuildRoot --workpath (Join-Path $BuildRoot "work") --distpath $OutputDir `
        --icon "$PSScriptRoot\ui\kartoteka.ico" @assets --paths . `
        --exclude-module numpy --exclude-module pandas --exclude-module PIL --exclude-module lxml `
        --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module tkinter "$PSScriptRoot\desktop.py"
    if ($LASTEXITCODE) {throw "PyInstaller failed"}
} finally {
    Pop-Location
}
