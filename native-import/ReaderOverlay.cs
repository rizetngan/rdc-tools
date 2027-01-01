// Explicit user-operated, non-activating desktop window. No keyboard hook,
// no browser automation, no profile or clipboard access.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Runtime.InteropServices;

internal sealed class ReaderOverlay : Form {
    readonly string flow;
    readonly Button read;
    readonly Label status;
    readonly Timer deadline;
    Process activeChild;
    bool success, closing;
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    const int WS_EX_NOACTIVATE=0x08000000, WM_MOUSEACTIVATE=0x0021, MA_NOACTIVATE=3;
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams {
        get { var cp=base.CreateParams; cp.ExStyle |= WS_EX_NOACTIVATE; return cp; }
    }
    protected override void WndProc(ref Message m) {
        if (m.Msg==WM_MOUSEACTIVATE) { m.Result=(IntPtr)MA_NOACTIVATE; return; }
        base.WndProc(ref m);
    }
    static void Print(object value) {
        Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        Console.WriteLine(new JavaScriptSerializer().Serialize(value));
    }
    ReaderOverlay(string marker) {
        flow=marker;
        Text="RDC Tools · 读取连接"; FormBorderStyle=FormBorderStyle.FixedToolWindow;
        ShowInTaskbar=false; TopMost=true; StartPosition=FormStartPosition.Manual;
        Font=new Font("Microsoft YaHei UI",9f);
        ClientSize=new Size(320,146); MaximizeBox=false; MinimizeBox=false;
        var display=Screen.FromPoint(Cursor.Position).WorkingArea;
        Location=new Point(Math.Max(display.Left,display.Right-Width-18),Math.Max(display.Top,display.Top+105));
        BackColor=Color.White;
        status=new Label {Text="核对 GPT 账号与工作区，等待 RDC 详情加载完成后点击读取。",Location=new Point(12,10),
            Size=new Size(296,58),ForeColor=Color.FromArgb(33,44,60)};
        read=new Button {Text="读取当前 RDC 页面",Location=new Point(12,72),Size=new Size(296,38),
            FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(63,96,198),ForeColor=Color.White};
        read.FlatAppearance.BorderSize=0;
        var cancel=new Button {Text="取消本次读取",Location=new Point(12,115),Size=new Size(296,25),FlatStyle=FlatStyle.Flat};
        cancel.FlatAppearance.BorderSize=0;
        Controls.Add(status);Controls.Add(read);Controls.Add(cancel);
        cancel.Click+=(s,e)=>Close(); read.Click+=async(s,e)=>await CapturePage();
        deadline=new Timer {Interval=600000}; deadline.Tick+=(s,e)=>Close(); deadline.Start();
        FormClosing+=(s,e)=>{
            closing=true; deadline.Stop();
            try { if(activeChild!=null&&!activeChild.HasExited)activeChild.Kill(); } catch {}
        };
    }
    async Task CapturePage() {
        if(closing||!read.Enabled)return;
        if(GetForegroundWindow()==Handle) { status.Text="请先点击浏览器里的 RDC 详情页，再点读取。";return; }
        read.Enabled=false; status.Text="正在核对页面并读取已连接账号…";
        string result=null;
        try {
            var info=new ProcessStartInfo(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ReadRdc.exe"),flow) {
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=System.Text.Encoding.UTF8
            };
            activeChild=Process.Start(info);
            var child=activeChild;
            result=await Task.Run(()=>{
                var output=child.StandardOutput.ReadToEndAsync();
                var errors=child.StandardError.ReadToEndAsync();
                if(!child.WaitForExit(12000)) { try{child.Kill();}catch{} return null; }
                if(child.ExitCode!=0||!output.Wait(1000)||output.Result.Length>32000)return null;
                return output.Result;
            });
            if(closing)return;
            var data=result==null?null:new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(result);
            if(data!=null && data.ContainsKey("ok") && data["ok"] is bool && (bool)data["ok"]) {
                success=true; Console.OutputEncoding=new System.Text.UTF8Encoding(false);
                Console.WriteLine(result.Trim()); Console.Out.Flush(); Close(); return;
            }
            string code=data!=null&&data.ContainsKey("code")?Convert.ToString(data["code"]):"timeout";
            status.Text= code=="url"?"不是本次 RDC 详情页，请从软件重新打开并核对登录。":
                code=="foreground"?"请先点击目标浏览器窗口，再点读取。":
                code=="changed"?"页面发生变化，请核对 GPT 账号后重试。":
                code=="document"?"页面尚未加载或浏览器未提供界面信息，请稍后重试。":
                code=="list"?"未完整识别账号列表，请核对页面或使用备用导入。":"读取未完成，请重试或使用备用导入。";
        } catch { if(!closing)status.Text="浏览器读取失败，请重试或使用备用导入。"; }
        finally {if(activeChild!=null){try{activeChild.Dispose();}catch{}activeChild=null;} if(!closing)read.Enabled=true;}
    }
    [STAThread]
    static int Main(string[] args) {
        if(args.Length!=1||!Regex.IsMatch(args[0],@"^[A-Za-z0-9_-]{24}$")) {Print(new {ok=false,code="invalid"});return 0;}
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        using(var overlay=new ReaderOverlay(args[0])) {
            Application.Run(overlay);
            if(!overlay.success)Print(new {ok=false,code="cancelled"});
        }
        return 0;
    }
}
