# Builds the portable Ask 2 Learn (A2L) with PyInstaller: dist\Ask 2 Learn\Ask 2 Learn.exe plus its files.
# A folder (--onedir), not one .exe: a one-file build unpacks itself to %TEMP%\_MEI* on every start
# and leaves that copy (~1,000 files) behind whenever it's killed or Windows ends it.
# Run:  powershell -ExecutionPolicy Bypass -File build.ps1      (or double-click build.bat)
# The build is portable: its data lives in "<portable_data_folder>" (app.json) inside the build folder
# and is kept when you build again. Shortcuts from setup.ps1 keep starting the source version.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

function Read-Json([string]$path) { Get-Content -Raw -Encoding UTF8 $path | ConvertFrom-Json }
$app = Read-Json (Join-Path $root 'app.json')
$files = $app.files
$name = (Read-Json (Join-Path $root 'lang\en.json')).texts.'app.name'

$py = Join-Path $root "$($files.venv)\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "No virtual environment yet: run setup.bat first." }

# PyInstaller is only needed for building, so it's not in requirements.txt.
& $py -c "import importlib.util, sys; sys.exit(importlib.util.find_spec('PyInstaller') is None)"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing PyInstaller into the virtual environment...'
    & $py -m pip install --quiet --disable-pip-version-check pyinstaller
    if ($LASTEXITCODE -ne 0) { throw 'Installing PyInstaller failed.' }
}

& $py (Join-Path $root $files.main) --make-icon

$dist = Join-Path $root 'dist'
$work = Join-Path $root 'build'
$out = Join-Path $dist $name

# The old one-file build: it's what left the _MEI folders in %TEMP%.
$oneFile = Join-Path $dist "$name.exe"
if (Test-Path $oneFile) { Remove-Item -LiteralPath $oneFile -Force -Confirm:$false; Write-Host "Removed the old one-file build: $oneFile" }

# PyInstaller replaces the whole build folder: keep the portable data out of its way meanwhile.
$data = Join-Path $out $app.identity.portable_data_folder
$kept = Join-Path $work 'kept-data'
if (Test-Path $data) {
    if (Test-Path $kept) { Remove-Item -LiteralPath $kept -Recurse -Force -Confirm:$false }
    New-Item -ItemType Directory -Force $work | Out-Null
    Move-Item -LiteralPath $data $kept
}

try {
    # Everything appconfig.py, i18n.py and main.py read next to the code.
    $addData = foreach ($item in 'app.json', 'themes.json', $files.defaults, 'lang', $files.courses, 'assets') {
        '--add-data'; "$(Join-Path $root $item);$(if ((Get-Item (Join-Path $root $item)).PSIsContainer) { $item } else { '.' })"
    }
    & $py -m PyInstaller --noconfirm --clean --onedir --windowed `
        --name $name --icon (Join-Path $root $files.ico) `
        --distpath $dist --workpath $work --specpath $work `
        --hidden-import pystray._win32 `
        @addData (Join-Path $root $files.main)
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
}
finally {
    if (Test-Path $kept) {
        New-Item -ItemType Directory -Force $out | Out-Null
        Move-Item -LiteralPath $kept $data
    }
}

Write-Host ''
Write-Host "Built: $(Join-Path $out "$name.exe")" -ForegroundColor Cyan
