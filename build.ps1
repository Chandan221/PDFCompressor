<#
.SYNOPSIS
    Builds the PDF Studio 11 release executables.

.DESCRIPTION
    1. regenerates assets/app.ico
    2. runs PyInstaller twice (onedir + onefile) from build/PDFStudio11.spec
    3. verifies each build really works: pdfium.dll / version.json present on
       disk, then runs the packaged self test (open, thumbnails, rotate,
       reorder, both compression engines) and fails the build on any failure
    4. assembles release/ with the executables, README and zipped archives

.PARAMETER SkipOnefile
    Only build the onedir (folder) distribution.

.PARAMETER SkipOnedir
    Only build the single-file distribution.

.PARAMETER Clean
    Remove dist/, build/work/ and release/ before starting.

.PARAMETER NoSelfTest
    Skip the packaged self test (not recommended).

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File build.ps1 -Clean
#>
[CmdletBinding()]
param(
    [switch]$SkipOnefile,
    [switch]$SkipOnedir,
    [switch]$Clean,
    [switch]$NoSelfTest
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Py   = Join-Path $Root '.venv\Scripts\python.exe'
$Spec = Join-Path $Root 'build\PDFStudio11.spec'
$Dist = Join-Path $Root 'dist'
$Work = Join-Path $Root 'build\work'
$Release = Join-Path $Root 'release'
$SelfTestPdf = Join-Path $Root 'sample\photos.pdf'

function Write-Step([string]$Text) {
    Write-Host ''
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Assert-File([string]$Path, [string]$Why) {
    if (-not (Test-Path $Path)) {
        throw "MISSING: $Path  ($Why)"
    }
    Write-Host "      ok  $(Split-Path $Path -Leaf)  ($Why)" -ForegroundColor DarkGray
}

# ---------------------------------------------------------------- preflight
Write-Step 'Preflight checks'

if (-not (Test-Path $Py)) {
    throw "Python interpreter not found at '$Py'. Create the venv first:  python -m venv .venv"
}
& $Py -c 'import PyInstaller, PySide6, pypdf, pypdfium2, PIL' 2>$null
if ($LASTEXITCODE -ne 0) {
    throw 'Build dependencies missing. Run:  .venv\Scripts\python.exe -m pip install -r requirements.txt pyinstaller pyinstaller-hooks-contrib'
}
Write-Host "      ok  $($Py.Substring($Root.Length + 1))"

if (-not (Test-Path $Spec))      { throw "Spec not found: $Spec" }
if (-not (Test-Path $SelfTestPdf)) { throw "Sample PDF not found: $SelfTestPdf" }

if ($Clean) {
    Write-Step 'Cleaning previous output'
    foreach ($dir in @($Dist, $Work, $Release)) {
        if (Test-Path $dir) {
            Remove-Item $dir -Recurse -Force
            Write-Host "      removed $(Split-Path $dir -Leaf)"
        }
    }
}

# --------------------------------------------------------------------- icon
Write-Step 'Generating application icon'
& $Py (Join-Path $Root 'build\make_icon.py')
if ($LASTEXITCODE -ne 0) { throw 'Icon generation failed.' }
Assert-File (Join-Path $Root 'assets\app.ico') 'window + taskbar icon'

# ------------------------------------------------------------------- builds
$builds = @()
if (-not $SkipOnedir)   { $builds += @{ Name = 'onedir';   OneFile = '0' } }
if (-not $SkipOnefile)  { $builds += @{ Name = 'onefile';  OneFile = '1' } }
if ($builds.Count -eq 0) { throw 'Nothing to build: both -SkipOnedir and -SkipOnefile were given.' }

foreach ($build in $builds) {
    Write-Step ("PyInstaller build: {0}" -f $build.Name)
    $env:PDFSTUDIO_ONEFILE = $build.OneFile
    $distPath = Join-Path $Dist $build.Name

    # No --specpath: that option only applies when generating a new spec.
    # The spec resolves the project root from its own location (SPECPATH).
    & $Py -m PyInstaller --noconfirm --clean `
        --distpath $distPath `
        --workpath $Work `
        $Spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for $($build.Name)." }

    $exe = if ($build.OneFile -eq '1') {
        Join-Path $distPath 'PDFStudio11.exe'
    } else {
        Join-Path $distPath 'PDFStudio11\PDFStudio11.exe'
    }
    Assert-File $exe 'entry point'

    # Native payload must be on disk next to its Python loader.
    if ($build.OneFile -eq '0') {
        $internal = Join-Path (Split-Path $exe) '_internal'
        Assert-File (Join-Path $internal 'pypdfium2_raw\pdfium.dll') 'native PDF renderer'
        Assert-File (Join-Path $internal 'pypdfium2_raw\version.json') 'pypdfium2_raw metadata'
        Assert-File (Join-Path $internal 'pypdfium2\version.json') 'pypdfium2 metadata'
    }

    $size = [math]::Round((Get-Item $exe).Length / 1MB, 1)
    Write-Host ("      {0} MB  {1}" -f $size, $exe.Substring($Root.Length + 1)) -ForegroundColor DarkGray
    $build.Exe = $exe
}

# --------------------------------------------------------------- self test
if (-not $NoSelfTest) {
    Write-Step 'Running packaged self test (real window, ~5 s)'
    foreach ($build in $builds) {
        $log = Join-Path $Root ("build\selftest_{0}.log" -f $build.Name)
        if (Test-Path $log) { Remove-Item $log -Force }
        $env:PDFSTUDIO_SELFTEST_LOG = $log

        $proc = Start-Process -FilePath $build.Exe `
            -ArgumentList @('--selftest', $SelfTestPdf, '--log', $log) `
            -PassThru
        if (-not $proc.WaitForExit(300000)) {
            $proc.Kill()
            throw "Self test timed out for $($build.Name)."
        }
        $code = $proc.ExitCode

        if (-not (Test-Path $log)) {
            throw "Self test for $($build.Name) produced no log (exit $code)."
        }
        $lines = Get-Content $log
        foreach ($line in $lines) { Write-Host "      $line" }
        if ($code -ne 0) {
            throw "Self test FAILED for $($build.Name) (exit $code). See $log"
        }
        $build.Log = $log
    }
}

# ----------------------------------------------------------------- release
Write-Step 'Assembling release/'
if (Test-Path $Release) { Remove-Item $Release -Recurse -Force }
New-Item -ItemType Directory -Path $Release | Out-Null

foreach ($build in $builds) {
    if ($build.OneFile -eq '1') {
        Copy-Item $build.Exe (Join-Path $Release 'PDFStudio11.exe')
    } else {
        Copy-Item (Split-Path $build.Exe) (Join-Path $Release 'PDFStudio11') -Recurse
    }
}
Copy-Item (Join-Path $Root 'README.md') $Release -ErrorAction SilentlyContinue
Copy-Item (Join-Path $Root 'sample\photos.pdf') (Join-Path $Release 'sample_photos.pdf') -ErrorAction SilentlyContinue
Copy-Item (Join-Path $Root 'sample\pages.pdf')  (Join-Path $Release 'sample_pages.pdf')  -ErrorAction SilentlyContinue

Write-Step 'Creating archives'
$version = '1.0.0'
foreach ($item in @(
    @{ Src = (Join-Path $Release 'PDFStudio11.exe'); Zip = "PDFStudio11-$version-win64-onefile.zip" },
    @{ Src = (Join-Path $Release 'PDFStudio11');     Zip = "PDFStudio11-$version-win64-portable.zip" }
)) {
    if (-not (Test-Path $item.Src)) { continue }
    $dest = Join-Path $Release $item.Zip
    if (Test-Path $dest) { Remove-Item $dest -Force }
    Compress-Archive -Path $item.Src -DestinationPath $dest -CompressionLevel Optimal
    $mb = [math]::Round((Get-Item $dest).Length / 1MB, 1)
    Write-Host "      $mb MB  $($item.Zip)"
}

# ----------------------------------------------------------------- summary
Write-Step 'Release contents'
Get-ChildItem $Release | ForEach-Object {
    if ($_.PSIsContainer) {
        $mb = [math]::Round((Get-ChildItem $_.FullName -Recurse -File |
                Measure-Object Length -Sum).Sum / 1MB, 1)
        Write-Host ("      {0,-44} {1,8} MB  (folder)" -f $_.Name, $mb)
    } else {
        $mb = [math]::Round($_.Length / 1MB, 1)
        Write-Host ("      {0,-44} {1,8} MB" -f $_.Name, $mb)
    }
}

Write-Host ''
Write-Host 'BUILD SUCCEEDED' -ForegroundColor Green
Write-Host "  $Release"
