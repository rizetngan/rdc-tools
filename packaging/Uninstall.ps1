# Remove only installed application files and shortcut; retain runtime/user data.
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\RDC Tools'
$target = Join-Path $root 'app'
$exe = Join-Path $target 'RDC Tools.exe'
$active = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    try { $_.Path -and $_.Path -eq $exe } catch { $false }
})
if ($active.Count -gt 0) { throw 'Close RDC Tools GUI before uninstalling.' }
if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Force -Recurse }
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'RDC Tools.lnk'
if (Test-Path -LiteralPath $shortcut) { Remove-Item -LiteralPath $shortcut -Force }
Write-Host 'Application removed; user data and independent official CLI were not changed.'
