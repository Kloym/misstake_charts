$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python -m PyInstaller --noconfirm --clean --onefile --windowed --name Kartoteka --specpath build --workpath build\work --distpath dist\Kartoteka --icon "$PSScriptRoot\ui\kartoteka.ico" --add-data "$PSScriptRoot\ui;operator_app\ui" --paths . --exclude-module numpy --exclude-module pandas --exclude-module PIL --exclude-module lxml --exclude-module tkinter "$PSScriptRoot\desktop.py"
    if ($LASTEXITCODE) {throw "PyInstaller failed"}
    $settings = "dist\Kartoteka\settings.json"
    if (!(Test-Path -LiteralPath $settings)) {
        Copy-Item -LiteralPath "$PSScriptRoot\settings.json" -Destination $settings
    }
} finally {
    Pop-Location
}
