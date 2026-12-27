param([string]$Name="SUI-Studio-0.10.0")
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if ($Name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_.-]*$' -or (Test-Path "dist/$Name")) { throw "Use a new build name." }
$env:PYTHONUTF8='1'
$python='.venv/Scripts/python.exe'
if (!(Test-Path scratch)) {New-Item -ItemType Directory scratch | Out-Null}
& $python icon.py scratch/SUI.ico
if ($LASTEXITCODE) {throw "Icon failed"}
$mypyc = & $python -c "import importlib.metadata as m;print(next((x.name.split('.')[0] for x in m.files('charset_normalizer') if '__mypyc' in x.name and x.name.endswith('.pyd') and len(x.parts)==1),'charset_normalizer'))"
& $python -m PyInstaller --hidden-import $mypyc --icon scratch/SUI.ico --onedir --windowed --name $Name --add-data 'renderer/fonts;renderer/fonts' --add-data 'renderer/LICENSE;renderer' --add-data 'studio/offline_asr.py;studio' --hidden-import glcontext.wgl --collect-all av --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module torch --exclude-module funasr --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --exclude-module IPython --exclude-module tkinter --exclude-module pytest --exclude-module tensorflow --exclude-module torchvision --exclude-module skimage --exclude-module numba main.py
if ($LASTEXITCODE) {throw "Build failed"}
$bin=New-Item -ItemType Directory "dist/$Name/bin"
foreach($tool in 'ffmpeg.exe','ffprobe.exe'){
    Copy-Item -LiteralPath (Get-Command $tool).Source -Destination $bin
}

