param(
  [string]$NsisCompiler = ''
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') {
  throw 'Build this native Windows app on Windows 10/11 with Flutter and Visual Studio C++ tools.'
}

$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$dist = Join-Path $root 'dist'
New-Item -ItemType Directory -Path $dist -Force | Out-Null
$flutter = (Get-Command flutter -ErrorAction Stop).Source
if (-not $NsisCompiler) {
  $candidates = @(
    "${env:ProgramFiles(x86)}\NSIS\makensis.exe",
    "$env:ProgramFiles\NSIS\makensis.exe"
  )
  $NsisCompiler = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $NsisCompiler -or -not (Test-Path $NsisCompiler)) {
  throw 'Install NSIS 3 or pass -NsisCompiler <full path to makensis.exe>.'
}

Push-Location (Join-Path $root 'packages\smartbus_console')
try {
  & $flutter pub get
  if ($LASTEXITCODE -ne 0) { throw 'Shared package dependency resolution failed.' }
  & $flutter test
  if ($LASTEXITCODE -ne 0) { throw 'Shared console tests failed.' }
} finally { Pop-Location }

foreach ($kind in @('client_admin', 'super_admin')) {
  $app = Join-Path $root "apps\$kind"
  Push-Location $app
  try {
    & $flutter pub get
    if ($LASTEXITCODE -ne 0) { throw "$kind dependency resolution failed." }
    & $flutter analyze
    if ($LASTEXITCODE -ne 0) { throw "$kind static analysis failed." }
    & $flutter build windows --release
    if ($LASTEXITCODE -ne 0) { throw "$kind Windows build failed." }
  } finally { Pop-Location }

  $exe = Join-Path $app "build\windows\x64\runner\Release\gm_smartbus_$kind.exe"
  if (-not (Test-Path $exe)) { throw "Windows executable is missing: $exe" }
  $script = Join-Path $PSScriptRoot "$kind.nsi"
  $source = Join-Path $app 'build\windows\x64\runner\Release'
  $outputName = if ($kind -eq 'client_admin') { 'gm-smartbus-client-admin-windows-0.1.5-setup.exe' } else { 'gm-smartbus-super-admin-windows-0.1.5-setup.exe' }
  $output = Join-Path $dist $outputName
  & $NsisCompiler "/DSOURCE_DIR=$source" "/DOUTPUT_FILE=$output" $script
  if ($LASTEXITCODE -ne 0) { throw "$kind installer build failed." }
}

$client = Join-Path $dist 'gm-smartbus-client-admin-windows-0.1.5-setup.exe'
$platform = Join-Path $dist 'gm-smartbus-super-admin-windows-0.1.5-setup.exe'
foreach ($file in @($client, $platform)) {
  if (-not (Test-Path $file)) { throw "Installer is missing: $file" }
  Get-FileHash -Algorithm SHA256 $file | Format-List Path, Hash
}
Write-Host 'Both native Windows installers were built. Test installation and publisher signing before distribution.'
