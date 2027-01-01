using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using System.Windows.Automation.Text;
using Accessibility;
using System.Threading;

// One-shot native Windows accessibility reader. User explicitly selects a
// browser window and requests reading. Never reads browser profile data.
internal static class ReadRdc {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    static string PathSuffix = "/settings/account";
    const string AccountPath="/settings/account";
    const string DetailPath="/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425";
    static readonly HashSet<string> BrowserNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "chrome","msedge","firefox","brave","vivaldi","opera","arc"
    };
    static readonly HashSet<string> AddressIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "addressEditBox","urlbar-input","urlbar","omnibox","address_bar","Address and search bar"
    };
    static readonly Regex AddressNames = new Regex(@"^(Address and search bar|Search or enter address|Search or enter website name|Search or enter URL|Search with .* or enter address|Search with .* or enter a URL|地址和搜索栏|地址栏和搜索栏|地址和搜索框|地址栏|搜索或输入网址|搜索或输入地址|搜尋或輸入網址|網址和搜尋列|網址列|주소 및 검색창|アドレスバーと検索バー)$", RegexOptions.IgnoreCase);
    static readonly HashSet<string> Starts = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "已连接的账户","已连接的帐户","已连接的账号","已连接账户","已连接帐户","已连接账号","已連結的帳戶","已連接的帳戶","Connected accounts"
    };
    static readonly HashSet<string> Ends = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
        "连接另一个账户","连接另一个帐户","连接另一个账号","連結其他帳戶","連接另一個帳戶","Connect another account"
    };
    static readonly Regex Email = new Regex(@"^[A-Za-z0-9.!#$%&'*+?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$", RegexOptions.CultureInvariant);
    static readonly Regex Marker = new Regex(@"^[A-Za-z0-9_-]{24}$");
    static void Print(object value) {
        Console.OutputEncoding = new System.Text.UTF8Encoding(false);
        Console.WriteLine(new JavaScriptSerializer().Serialize(value));
    }
    static void Fail(string code) { Print(new { ok = false, code = code }); }
    static bool Expected(string value, string flow) {
        if (value == null || value.Length > 4096) return false;
        if (value.StartsWith("chatgpt.com/", StringComparison.Ordinal)) value = "https://" + value;
#if UIA_FIXTURE
        // This branch is compiled ONLY into the separate CI test binary.
        if (value.StartsWith("127.0.0.1:", StringComparison.Ordinal)) value="http://"+value;
        Uri fixture;
        if (Uri.TryCreate(value,UriKind.Absolute,out fixture) && fixture.Scheme=="http" &&
            fixture.IdnHost=="127.0.0.1" && fixture.Port>=1024 && fixture.AbsolutePath==PathSuffix &&
            fixture.Fragment=="#rdc-tools-import="+flow && String.IsNullOrEmpty(fixture.UserInfo)) return true;
#endif
        Uri uri;
        return Uri.TryCreate(value, UriKind.Absolute, out uri) &&
            uri.Scheme == "https" && uri.IdnHost == "chatgpt.com" && uri.IsDefaultPort &&
            uri.UserInfo.Length == 0 && uri.AbsolutePath.TrimEnd('/') == PathSuffix &&
            uri.Fragment == "#rdc-tools-import=" + flow;
    }
    static bool AddressMatch(AutomationElement node, string flow) {
        object raw;
        if (node.TryGetCurrentPattern(ValuePattern.Pattern, out raw)) {
            string value=((ValuePattern)raw).Current.Value;
#if UIA_FIXTURE
            Console.Error.WriteLine("address ValuePattern: "+value);
#endif
            if (Expected(value,flow)) return true;
        }
        if (node.TryGetCurrentPattern(TextPattern.Pattern,out raw)) {
            string value=((TextPattern)raw).DocumentRange.GetText(4096);
#if UIA_FIXTURE
            Console.Error.WriteLine("address TextPattern: "+value);
#endif
            if (Expected(value,flow)) return true;
        }
        return false;
    }
    sealed class OuterItem {
        public AutomationElement Node; public bool Toolbar;
        public OuterItem(AutomationElement node, bool toolbar) { Node = node; Toolbar = toolbar; }
    }
    sealed class Target {
        public AutomationElement Document; public TreeWalker Walker; public AutomationElement Address; public string TabKey; public string Url;
    }
    static Target GetTarget(IntPtr hwnd, string flow, TreeWalker walker) {
        if (GetForegroundWindow() != hwnd) return null;
        var root = AutomationElement.FromHandle(hwnd);
        var stack = new Stack<OuterItem>();
        stack.Push(new OuterItem(root,false));
        var docs = new List<AutomationElement>(); int matches = 0, seen = 0; var selectedTabs=new List<string>(); AutomationElement address=null;string url=null;
        while (stack.Count > 0) {
            var item = stack.Pop(); var node = item.Node;
            if (++seen > 800) return null;
            var current = node.Current; var kind = current.ControlType;
            if (kind == ControlType.Document) {
                if (!current.IsOffscreen) docs.Add(node);
#if UIA_FIXTURE
                Console.Error.WriteLine("document: "+current.Name+" / "+current.AutomationId+" offscreen="+current.IsOffscreen);
#endif
                continue; // Never traverse unverified web document.
            }
            bool toolbar = item.Toolbar || kind == ControlType.ToolBar;
            if(kind==ControlType.TabItem && !current.IsOffscreen) {
                object sel;
                if(node.TryGetCurrentPattern(SelectionItemPattern.Pattern,out sel) && ((SelectionItemPattern)sel).Current.IsSelected)
                    selectedTabs.Add(String.Join(".",node.GetRuntimeId()));
            }
            if ((kind == ControlType.Edit || kind == ControlType.ComboBox) && !current.IsPassword && !current.IsOffscreen) {
#if UIA_FIXTURE
                Console.Error.WriteLine("edit: "+current.Name+" / "+current.AutomationId+" / "+current.ClassName+" / "+kind.ProgrammaticName);
                object probeValue;
                if (node.TryGetCurrentPattern(ValuePattern.Pattern,out probeValue))
                    Console.Error.WriteLine("fixture edit value: "+((ValuePattern)probeValue).Current.Value);
#endif
                // Only recognized browser address fields; never arbitrary Edit values.
                if (AddressIds.Contains(current.AutomationId ?? "") || AddressNames.IsMatch(current.Name ?? "")) {
                    if (AddressMatch(node,flow)) {
                        matches++; address=node;
                        object value;
                        if(node.TryGetCurrentPattern(ValuePattern.Pattern,out value))url=((ValuePattern)value).Current.Value;
                    }
                }
            }
            for (var child = walker.GetLastChild(node); child != null; child = walker.GetPreviousSibling(child)) {
                stack.Push(new OuterItem(child, toolbar)); if (stack.Count > 800) return null;
            }
        }
        var webDocs=docs.Where(d=>d.Current.AutomationId=="RootWebArea").ToList();
        if (webDocs.Count==1) docs=webDocs;
        if (matches > 1 && docs.Count!=1) return null;
        if(matches>1){matches=1;address=null;url=null;}
        // Some Firefox versions expose the selected document's canonical URL
        // as its ValuePattern rather than on the address Edit. This is URL
        // metadata only, and the exact per-request URL must still match.
        if (matches==0 && docs.Count==1) {
            object docValue;
            if (docs[0].TryGetCurrentPattern(ValuePattern.Pattern,out docValue) &&
                Expected(((ValuePattern)docValue).Current.Value,flow)) matches=1;
        }
        if (matches != 1) return null;
        return new Target { Document = docs.Count == 1 ? docs[0] : null, Walker=walker, Address=address,Url=url,TabKey=selectedTabs.Distinct().Count()==1?selectedTabs[0]:null };
    }
    sealed class ListParser {
        int titles, starts, ends;
        string last = "";
        bool failed;
        readonly List<string> values = new List<string>();
        readonly List<string> aggregateHints=new List<string>();
        public void Feed(string name, bool emailAllowed) {
            if (failed || String.IsNullOrWhiteSpace(name) || name.Length > 1024) return;
            name = Regex.Replace(name, @"\s+", " ").Trim();
            if (name == "Remote Desktop Commander") titles++;
            if (Starts.Contains(name)) {
                // Parent hyperlink/text duplicates can occur; a distinct second heading fails.
                if (!String.Equals(last,name,StringComparison.OrdinalIgnoreCase)) starts++;
                if (titles == 0 || ends > 0 || starts > 1) failed = true;
            } else if (Ends.Contains(name)) {
                if (!String.Equals(last,name,StringComparison.OrdinalIgnoreCase)) ends++;
                if (starts != 1 || ends > 1) failed = true;
            } else if (starts == 1 && ends == 0 && !emailAllowed && name.Contains("@")) {
                if(aggregateHints.Count<300)aggregateHints.Add(name.ToLowerInvariant());else failed=true;
            } else if (starts == 1 && ends == 0 && emailAllowed) {
                // A complete atomic label, never an email-looking substring
                // of an aggregate accessible name (e.g. user@domainPrimary).
                if (name.Length <= 254 && Email.IsMatch(name)) {
                    string email=name.ToLowerInvariant();
                    if (!values.Contains(email)) values.Add(email);
                    if (values.Count > 100) failed=true;
                }
            }
            last = name;
        }
        static bool HintMatches(string hint,string email) {
            int at=hint.IndexOf(email,StringComparison.OrdinalIgnoreCase);
            while(at>=0) {
                // An email cannot begin midway through another local part.
                bool left=at==0 || !"abcdefghijklmnopqrstuvwxyz0123456789.!#$%&'*+?^_`{|}~-".Contains(hint[at-1].ToString());
                int end=at+email.Length; string suffix=hint.Substring(end);
                bool right=suffix.Length==0 || !Regex.IsMatch(suffix,@"^[a-z0-9.-]") ||
                    suffix.StartsWith("primary") || suffix.StartsWith("personal");
                if(left&&right)return true;
                at=hint.IndexOf(email,at+1,StringComparison.OrdinalIgnoreCase);
            }
            return false;
        }
        public bool CoversHints(string[] candidate) {
            return !failed && starts==1 && ends==1 && candidate!=null &&
                aggregateHints.All(h=>candidate.Any(e=>HintMatches(h,e)));
        }
        public string[] Finish() {
            var candidate=values.ToArray();
            return titles>0 && candidate.Length>0 && CoversHints(candidate)?candidate:null;
        }
    }
    static TextPatternRange SingleText(TextPatternRange whole, IEnumerable<string> names) {
        TextPatternRange found=null;
        foreach(string name in names) {
            var hit=whole.FindText(name,false,true);
            if(hit==null)continue;
            if(found!=null && found.CompareEndpoints(TextPatternRangeEndpoint.Start,hit,TextPatternRangeEndpoint.Start)!=0)
                return null;
            if(found==null || hit.GetText(100).Length>found.GetText(100).Length)found=hit;
        }
        if(found==null)return null;
        var tail=whole.Clone();
        tail.MoveEndpointByRange(TextPatternRangeEndpoint.Start,found,TextPatternRangeEndpoint.End);
        if(names.Any(n=>tail.FindText(n,false,true)!=null))return null;
        return found;
    }
    static string[] BoundedText(Target target) {
        object raw;
        if(target==null || target.Document==null || !target.Document.TryGetCurrentPattern(TextPattern.Pattern,out raw))return null;
        var whole=((TextPattern)raw).DocumentRange;
        var title=whole.FindText("Remote Desktop Commander",false,true);
        var start=SingleText(whole,Starts);var end=SingleText(whole,Ends);
        if(title==null||start==null||end==null||
           title.CompareEndpoints(TextPatternRangeEndpoint.End,start,TextPatternRangeEndpoint.Start)>0||
           start.CompareEndpoints(TextPatternRangeEndpoint.End,end,TextPatternRangeEndpoint.Start)>0)return null;
        // Some Chromium UIA providers report FindText endpoints offset by
        // a few characters. Expand a strictly local range around both labels,
        // then locate both complete boundary strings in the returned text.
        // Never treat range endpoints as verified email boundaries.
        string text=null;
        // A UIA text provider can expose accurate FindText matches but inaccurate
        // range endpoints. Recover the actual labels, never guess email bounds.
        foreach(int padding in new[]{24,96,384,1536,3072}) {
            var range=whole.Clone();
            range.MoveEndpointByRange(TextPatternRangeEndpoint.Start,start,TextPatternRangeEndpoint.Start);
            range.MoveEndpointByUnit(TextPatternRangeEndpoint.Start,TextUnit.Character,-padding);
            range.MoveEndpointByRange(TextPatternRangeEndpoint.End,end,TextPatternRangeEndpoint.End);
            range.MoveEndpointByUnit(TextPatternRangeEndpoint.End,TextUnit.Character,padding);
            string local=range.GetText(30001);
            if(String.IsNullOrEmpty(local)||local.Length>30000)break;
            // Normalize only invisible presentation characters and spaces between
            // Chinese heading characters, never email boundaries.
            local=Regex.Replace(local,@"[\u200B\u200C\u200D\u2060\uFEFF]","");
            local=Regex.Replace(local,@"(?<=[\u3400-\u9FFF])[ \t]+(?=[\u3400-\u9FFF])","");
            string beginName=Starts.OrderByDescending(x=>x.Length).FirstOrDefault(x=>local.IndexOf(x,StringComparison.OrdinalIgnoreCase)>=0);
            string endName=Ends.OrderByDescending(x=>x.Length).FirstOrDefault(x=>local.IndexOf(x,StringComparison.OrdinalIgnoreCase)>=0);
            if(beginName==null||endName==null)continue;
            int begin=local.IndexOf(beginName,StringComparison.OrdinalIgnoreCase)+beginName.Length;
            int finish=local.IndexOf(endName,begin,StringComparison.OrdinalIgnoreCase);
            if(finish<begin||local.IndexOf(beginName,begin,StringComparison.OrdinalIgnoreCase)>=0||
               local.IndexOf(endName,finish+endName.Length,StringComparison.OrdinalIgnoreCase)>=0)return null;
            text=local.Substring(begin,finish-begin);
            break;
        }
        if(text==null)return null;
#if UIA_FIXTURE
        Console.Error.WriteLine("bounded fixture text: "+text.Replace("\r","<CR>").Replace("\n","<LF>"));
#endif
        var values=new List<string>();
        foreach(string line in Regex.Split(text,@"[\r\n]+")) {
            // Do not parse a substring of an unsegmented label. Whitespace
            // separated visible label tokens preserve real email boundaries.
            foreach(string token in Regex.Split(line.Trim(),@"\s+")) {
                if(token.Length<=254&&Email.IsMatch(token)) {
                    if(Regex.IsMatch(token,@"[A-Za-z0-9](?:Primary|Personal)$"))return null;
                    string e=token.ToLowerInvariant();if(!values.Contains(e))values.Add(e);
                }
            }
            if(values.Count>100)return null;
        }
        return values.Count>0?values.ToArray():null;
    }
    static string[] ReadList(Target target) {
        if (target == null || target.Document == null) return null;
        var stack = new Stack<AutomationElement>(); stack.Push(target.Document);
        var parser = new ListParser(); int seen = 0;
        while (stack.Count > 0) {
            var node = stack.Pop();
            if (++seen > 6000) return null;
            var current = node.Current; var kind=current.ControlType;
            if (current.IsPassword || kind == ControlType.Edit || kind == ControlType.ComboBox ||
                kind == ControlType.Menu || kind == ControlType.MenuBar || kind == ControlType.MenuItem ||
                (kind == ControlType.Document && !node.Equals(target.Document))) continue;
            // Do not extract aggregate names of generic containers as emails.
            var lastChild=target.Walker.GetLastChild(node);
            bool emailAllowed = lastChild==null && (kind == ControlType.Text || kind == ControlType.Button ||
                                kind == ControlType.Hyperlink);
            bool labelKind = kind == ControlType.Text || kind == ControlType.Button ||
                             kind == ControlType.Hyperlink || kind == ControlType.ListItem ||
                             kind == ControlType.Group || kind == ControlType.Custom;
#if UIA_FIXTURE
            if (labelKind) Console.Error.WriteLine("fixture label: "+kind.ProgrammaticName+" leaf="+(lastChild==null)+" "+current.Name);
#endif
            if ((current.IsControlElement || current.IsContentElement) && labelKind)
                parser.Feed(current.Name, emailAllowed);
            for (var child = lastChild; child != null; child = target.Walker.GetPreviousSibling(child)) {
                stack.Push(child); if (stack.Count > 6000) return null;
            }
        }
        var atomic=parser.Finish();
        // Browser accessibility may collapse entire ListItem labels, so use
        // the document's true bounded text range when available, not the
        // concatenated accessible name. Prefer complete text range; compare
        // against any atomic labels we did find.
        var text=BoundedText(target);
        if(text!=null && parser.CoversHints(text) && (atomic==null||atomic.All(e=>text.Contains(e))))return text;
        return text==null?atomic:null;
    }
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr hwnd,uint id,ref Guid iid,[MarshalAs(UnmanagedType.Interface)]out IAccessible accessible);
    [DllImport("oleacc.dll")] static extern int AccessibleChildren(IAccessible container,int start,int count,[Out,MarshalAs(UnmanagedType.LPArray,SizeParamIndex=2)]object[] children,out int obtained);
    sealed class AccNode {
        public IAccessible Obj; public object Id;
        public AccNode(IAccessible obj,object id) {Obj=obj;Id=id;}
        public int Role {get {try{return Convert.ToInt32(Obj.get_accRole(Id));}catch{return -1;}}}
        public int State {get {try{return Convert.ToInt32(Obj.get_accState(Id));}catch{return 0;}}}
        public string Name {get {try{return Obj.get_accName(Id)??"";}catch{return "";}}}
        public string Value {get {try{return Obj.get_accValue(Id)??"";}catch{return "";}}}
        public List<AccNode> Children() {
            var result=new List<AccNode>();
            if(!Id.Equals(0))return result;
            try {
                int n=Obj.accChildCount;if(n<1||n>6000)return result;
                object[] children=new object[n];int read;
                if(AccessibleChildren(Obj,0,n,children,out read)<0)return result;
                for(int i=0;i<read;i++) {
                    var acc=children[i] as IAccessible;
                    if(acc!=null)result.Add(new AccNode(acc,0));
                    else if(children[i] is int)result.Add(new AccNode(Obj,children[i]));
                }
            } catch {}
            return result;
        }
    }
    static AccNode FirefoxDocument(IntPtr hwnd,string flow) {
        if(GetForegroundWindow()!=hwnd)return null;
        Guid iid=new Guid("618736E0-3C3D-11CF-810C-00AA00389B71");
        IAccessible acc;
        int hr=AccessibleObjectFromWindow(hwnd,unchecked((uint)-4),ref iid,out acc);
#if UIA_FIXTURE
        Console.Error.WriteLine("MSAA initial client hr="+hr+" available="+(acc!=null));
#endif
        if(hr<0 || acc==null) {
            hr=AccessibleObjectFromWindow(hwnd,0,ref iid,out acc);
            if(hr<0||acc==null)return null;
        }
        var stack=new Stack<AccNode>();stack.Push(new AccNode(acc,0));
        var found=new List<AccNode>();int visited=0;
        while(stack.Count>0) {
            var node=stack.Pop(); if(++visited>1500)return null;
#if UIA_FIXTURE
            Console.Error.WriteLine("MSAA outer role="+node.Role+" state="+node.State+" name="+node.Name+(node.Role==15?" value="+node.Value:""));
#endif
            // Role 15 is document. Its URL value is safe metadata, not page content.
            // If this is only an unnamed Firefox wrapper accessible, traverse its
            // UI structure looking for the real document, not collecting text.
            if(node.Role==15) {
                if((node.State&0x8000)==0 && Expected(node.Value,flow)) {found.Add(node);continue;}
                // A document which has an unrelated URL is not traversed.
                if(!String.IsNullOrEmpty(node.Value))continue;
            }
            if((node.State&0x8000)!=0)continue;
            var children=node.Children();
            for(int i=children.Count-1;i>=0;i--)stack.Push(children[i]);
        }
        return found.Count==1?found[0]:null;
    }
    static string[] FirefoxList(AccNode doc) {
        if(doc==null)return null;
        var stack=new Stack<AccNode>();stack.Push(doc);
        var parser=new ListParser();int seen=0;
        while(stack.Count>0) {
            var node=stack.Pop(); if(++seen>6000)return null;
            int role=node.Role;
            // exclude hidden, protected, input and embedded-document nodes.
            if((node.State&(0x8000|0x20000000))!=0||role==42||role==46||(role==15&&!Object.ReferenceEquals(node,doc)))continue;
            var children=node.Children();
            bool leaf=children.Count==0;
            bool emailAllowed=leaf && (role==41||role==30||role==43);
            if(role==41||role==30||role==43||role==33||role==20||role==10||role==35)parser.Feed(node.Name,emailAllowed);
#if UIA_FIXTURE
            Console.Error.WriteLine("fixture MSAA role="+role+" leaf="+leaf+" name="+node.Name);
#endif
            for(int i=children.Count-1;i>=0;i--)stack.Push(children[i]);
        }
        return parser.Finish();
    }
    static string[] FirefoxCapture(IntPtr hwnd,string flow) {
        var doc=FirefoxDocument(hwnd,flow);var a=FirefoxList(doc);
        if(a==null)return null;
        Thread.Sleep(180);var b=FirefoxList(FirefoxDocument(hwnd,flow));
        return b!=null&&a.SequenceEqual(b)&&GetForegroundWindow()==hwnd?b:null;
    }
    static void Assert(bool value) { if (!value) throw new Exception("fixture failed"); }
    static string[] ParseFixture(params string[] labels) {
        var p = new ListParser(); foreach (string s in labels) p.Feed(s,true); return p.Finish();
    }
    static void SelfTest() {
        const string flow="abcdefghijklmnopqrstuvwx";
        string url="https://chatgpt.com"+PathSuffix+"#rdc-tools-import="+flow;
        Assert(Expected(url,flow)); Assert(Expected(url.Substring(8),flow));
        Assert(!Expected(url.Replace("chatgpt.com","chatgpt.com.evil.test"),flow));
        Assert(!Expected(url.Replace("https:","http:"),flow));
        Assert(!Expected(url.Replace(flow,"abcdefghijklmnopqrstuvwy"),flow));
        Assert(!Expected(url.Replace(PathSuffix,"/settings/plugins-settings"),flow));
        Assert(!Expected(url.Replace("chatgpt.com","evil@chatgpt.com"),flow));
        string[] a=ParseFixture("private@example.test","Remote Desktop Commander","已连接的账户","R","one@example.test","Primary","one@example.test","two@example.test","连接另一个账户","other@example.test");
        Assert(a != null && a.SequenceEqual(new[]{"one@example.test","two@example.test"}));
        var atomic=new ListParser();
        atomic.Feed("Remote Desktop Commander",false);atomic.Feed("Connected accounts",false);
        atomic.Feed("one@example.testPrimary",false);atomic.Feed("one@example.test",true);
        atomic.Feed("two@example.test",true);atomic.Feed("Connect another account",false);
        Assert(atomic.Finish().SequenceEqual(new[]{"one@example.test","two@example.test"}));
        var partial=new ListParser();partial.Feed("Remote Desktop Commander",false);partial.Feed("Connected accounts",false);
        partial.Feed("one@example.testPrimary",false);partial.Feed("two@example.test",false);partial.Feed("Connect another account",false);
        Assert(!partial.CoversHints(new[]{"e@example.test","two@example.test"}));
        Assert(!partial.CoversHints(new[]{"one@example.test"}));
        Assert(partial.CoversHints(new[]{"one@example.test","two@example.test"}));
        Assert(ParseFixture("Remote Desktop Commander","Connected accounts","Connect another account")==null);
        Assert(ParseFixture("Remote Desktop Commander","Connected accounts","one@example.test")==null);
        Assert(ParseFixture("other plugin","Connected accounts","one@example.test","Connect another account")==null);
        Assert(ParseFixture("Remote Desktop Commander","Connected accounts","one@example.test","Connect another account","Connected accounts","two@example.test","Connect another account")==null);
        Print(new {ok=true,fixture="url and bounded account list"});
    }

    // Proof only: reads visible static labels in a marked Account page.
    // Never reads editable fields, text values or browser credentials.
    sealed class Identity {public string Email;public string Workspace;}
    static Identity ReadAccount(Target target) {
        if(target==null || target.Document==null)return null;
        var stack=new Stack<AutomationElement>();
        stack.Push(target.Document);
        var labels=new List<string>();int seen=0;
        while(stack.Count>0) {
            var node=stack.Pop();if(++seen>6000)return null;
            var c=node.Current;var kind=c.ControlType;
            if(c.IsPassword || c.IsOffscreen || kind==ControlType.Edit || kind==ControlType.ComboBox ||
               kind==ControlType.Menu || kind==ControlType.MenuBar || kind==ControlType.MenuItem ||
               (kind==ControlType.Document && !node.Equals(target.Document)))continue;
            var child=target.Walker.GetLastChild(node);
            if(child==null && (kind==ControlType.Text || kind==ControlType.Button || kind==ControlType.Hyperlink)) {
                string label=Regex.Replace(c.Name??"", @"\s+", " ").Trim();
                if(label.Length>0 && label.Length<=254)labels.Add(label);
            }
            for(;child!=null;child=target.Walker.GetPreviousSibling(child)) {
                stack.Push(child);if(stack.Count>6000)return null;
            }
        }
#if UIA_FIXTURE
        Console.Error.WriteLine("identity fixture labels: "+String.Join(" | ",labels));
#endif
        var titles=new HashSet<string>(new[]{"Account","账户","帐户","账号","帳戶","帳號"},StringComparer.OrdinalIgnoreCase);
        var emails=new HashSet<string>(new[]{"Email","Email address","电子邮件","电子邮箱","邮箱","電子郵件","電子信箱"},StringComparer.OrdinalIgnoreCase);
        var title=labels.FindIndex(x=>titles.Contains(x));
        var matches=Enumerable.Range(0,labels.Count).Where(i=>emails.Contains(labels[i])).ToList();
        if(title<0 || matches.Count!=1 || matches[0]<=title || matches[0]+1>=labels.Count)return null;
        int at=matches[0]+1;
        var descriptions=new HashSet<string>(new[]{
            "The email address associated with your account",
            "\u4e0e\u4f60\u7684\u8d26\u6237\u5173\u8054\u7684\u7535\u5b50\u90ae\u7bb1\u5730\u5740"
        },StringComparer.OrdinalIgnoreCase);
        if(at<labels.Count && descriptions.Contains(labels[at]))at++;
        if(at>=labels.Count)return null;
        string value=labels[at];
        if(!Email.IsMatch(value))return null;
        var scopes=new HashSet<string>(new[]{"Current workspace","当前工作区","目前工作區","當前工作區"},StringComparer.OrdinalIgnoreCase);
        var scopeIndices=Enumerable.Range(0,labels.Count).Where(i=>scopes.Contains(labels[i])).ToList();
        if(scopeIndices.Count>1)return null;
        string workspace="";
        if(scopeIndices.Count==1) {
            int atScope=scopeIndices[0]+1;
            if(scopeIndices[0]<=at || atScope>=labels.Count || labels[atScope].Length>64 || Email.IsMatch(labels[atScope]) || scopes.Contains(labels[atScope]) || emails.Contains(labels[atScope]))return null;
            workspace=labels[atScope];
        }
        return new Identity{Email=value.ToLowerInvariant(),Workspace=workspace};
    }

    static Target WaitTarget(IntPtr hwnd,string flow,string path,string tabKey=null,int waitMs=10000) {
        PathSuffix=path;var end=DateTime.UtcNow.AddMilliseconds(waitMs);
        do {
            if(GetForegroundWindow()!=hwnd)return null;
            foreach(var w in new[]{TreeWalker.ControlViewWalker,TreeWalker.RawViewWalker}) {
                try {
                    var t=GetTarget(hwnd,flow,w);
                    if(t!=null&&t.Document!=null&&t.Address!=null&&!String.IsNullOrEmpty(t.TabKey)&&
                       (tabKey==null||tabKey==t.TabKey))return t;
                }catch(ElementNotAvailableException){}catch(COMException){}
            }
            Thread.Sleep(220);
        }while(DateTime.UtcNow<end);
        return null;
    }
    static bool Same(Identity a,Identity b) {
        return a!=null&&b!=null&&a.Email==b.Email&&String.Equals(a.Workspace,b.Workspace,StringComparison.OrdinalIgnoreCase);
    }
    static Identity StableIdentity(IntPtr hwnd,string flow,string tab,Target t) {
        var deadline=DateTime.UtcNow.AddSeconds(12);
        Identity prior=null;
        do {
            if(GetForegroundWindow()!=hwnd)return null;
            try {
                var current=WaitTarget(hwnd,flow,AccountPath,tab,350);
                var next=ReadAccount(current);
                if(Same(prior,next))return next;
                prior=next;
            }catch(ElementNotAvailableException){prior=null;}catch(COMException){prior=null;}
            Thread.Sleep(220);
        }while(DateTime.UtcNow<deadline);
        return null;
    }
    static string[] StableList(IntPtr hwnd,string flow,string tab,Target t) {
        // Address bar can update before the renderer swaps out the old UIA tree.
        // Wait for two complete, fresh captures in the same proven tab.
        var deadline=DateTime.UtcNow.AddSeconds(12);
        string[] prior=null;
        do {
            if(GetForegroundWindow()!=hwnd)return null;
            try {
                var current=WaitTarget(hwnd,flow,DetailPath,tab,350);
                var next=ReadList(current);
                if(prior!=null&&next!=null&&prior.SequenceEqual(next))return next;
                prior=next;
            }catch(ElementNotAvailableException){prior=null;}catch(COMException){prior=null;}
            Thread.Sleep(220);
        }while(DateTime.UtcNow<deadline);
        return null;
    }
    static string NextUrl(Target current,string path,string flow) {
        string value=current.Url;
        if(String.IsNullOrEmpty(value))return null;
        if(value.StartsWith("chatgpt.com/",StringComparison.Ordinal))value="https://"+value;
#if UIA_FIXTURE
        if(value.StartsWith("127.0.0.1:",StringComparison.Ordinal))value="http://"+value;
#endif
        Uri u;
        if(!Uri.TryCreate(value,UriKind.Absolute,out u)||!Expected(value,flow))return null;
        var next=new UriBuilder(u);next.Path=path;next.Fragment="rdc-tools-import="+flow;
        return next.Uri.AbsoluteUri;
    }
    static bool Navigate(IntPtr hwnd,Target t,string next) {
        if(t==null||t.Address==null||String.IsNullOrEmpty(next)||GetForegroundWindow()!=hwnd)return false;
        try {
            object raw;
            if(!t.Address.TryGetCurrentPattern(ValuePattern.Pattern,out raw))return false;
            var edit=(ValuePattern)raw;
            if(edit.Current.IsReadOnly)return false;
            t.Address.SetFocus();
            if(GetForegroundWindow()!=hwnd || !Automation.Compare(AutomationElement.FocusedElement,t.Address))return false;
            edit.SetValue(next);
            if(GetForegroundWindow()!=hwnd || !Automation.Compare(AutomationElement.FocusedElement,t.Address) ||
               edit.Current.Value!=next)return false;
            System.Windows.Forms.SendKeys.SendWait("{ENTER}");
            return true;
        }catch{return false;}
    }
    [STAThread]
    static int Main(string[] args) {
        try {
            #if UIA_FIXTURE
            if(args.Length!=1||!Marker.IsMatch(args[0])){Fail("unsupported");return 0;}
#else
            int parentId;
            if(args.Length!=2||!Marker.IsMatch(args[0])||!Int32.TryParse(args[1],out parentId)){Fail("unsupported");return 0;}
            // The overlay is the explicit request owner. End the child if the overlay is cancelled.
            var parent=Process.GetProcessById(parentId);
            if(parent.HasExited){Fail("cancelled");return 0;}
            var guard=new Thread(()=>{try{parent.WaitForExit();}finally{Environment.Exit(0);}});
            guard.IsBackground=true;guard.Start();
#endif
            string flow=args[0];IntPtr hwnd=GetForegroundWindow();uint pid;
            GetWindowThreadProcessId(hwnd,out pid);
            if(hwnd==IntPtr.Zero||pid==0){Fail("foreground");return 0;}
            string browser=Process.GetProcessById((int)pid).ProcessName.ToLowerInvariant();
            if(browser!="chrome"&&browser!="msedge"){Fail("foreground");return 0;}
            var initial=WaitTarget(hwnd,flow,AccountPath);
            if(initial==null){Fail("tab-or-url");return 0;}
            string tab=initial.TabKey;
            var before=StableIdentity(hwnd,flow,tab,initial);
            if(before==null){Fail("identity");return 0;}
            var fresh=WaitTarget(hwnd,flow,AccountPath,tab,1000);
            if(fresh==null||!Navigate(hwnd,fresh,NextUrl(fresh,DetailPath,flow))){Fail("navigation");return 0;}
            var detail=WaitTarget(hwnd,flow,DetailPath,tab);
            if(detail==null){Fail("detail-tab");return 0;}
            var list=StableList(hwnd,flow,tab,detail);
            // Missing list is not a verified empty association. Recheck identity and offer identity-only save.
            fresh=WaitTarget(hwnd,flow,DetailPath,tab,1000);
            if(fresh==null||!Navigate(hwnd,fresh,NextUrl(fresh,AccountPath,flow))){Fail("navigation-back");return 0;}
            var back=WaitTarget(hwnd,flow,AccountPath,tab);
            if(back==null){Fail("account-tab");return 0;}
            var after=StableIdentity(hwnd,flow,tab,back);
            if(!Same(before,after)||GetForegroundWindow()!=hwnd){Fail("changed");return 0;}
            Print(new {ok=true,browser=browser,identity=new {email=after.Email,workspace=after.Workspace,workspace_visible=!String.IsNullOrEmpty(after.Workspace)},emails=list??new string[0],identity_only=list==null});return 0;
        }catch(Exception ex){
#if UIA_FIXTURE
            Console.Error.WriteLine("fixture exception type: "+ex.GetType().FullName+" / "+ex.StackTrace);
#endif
            Fail("unsupported");return 0;
        }
    }
}
