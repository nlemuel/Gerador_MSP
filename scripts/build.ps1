$ErrorActionPreference = "Stop"
$project = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$dist = Join-Path $project "outputs"
$source = Join-Path $project "src"
$entrypoint = Join-Path $source "gerador_msp\__main__.py"
$icon = Join-Path $project "assets\gerador-msp.ico"
$windowIcon = Join-Path $project "assets\gerador-msp-window.png"

pyinstaller --noconfirm --onefile --windowed --name "Gerador MSP Atualizado" `
  --paths $source --icon $icon --add-data "$icon;assets" --add-data "$windowIcon;assets" `
  --exclude-module numpy --exclude-module pandas --exclude-module PIL --exclude-module lxml `
  --distpath $dist --workpath (Join-Path $project "work\pyinstaller") `
  --specpath (Join-Path $project "work") $entrypoint
