# Per-user installation; no elevation, credential copying, agent restart or autostart.
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'app'
if (!(Test-Path -LiteralPath (Join-Path $source 'RDC Tools.exe') -PathType Leaf)) {
    throw 'Extract the full ZIP first, then rerun Install.cmd.'
}
$root = Join-Path $env:LOCALAPPDATA 'Programs\RDC Tools'
$target = Join-Path $root 'app'
$stage = Join-Path $root ('stage-' + [Guid]::NewGuid().ToString('N'))
$backup = Join-Path $root ('backup-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $root | Out-Null

# Do not stop a process. The caller closes only the managed GUI, if running.
$exe = Join-Path $target 'RDC Tools.exe'
$active = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
    try { $_.Path -and $_.Path -eq $exe } catch { $false }
})
if ($active.Count -gt 0) {
    throw 'Close RDC Tools GUI (not the independent official CLI), then run Install again.'
}

$swapped = $false
$oldSaved = $false
try {
    Copy-Item -LiteralPath $source -Destination $stage -Recurse
    if (Test-Path -LiteralPath $target) {
        Move-Item -LiteralPath $target -Destination $backup
        $oldSaved = $true
    }
    Move-Item -LiteralPath $stage -Destination $target
    $swapped = $true
    foreach ($script in @('Uninstall.cmd', 'Uninstall.ps1')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $script) -Destination $root -Force
    }
    $programs = [Environment]::GetFolderPath('Programs')
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut((Join-Path $programs 'RDC Tools.lnk'))
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $target
    $shortcut.Save()
    Write-Host 'RDC Tools installed. Open it from the Start menu. Configuration has been preserved.'
} catch {
    if ($swapped -and (Test-Path -LiteralPath $target)) { Remove-Item -LiteralPath $target -Recurse -Force }
    if ($oldSaved -and (Test-Path -LiteralPath $backup)) {
        Move-Item -LiteralPath $backup -Destination $target
    }
    throw
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Force -Recurse }
}
if ($oldSaved -and (Test-Path -LiteralPath $backup)) {
    Remove-Item -LiteralPath $backup -Force -Recurse
}
