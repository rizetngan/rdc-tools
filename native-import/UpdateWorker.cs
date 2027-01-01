// A separate native worker. Only the conventional per-user installation is updated.
using System;
using System.Diagnostics;
using System.IO;
using System.Security.Cryptography;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Windows.Forms;

internal static class UpdateWorker {
    private static readonly Regex Version = new Regex(@"^\d+\.\d+\.\d+(?:-rc\.\d+)?$",RegexOptions.CultureInvariant);
    private static readonly Regex Hash = new Regex(@"^[0-9a-f]{64}$",RegexOptions.CultureInvariant);
    private static string Digest(string file) {
        using(var stream=File.OpenRead(file))
        using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    private static bool Same(string a,string b) {return String.Equals(Path.GetFullPath(a),Path.GetFullPath(b),StringComparison.OrdinalIgnoreCase);}
    private static string Quote(string p) { if(p.IndexOf('"')>=0)throw new ArgumentException("Invalid path");return "\""+p+"\""; }
    private static void MoveBack(string app,string backup,string failed) {
        if(!Directory.Exists(backup))throw new IOException("Backup missing");
        if(Directory.Exists(app))Directory.Move(app,failed);
        Directory.Move(backup,app);
    }
    private static bool IsReparse(string path) { return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0; }
    private static bool OtherRunning(string exe) {
        foreach(var p in Process.GetProcessesByName("RDC Tools")) {
            using(p) {try {if(!p.HasExited && Same(p.MainModule.FileName,exe))return true;} catch(System.ComponentModel.Win32Exception) {} catch(InvalidOperationException) {}}
        }
        return false;
    }
    private static int Run(string exe,string args,string working,int timeout,bool terminateOnTimeout) {
        using(var p=Process.Start(new ProcessStartInfo(exe,args){WorkingDirectory=working,UseShellExecute=false,CreateNoWindow=true})) {
            if(!p.WaitForExit(timeout)){if(terminateOnTimeout){p.Kill();p.WaitForExit(5000);}else p.WaitForExit();throw new IOException("Process timed out");}
            return p.ExitCode;
        }
    }
    private static void VerifySmoke(string exe,string stage,string version) {
        string report=Path.Combine(stage,"installed-smoke.json");
        if(Run(exe,"--smoke-test "+Quote(report),Path.GetDirectoryName(exe),60000,true)!=0)throw new IOException("New version smoke test failed");
        var obj=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(report));
        if(!obj.ContainsKey("ok") || !Convert.ToBoolean(obj["ok"]) || !obj.ContainsKey("version") || Convert.ToString(obj["version"])!=version)
            throw new IOException("New version is not the expected release");
    }
    private static void Show(string message) {MessageBox.Show(message,"RDC Tools",MessageBoxButtons.OK,MessageBoxIcon.Information);}
    private static void Restart(string exe) { if(File.Exists(exe))Process.Start(new ProcessStartInfo(exe){WorkingDirectory=Path.GetDirectoryName(exe),UseShellExecute=false}); }
    private static void WriteResult(string stage,string state) {
        try {File.WriteAllText(Path.Combine(stage,"result.txt"),state);} catch(IOException) {}
    }
    private static int SelfTest() {
        string root=Path.Combine(Path.GetTempPath(),"rdc-worker-"+Guid.NewGuid().ToString("N"));
        try {
            var app=Path.Combine(root,"app");var old=Path.Combine(root,"backup");var bad=Path.Combine(root,"failed");
            Directory.CreateDirectory(app);File.WriteAllText(Path.Combine(app,"marker"),"old");
            Directory.Move(app,old);Directory.CreateDirectory(app);File.WriteAllText(Path.Combine(app,"marker"),"new");
            MoveBack(app,old,bad);
            if(File.ReadAllText(Path.Combine(app,"marker"))!="old" || File.ReadAllText(Path.Combine(bad,"marker"))!="new")return 2;
            return 0;
        } finally {if(Directory.Exists(root))Directory.Delete(root,true);}
    }
    [STAThread] private static int Main(string[] args) {
        if(args.Length==1 && args[0]=="--self-test")return SelfTest();
        if(args.Length!=4 || args[0]!="--apply" || !Version.IsMatch(args[2]) || !Hash.IsMatch(args[3]))return 1;
        int parentId;if(!Int32.TryParse(args[1],out parentId) || parentId<=0)return 1;
        string version=args[2],expected=args[3];
        string stage=Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","RDC Tools");
        string app=Path.Combine(root,"app"), exe=Path.Combine(app,"RDC Tools.exe");
        string setup=Path.Combine(stage,"RDC-Tools-"+version+"-windows-x64-setup.exe");
        string token=Guid.NewGuid().ToString("N");
        string backup=Path.Combine(root,"app-rollback-"+token), failed=Path.Combine(root,"app-failed-"+token);
        bool moved=false;
        try {
            if(!File.Exists(exe) || !File.Exists(setup) || IsReparse(root) || IsReparse(app) || IsReparse(setup) || IsReparse(stage) ||
               stage.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase) || Digest(setup)!=expected)
                throw new IOException("Install location or checksum mismatch");
            using(var parent=Process.GetProcessById(parentId)) {
                if(!Same(parent.MainModule.FileName,exe))throw new IOException("Incorrect parent process");
                File.WriteAllText(Path.Combine(stage,"worker-ready"),"ready");
                var until=DateTime.UtcNow.AddSeconds(12);
                while(!File.Exists(Path.Combine(stage,"worker-commit")) && DateTime.UtcNow<until)System.Threading.Thread.Sleep(100);
                if(!File.Exists(Path.Combine(stage,"worker-commit")))throw new IOException("Update was not committed");
                if(!parent.WaitForExit(30000))throw new IOException("Close RDC Tools before updating");
            }
            if(OtherRunning(exe))throw new IOException("RDC Tools is still running");
            if(Digest(setup)!=expected)throw new IOException("Installer changed after validation");
            Directory.Move(app,backup);moved=true;
            // Use the user-level official installer; never reboot or close other programs.
            string options="/VERYSILENT /SUPPRESSMSGBOXES /SP- /NORESTART /NOCLOSEAPPLICATIONS /NORESTARTAPPLICATIONS /DIR="+Quote(root)+" /LOG="+Quote(Path.Combine(stage,"update.log"));
            int code=Run(setup,options,stage,300000,false);
            if(code!=0)throw new IOException("Installer exit code "+code);
            VerifySmoke(exe,stage,version);
            using(var panel=Process.Start(new ProcessStartInfo(exe){WorkingDirectory=Path.GetDirectoryName(exe),UseShellExecute=false})) {
                var deadline=DateTime.UtcNow.AddSeconds(30);
                while(!panel.HasExited && DateTime.UtcNow<deadline){panel.Refresh();if(panel.MainWindowHandle!=IntPtr.Zero)break;System.Threading.Thread.Sleep(250);}
                if(panel.HasExited)throw new IOException("New application exited before opening");
                if(panel.MainWindowHandle==IntPtr.Zero){WriteResult(stage,"restart-unverified");Show("更新已安装，但暂未确认窗口已打开。旧版本备份仍然保留。");return 3;}
            }
            WriteResult(stage,"success");
            return 0;
        } catch(Exception ex) {
            bool restored=false;
            try {if(moved){MoveBack(app,backup,failed);restored=true;}} catch(Exception) { }
            WriteResult(stage,restored?"rolled-back":moved?"rollback-required":"unchanged");
            if(!moved || restored) {
                try {if(!OtherRunning(exe))Restart(exe);} catch(Exception) {}
                Show("更新未完成，原版本未修改或已恢复。请稍后重试。\n"+ex.Message);
            } else {
                Show("更新未完成，旧版备份仍在：\n"+backup+"\n请勿删除备份，可手动恢复。");
            }
            return 2;
        }
    }
}
