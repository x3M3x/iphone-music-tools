# Builds dist\iPhoneMusic\iPhoneMusic.exe (FFmpeg is bundled from this PC).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = if ($env:IPHONE_MUSIC_PYTHON) { $env:IPHONE_MUSIC_PYTHON } else { '.\.venv\Scripts\python.exe' }
$bin = @()
foreach ($name in 'ffmpeg', 'ffprobe') {
    $real = "$env:ChocolateyInstall\lib\ffmpeg\tools\ffmpeg\bin\$name.exe"  # choco's bin\ holds only shims
    if (-not (Test-Path $real)) { $real = (Get-Command $name).Source }
    $bin += '--add-binary', "$real;bin"
}
& $py -m PyInstaller --noconfirm --clean --windowed --name iPhoneMusic --icon icon.ico --add-data "icon.ico;." @bin `
    --collect-all sv_ttk --collect-all tkinterdnd2 --collect-all pymobiledevice3 `
    --copy-metadata pymobiledevice3 iphone_music.py
if ($LASTEXITCODE) { throw 'Build failed' }
$result = Join-Path $env:TEMP 'iphonemusic-selftest.txt'
Remove-Item $result -ErrorAction SilentlyContinue
Start-Process '.\dist\iPhoneMusic\iPhoneMusic.exe' -ArgumentList '--selftest', "`"$result`"" -Wait
if ((Get-Content $result -Raw) -notlike 'ok*') { throw (Get-Content $result -Raw) }
Write-Host 'Built and self-tested: dist\iPhoneMusic\iPhoneMusic.exe'
