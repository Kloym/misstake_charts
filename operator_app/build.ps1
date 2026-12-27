$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python -m PyInstaller --noconfirm --clean --onefile --windowed --name Kartoteka --specpath build --workpath build\work --distpath dist\Kartoteka --icon "$PSScriptRoot\ui\kartoteka.ico" --add-data "$PSScriptRoot\ui;operator_app\ui" --paths . --exclude-module numpy --exclude-module pandas --exclude-module PIL --exclude-module lxml --exclude-module tkinter "$PSScriptRoot\desktop.py"
    if ($LASTEXITCODE) {throw "PyInstaller failed"}
    $config = if (Test-Path -LiteralPath "$PSScriptRoot\settings.path") { "settings.path" } else { "settings.json" }
    $target = "dist\Kartoteka\$config"
    if (!(Test-Path -LiteralPath $target)) {
        Copy-Item -LiteralPath "$PSScriptRoot\$config" -Destination $target
    }
} finally {
    Pop-Location
}
