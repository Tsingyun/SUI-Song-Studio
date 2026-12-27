$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$name="SUI-Studio-0.10.0"
$release="dist/Release-0.10.0"
if(Test-Path $release){throw "Release exists"}
New-Item -ItemType Directory $release | Out-Null
Copy-Item "使用指南.md","NOTICE.md","requirements.txt" -Destination "dist/$name"
Copy-Item "使用指南.md","NOTICE.md" -Destination $release
Copy-Item "scratch/release10.png" -Destination "dist/$name/preview.png"
Copy-Item "scratch/release10.png" -Destination "$release/preview.png"
& .venv/Scripts/python.exe notices.py "dist/$name"
if($LASTEXITCODE){throw 'inventory failed'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip="$release/$name.zip"
[System.IO.Compression.ZipFile]::CreateFromDirectory((Resolve-Path "dist/$name").Path, (Join-Path $PWD $zip), [System.IO.Compression.CompressionLevel]::Fastest, $false)
(Get-FileHash $zip).Hash | Set-Content "scratch/release.sha" -Encoding ascii
& "$env:SystemRoot/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /target:winexe /platform:x64 /win32icon:scratch/SUI.ico /resource:scratch/release.sha,sha /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll "/out:$release/Setup.exe" Setup.cs
if($LASTEXITCODE){throw "Setup compilation failed"}
Get-FileHash $zip,"$release/Setup.exe" | ForEach-Object {"$($_.Hash)  $(Split-Path $_.Path -Leaf)"} | Set-Content "$release/SHA256SUMS.txt" -Encoding ascii

& .venv/Scripts/python.exe probes/example.py "$release/离线示例"
if($LASTEXITCODE){throw 'Example failed'}
