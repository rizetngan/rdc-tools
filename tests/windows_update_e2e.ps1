# Only run on a disposable GitHub Actions Windows runner.
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -ne 'true' -or !$env:RUNNER_TEMP){throw 'CI-only update integration test'}
$root=Join-Path $env:LOCALAPPDATA 'Programs\RDC Tools'
if(Test-Path -LiteralPath $root){throw 'Refusing to modify a pre-existing app installation'}
$stage=Join-Path $env:RUNNER_TEMP ('rdc-update-e2e-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
$env:RDC_TOOLS_DATA_DIR=Join-Path $stage 'userdata'
New-Item -ItemType Directory -Path $env:RDC_TOOLS_DATA_DIR | Out-Null
$record=Join-Path $env:RDC_TOOLS_DATA_DIR 'gpt-connections.json'
'{"demo@example.test":{"state":"verified_manual","label":"","checked_at":"","imports":[{"label":"demo","checked_at":"2027-01-01T00:00:00Z"}]}}' | Set-Content -LiteralPath $record -Encoding UTF8
$before=(Get-FileHash -LiteralPath $record -Algorithm SHA256).Hash
$app=Join-Path $root 'app';New-Item -ItemType Directory -Path $app -Force|Out-Null
$old=Join-Path $app 'RDC Tools.exe'
$sentinel=Join-Path $app 'old-version-marker.txt';'old build'|Set-Content -LiteralPath $sentinel
$source=Join-Path $stage 'legacy.cs'
@'
using System;using System.IO;using System.Threading;
public static class Legacy {public static void Main(string[] args){if(args.Length!=1)return;while(!File.Exists(args[0]))Thread.Sleep(50);}}
'@|Set-Content -LiteralPath $source -Encoding UTF8
$csc=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /target:winexe ("/out:"+$old) $source
if($LASTEXITCODE -ne 0){throw 'Fixture compilation failed'}
$version=$env:VERSION
if($version -notmatch '^\d+\.\d+\.\d+(?:-rc\.\d+)?$'){throw 'Invalid test version'}
$name="RDC-Tools-$version-windows-x64-setup.exe"
$setup=Join-Path $stage $name
Copy-Item -LiteralPath (Join-Path (Get-Location) "release\$name") -Destination $setup
$expected=((Get-Content -LiteralPath (Join-Path (Get-Location) "release\$name.sha256") -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
if((Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected){throw 'Fixture checksum mismatch'}
$worker=Join-Path $stage 'UpdateWorker.exe'
Copy-Item -LiteralPath (Join-Path (Get-Location) 'dist\RDC Tools\_internal\native-import\UpdateWorker.exe') -Destination $worker
$stop=Join-Path $stage 'stop-old'
$legacy=$null;$update=$null
try {
    $legacy=Start-Process -FilePath $old -ArgumentList ('"'+$stop+'"') -PassThru
    $update=Start-Process -FilePath $worker -ArgumentList @('--apply',[string]$legacy.Id,$version,$expected) -PassThru
    $ready=Join-Path $stage 'worker-ready';$end=[DateTime]::UtcNow.AddSeconds(12)
    while(!(Test-Path -LiteralPath $ready) -and [DateTime]::UtcNow -lt $end){if($update.HasExited){throw 'Worker exited before handoff'};Start-Sleep -Milliseconds 100}
    if(!(Test-Path -LiteralPath $ready)){throw 'Worker handoff missing'}
    'commit'|Set-Content -LiteralPath (Join-Path $stage 'worker-commit')
    'stop'|Set-Content -LiteralPath $stop
    if(!$update.WaitForExit(120000)){
        if(Test-Path -LiteralPath (Join-Path $stage 'result.txt')){Write-Output (Get-Content -LiteralPath (Join-Path $stage 'result.txt') -Raw)}
        if(Test-Path -LiteralPath (Join-Path $stage 'update.log')){Get-Content -LiteralPath (Join-Path $stage 'update.log') -Tail 20}
        throw 'Worker did not complete'
    }
    if($update.ExitCode -ne 0){throw ('Worker failed: '+$update.ExitCode)}
    if((Get-Content -LiteralPath (Join-Path $stage 'result.txt') -Raw).Trim() -ne 'success'){throw 'Worker did not verify restart'}
    $r=Get-Content -LiteralPath (Join-Path $stage 'installed-smoke.json') -Raw|ConvertFrom-Json
    if(!$r.ok -or $r.version -ne $version){throw 'Wrong installed version'}
    $backups=@(Get-ChildItem -LiteralPath $root -Directory -Filter 'app-rollback-*')
    if($backups.Count -ne 1 -or !(Test-Path -LiteralPath (Join-Path $backups[0].FullName 'old-version-marker.txt'))){throw 'Old application backup missing'}
    if((Get-FileHash -LiteralPath $record -Algorithm SHA256).Hash -ne $before){throw 'Connection records changed'}
    Write-Output 'PASS: verified release installer, parent exit handoff, backup, actual app replacement, native smoke and window restart, association data unchanged'
} finally {
    if($legacy -and !$legacy.HasExited){$legacy.Kill()}
    if($update -and !$update.HasExited){$update.Kill()}
    # Only the test package in this disposable CI runner.
    Get-Process -Name 'RDC Tools' -ErrorAction SilentlyContinue | Where-Object {$_.Path -eq $old} | Stop-Process -ErrorAction SilentlyContinue
}

# Verify native window visibility for a synthetic login launch and manual launch.
Add-Type -TypeDefinition @'
using System;using System.Text;using System.Runtime.InteropServices;
public static class RdcWindowProbe {
    delegate bool EnumProc(IntPtr h,IntPtr l);
    [DllImport("user32.dll")]static extern bool EnumWindows(EnumProc f,IntPtr l);
    [DllImport("user32.dll")]static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]static extern int GetWindowText(IntPtr h,StringBuilder b,int n);
    [DllImport("user32.dll")]static extern bool IsWindowVisible(IntPtr h);
    public static int Probe(uint pid) {
        int result=-1;
        EnumWindows((h,l)=>{uint p;GetWindowThreadProcessId(h,out p);if(p!=pid)return true;
            var b=new StringBuilder(256);GetWindowText(h,b,b.Capacity);
            if(b.ToString().StartsWith("RDC Tools")){result=IsWindowVisible(h)?1:0;return false;}return true;},IntPtr.Zero);
        return result;
    }
}
'@
foreach($case in @(@{Args=@('--qa-preview','--background');Visible=0},@{Args=@('--qa-preview','--background','--startup-visible');Visible=1},@{Args=@('--qa-preview');Visible=1})){
    $p=Start-Process -FilePath $old -ArgumentList $case.Args -PassThru
    try{
        $end=[DateTime]::UtcNow.AddSeconds(20);$seen=-1
        while([DateTime]::UtcNow -lt $end -and !$p.HasExited){$seen=[RdcWindowProbe]::Probe([uint32]$p.Id);if($seen -eq $case.Visible){break};Start-Sleep -Milliseconds 250}
        if($seen -ne $case.Visible -or $p.HasExited){throw ('Unexpected native launch visibility: '+$seen)}
        if($case.Visible -eq 0){Start-Sleep -Seconds 4;if([RdcWindowProbe]::Probe([uint32]$p.Id) -ne 0){throw 'Login launch did not remain hidden'}}
        Write-Output ('PASS native startup visibility expected='+$case.Visible)
    } finally {if(!$p.HasExited){$p.Kill();$p.WaitForExit(5000)}}
}
