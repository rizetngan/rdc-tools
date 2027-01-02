"""Short-lived, explicit local metadata bridge. No web sessions or credentials."""
from __future__ import annotations
import json, os, secrets, struct, sys, time, tempfile, threading
from pathlib import Path
from rdc_bridge_identity import HOST_NAME, ALLOWED_ORIGIN
from rdc_gpt_import import parse_connection_list, HEADER
from rdc_gpt_identity import normalize_identity

MAX_MESSAGE = 32_000
TTL = 600
GPT_ACCOUNT_URL = "https://chatgpt.com/settings/account"
GPT_LIST_URL = "https://chatgpt.com/settings/plugins-settings"
GPT_URL = GPT_LIST_URL + "/plugin_asdk_app_6a057d268ebc81919918d37eec718425"


def bridge_dir():
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "RDC Tools"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "RDC Tools"
    else:
        base = Path.home() / ".rdc-tools"
    return base / "gpt-bridge"


def _safe_dir(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or not path.is_dir():
        raise OSError("invalid bridge directory")
    if sys.platform != "win32":
        path.chmod(0o700)
    return path


def _write_atomic(path, value):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name+".", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            json.dump(value, f, ensure_ascii=False, separators=(",",":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MESSAGE:
        raise ValueError("invalid bridge record")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("invalid bridge record")
    return data


def _session(path, now=None):
    data = _read(path / "active.json")
    now = time.time() if now is None else now
    nonce, expires = data.get("nonce"), data.get("expires")
    if (not isinstance(nonce, str) or len(nonce)!=43 or
            not all(c.isalnum() or c in "_-" for c in nonce)
            or isinstance(expires, bool) or not isinstance(expires,(int,float))
            or expires <= now or expires > now + TTL + 5):
        raise ValueError("no active bridge request")
    return data


def validated_identity(value):
    if not isinstance(value,dict) or set(value)!={"email","workspace","workspace_visible"} or type(value.get("workspace_visible")) is not bool:
        raise ValueError("invalid GPT identity")
    email,workspace=normalize_identity(value.get("email"),value.get("workspace"))
    if bool(workspace)!=value["workspace_visible"]:
        raise ValueError("invalid workspace evidence")
    return {"email":email,"workspace":workspace,"workspace_visible":value["workspace_visible"]}

def validated_emails(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 100 or any(not isinstance(x,str) or '\n' in x or '\r' in x for x in values):
        raise ValueError("invalid email payload")
    return parse_connection_list("\n".join(values))


class BridgeSession:
    def __init__(self, root=None):
        self.root = Path(root) if root else bridge_dir()
        self.nonce = None
        self.flow = None
        self.expires = 0
        self.request_id = None
        self.lock = threading.RLock()
        self.cancelled = []

    def open(self, request_id=None):
        with self.lock:
            if request_id is not None and request_id in self.cancelled:
                raise ValueError("连接请求已取消。")
            self.cancel()
            root = _safe_dir(self.root)
            self.nonce = secrets.token_urlsafe(32)
            self.flow = secrets.token_urlsafe(18)
            self.request_id = request_id
            self.expires = time.time() + TTL
            _write_atomic(root / "active.json", {"nonce":self.nonce,"expires":self.expires,"flow":self.flow})
            return {"ok":True,"expires_in":TTL}

    def url(self, request_id, target="detail"):
        with self.lock:
            if request_id != self.request_id or not self.flow or time.time() >= self.expires:
                raise ValueError("连接请求已过期。")
            if target not in ("detail","list","identity"):
                raise ValueError("无效跳转目标。")
            return (GPT_ACCOUNT_URL if target == "identity" else GPT_URL if target == "detail" else GPT_LIST_URL) + "#rdc-tools-import=" + self.flow

    def poll(self, request_id=None):
        with self.lock:
            if not self.nonce or request_id is not None and request_id != self.request_id:
                return {"ok":False,"error":"没有正在等待的 GPT 连接。"}
            if time.time() >= self.expires:
                self.cancel()
                return {"ok":False,"error":"连接请求已超时，请重新打开。"}
            result = self.root / ("result-" + self.nonce + ".json")
            if not result.exists():
                return {"ok":True,"pending":True,"helper_seen":(self.root/("seen-"+self.nonce)).is_file()}
            try:
                data = _read(result)
                if data.get("nonce") != self.nonce:
                    raise ValueError("mismatched callback")
                identity = validated_identity(data["identity"]) if "identity" in data else None
                identity_only=data.get("identity_only") is True
                if identity_only:
                    if identity is None or data.get("emails") != []: raise ValueError("invalid identity-only response")
                    emails=[]
                else: emails = validated_emails(data.get("emails"))
            except (OSError,ValueError):
                return {"ok":True,"pending":True}
            self.cancel()
            return {"ok":True,"pending":False,"text":HEADER+"\n"+"\n".join(emails),"count":len(emails),"identity":identity,"identity_only":identity_only}

    def cancel(self, request_id=None):
        with self.lock:
            if request_id is not None:
                self.cancelled.append(request_id)
                self.cancelled = self.cancelled[-32:]
                if request_id != self.request_id:
                    return
            if self.nonce:
                try:
                    current = _read(self.root / "active.json")
                    if current.get("nonce")==self.nonce:
                        (self.root/"active.json").unlink(missing_ok=True)
                except (OSError,ValueError):
                    pass
                (self.root/("result-"+self.nonce+".json")).unlink(missing_ok=True)
                (self.root/("claim-"+self.nonce)).unlink(missing_ok=True)
                (self.root/("seen-"+self.nonce)).unlink(missing_ok=True)
            self.nonce = None
            self.flow = None
            self.expires = 0
            self.request_id = None


def receive(message, origin, root=None):
    """Only the fixed extension origin is accepted, and only a user-started session."""
    if origin != ALLOWED_ORIGIN or not isinstance(message,dict):
        return {"ok":False,"error":"浏览器桥接来源不受支持。"}
    root = Path(root) if root else bridge_dir()
    try:
        data = _session(root)
    except (OSError,ValueError):
        return {"ok":False,"error":"请先在 RDC Tools 点击连接 GPT。"}
    if message == {"kind":"probe"}:
        return {"ok":True,"nonce":data["nonce"]}
    if set(message)=={"kind","flow"} and message.get("kind")=="probe":
        f=message.get("flow")
        if not isinstance(f,str) or not isinstance(data.get("flow"),str) or not secrets.compare_digest(f,data["flow"]):
            return {"ok":False,"error":"不是本次导入页面，请从 RDC Tools 重新打开。"}
        try:
            _write_atomic(root/("seen-"+data["nonce"]),{"seen":True})
        except OSError:
            return {"ok":False,"error":"无法确认浏览器助手。"}
        return {"ok":True,"nonce":data["nonce"]}
    if set(message) not in ({"kind","nonce","emails"},{"kind","nonce","emails","identity"},{"kind","nonce","emails","identity","identity_only"}) or message.get("kind")!="submit" or not isinstance(message.get("nonce"),str) or not secrets.compare_digest(message["nonce"],data["nonce"]):
        return {"ok":False,"error":"连接请求不匹配，请重新打开。"}
    try:
        identity = validated_identity(message["identity"]) if "identity" in message else None
        identity_only=message.get("identity_only") is True
        if identity_only:
            if identity is None or message.get("emails") != []: raise ValueError("invalid identity-only response")
            emails=[]
        else: emails = validated_emails(message["emails"])
    except ValueError:
        return {"ok":False,"error":"仅接受已连接 RDC 邮箱列表。"}
    nonce=data["nonce"]
    claim=root/("claim-"+nonce)
    result=root/("result-"+nonce+".json")
    try:
        fd=os.open(claim,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
    except OSError:
        return {"ok":False,"error":"本次连接已提交或失效，请返回 RDC Tools。"}
    try:
        fresh=_session(root)
        if fresh["nonce"]!=nonce:
            raise ValueError("expired or superseded")
        _write_atomic(result,{"nonce":nonce,"emails":emails,**({"identity":identity} if identity else {}),**({"identity_only":True} if identity_only else {})})
    except (OSError,ValueError):
        claim.unlink(missing_ok=True)
        return {"ok":False,"error":"回传失败，请重新打开连接。"}
    return {"ok":True,"count":len(emails)}


def register_native_host(executable, root=None):
    """Register only the application-owned host on explicit user setup."""
    target=Path(executable).resolve()
    if not target.is_file():
        raise OSError("找不到本地桥接程序。请安装完整的 RDC Tools 候选包。")
    root=_safe_dir(Path(root) if root else bridge_dir())
    manifest={"name":HOST_NAME,"description":"RDC Tools GPT connection metadata bridge",
              "path":str(target),"type":"stdio","allowed_origins":[ALLOWED_ORIGIN]}
    if sys.platform=="win32":
        import winreg
        path=root/(HOST_NAME+".json")
        _write_atomic(path,manifest)
        for browser in (r"Software\Google\Chrome\NativeMessagingHosts",r"Software\Microsoft\Edge\NativeMessagingHosts"):
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,browser+"\\"+HOST_NAME,0,winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key,"",0,winreg.REG_SZ,str(path))
    elif sys.platform=="darwin":
        for browser in ("Google/Chrome","Microsoft Edge"):
            path=Path.home()/"Library"/"Application Support"/browser/"NativeMessagingHosts"
            path.mkdir(parents=True,exist_ok=True)
            _write_atomic(path/(HOST_NAME+".json"),manifest)
    else:
        raise OSError("当前系统的浏览器桥接尚未打包。")


def read_frame(stream):
    size=stream.read(4)
    if len(size)!=4:
        raise ValueError("missing frame")
    n=struct.unpack("=I",size)[0]
    if n<2 or n>MAX_MESSAGE:
        raise ValueError("invalid frame size")
    b=stream.read(n)
    if len(b)!=n:
        raise ValueError("incomplete frame")
    return json.loads(b.decode("utf-8"))


def write_frame(stream,payload):
    b=json.dumps(payload,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    stream.write(struct.pack("=I",len(b))+b)
    stream.flush()


def main():
    if len(sys.argv)>1 and sys.argv[1]=="--self-test":
        with tempfile.TemporaryDirectory() as td:
            session=BridgeSession(td)
            session.open()
            c=receive({"kind":"probe"},ALLOWED_ORIGIN,td)
            assert c["ok"]
            assert receive({"kind":"submit","nonce":c["nonce"],"emails":["test@example.test"]},ALLOWED_ORIGIN,td)["ok"]
            assert session.poll()["text"]==HEADER+"\ntest@example.test"
        return
    if sys.platform=="win32":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(),os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(),os.O_BINARY)
    source=sys.argv[1] if len(sys.argv)>1 else ""
    try:
        message=read_frame(sys.stdin.buffer)
        response=receive(message,source)
    except (OSError,UnicodeError,ValueError,struct.error):
        response={"ok":False,"error":"本地桥接请求无效。"}
    write_frame(sys.stdout.buffer,response)


if __name__=="__main__":
    main()
