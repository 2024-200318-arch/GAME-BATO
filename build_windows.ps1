param(
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
& $Python -c 'import struct, sys; import PyInstaller, pygame; sys.exit(sys.platform != sys.argv[1] or struct.calcsize(sys.argv[2]) != 8)' win32 P
if ($LASTEXITCODE -ne 0) {
    throw 'Install the project requirements and PyInstaller into 64-bit Windows Python before building.'
}

$spec = Join-Path $PSScriptRoot 'GAME_BATO.spec'
$work = Join-Path $PSScriptRoot 'build'
$dist = Join-Path $PSScriptRoot 'dist'
& $Python -m PyInstaller --clean --noconfirm --workpath $work --distpath $dist $spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

Get-Item -LiteralPath (Join-Path $dist "GAME BA'TO.exe") | Select-Object FullName, Length
